import uuid
from dataclasses import dataclass
from typing import Any, Callable, Optional, Set
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AuthenticationException, AuthorizationException
from app.core.logging import get_correlation_id
from app.core.security import decode_jwt
from app.database.dependencies import get_db
from app.platform.access_control.environment import derive_session_assurance, extract_verified_client_ip
from app.platform.access_control.field_authz import FieldAuthorizationPolicy
from app.platform.access_control.models import Permission
from app.platform.access_control.pdp import AuthorizationRequest, PolicyDecisionPoint
from app.platform.access_control.repositories import PolicyRepository
from app.platform.access_control.scope_filter import ScopeQueryFilter, build_scope_query_filter
from app.platform.access_control.services import ScopeResolverService
from app.platform.access_control.sod_delegation_service import ApprovalRequestService
from app.platform.identity.models import RevokedToken, User, UserRefreshToken
from app.platform.identity.services import UserIdentityService

_bearer = HTTPBearer(auto_error=False)


@dataclass
class AuthorizationContext:
    """
    Unified authorization context injected into FastAPI route handlers by require_permission.
    Carries verified identity, PDP/scope decision metadata, SQLAlchemy ScopeQueryFilter,
    and FieldAuthorizationPolicy.
    """
    user: User
    subject_id: uuid.UUID
    permission_code: str
    allowed: bool
    effective_scope: Optional[str]
    matched_grant_id: Optional[uuid.UUID]
    decision_id: Optional[uuid.UUID]
    scope_filter: ScopeQueryFilter
    field_policy: FieldAuthorizationPolicy
    granted_permissions: Set[str]
    approval_request_id: Optional[uuid.UUID] = None


def _deny_access(message: str = "Access denied: you are not authorized to perform this operation.") -> AuthorizationException:
    exc = AuthorizationException(message=message)
    exc.code = "ACCESS_DENIED"
    return exc


def _extract_uuid_param(request: Request, param_name: Optional[str]) -> Optional[uuid.UUID]:
    if not param_name:
        return None
    raw = request.path_params.get(param_name) or request.query_params.get(param_name)
    if raw is None:
        return None
    try:
        return uuid.UUID(str(raw))
    except ValueError as exc:
        raise _deny_access("Access denied: invalid resource identifier.") from exc


def require_permission(
    permission_code: str,
    *,
    resource_type: Optional[str] = None,
    resource_id_param: Optional[str] = None,
    target_unit_param: Optional[str] = None,
    target_user_param: Optional[str] = None,
    require_policy_match: bool = False,
    require_two_person_approval: bool = False,
    allow_collection_scope: bool = True,
) -> Callable[..., Any]:
    """
    Unified Central Authorization Enforcement FastAPI Dependency (Stage 4.5).
    Combines:
      1. JWT authentication + JTI blacklist verification + active account verification.
      2. Proxy-verified client IP extraction.
      3. Live session verification for CRITICAL operations.
      4. Two-person quorum approval gate (when require_two_person_approval=True).
      5. Full ABAC PDP evaluation (when resource_type & resource_id or active policies apply).
      6. RBAC + Organizational Scope + Delegation evaluation + ScopeQueryFilter generation.
      7. FieldAuthorizationPolicy generation for response serialization filtering.
    """

    async def _enforce(
        request: Request,
        credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer),
        session: AsyncSession = Depends(get_db),
    ) -> AuthorizationContext:
        if not credentials or not credentials.credentials:
            raise AuthenticationException("Authorization header with Bearer token is required.")

        token = credentials.credentials
        claims = decode_jwt(token)
        if claims.get("type") != "access":
            raise AuthenticationException("Invalid token type. Access token required.")

        # Validate active user & JTI blacklist
        identity_svc = UserIdentityService(session)
        user = await identity_svc.get_current_user_from_token(token)

        # Extract proxy-verified client IP (raises 400 on malformed/ambiguous proxy chains)
        client_ip = extract_verified_client_ip(request)

        # Check permission catalog risk level for CRITICAL live-session check
        perm_row = (
            await session.execute(select(Permission).where(Permission.code == permission_code))
        ).scalars().first()
        is_critical = perm_row is not None and perm_row.risk_level == "CRITICAL"

        if is_critical:
            assurance = derive_session_assurance(claims)
            if assurance.access_jti:
                rev_id = (
                    await session.execute(select(RevokedToken.id).where(RevokedToken.jti == assurance.access_jti))
                ).scalars().first()
                if rev_id is not None:
                    raise _deny_access()
            if assurance.session_jti:
                rt = (
                    await session.execute(
                        select(UserRefreshToken).where(
                            UserRefreshToken.jti == assurance.session_jti,
                            UserRefreshToken.user_id == user.id,
                        )
                    )
                ).scalars().first()
                if not rt or rt.is_revoked:
                    raise _deny_access()

        # Optional Two-Person Quorum Approval gate
        approval_id: Optional[uuid.UUID] = None
        approval_header = request.headers.get("X-Approval-Request-ID")
        if require_two_person_approval or approval_header:
            if not approval_header:
                raise _deny_access("Access denied: two-person approval request ID is required for this operation.")
            try:
                approval_id = uuid.UUID(approval_header)
            except ValueError as exc:
                raise _deny_access("Access denied: invalid approval request ID.") from exc
            approval = await ApprovalRequestService(session).get_request(approval_id)
            if (
                approval.approval_status != "APPROVED"
                or not approval.sod_validation_passed
                or approval.target_permission != permission_code
            ):
                raise _deny_access("Access denied: two-person approval is not in valid APPROVED state.")

        resource_id = _extract_uuid_param(request, resource_id_param)
        target_unit_id = _extract_uuid_param(request, target_unit_param)
        target_user_id = _extract_uuid_param(request, target_user_param)

        scope_resolver = ScopeResolverService(session)
        scope_filter = await build_scope_query_filter(session, user.id, permission_code)

        decision_id: Optional[uuid.UUID] = None
        effective_scope: Optional[str] = None
        matched_grant_id: Optional[uuid.UUID] = None

        # Decide whether to run full ABAC PDP or RBAC+Scope+Filter
        should_run_pdp = False
        if resource_type:
            if require_policy_match or resource_id is not None:
                should_run_pdp = True
            else:
                active_pols = await PolicyRepository(session).get_active_policies_for_action_resource(
                    permission_code, resource_type.upper()
                )
                if active_pols:
                    should_run_pdp = True

        if should_run_pdp and resource_type:
            pdp = PolicyDecisionPoint(session)
            pdp_req = AuthorizationRequest(
                subject_id=user.id,
                action=permission_code,
                resource_type=resource_type,
                resource_id=resource_id,
                target_unit_id=target_unit_id,
                target_user_id=target_user_id,
                client_ip=client_ip,
                jwt_claims=claims,
                correlation_id=request.headers.get("X-Request-ID") or get_correlation_id(),
                verify_live_session=is_critical,
            )
            decision = await pdp.evaluate(pdp_req)
            if not decision.allowed:
                raise _deny_access()
            decision_id = decision.decision_id
            effective_scope = "ABAC_PDP"
        else:
            # Collection/list query without specific target unit/user
            is_collection_query = (
                allow_collection_scope
                and target_unit_id is None
                and target_user_id is None
                and resource_id is None
            )
            if is_collection_query:
                if not scope_filter.has_any_access:
                    raise _deny_access()
                effective_scope = "UNIVERSITY" if scope_filter.is_unrestricted else "SCOPED_FILTER"
            else:
                scope_res = await scope_resolver.is_authorized(
                    user_id=user.id,
                    permission_code=permission_code,
                    target_unit_id=target_unit_id,
                    target_user_id=target_user_id,
                )
                if not scope_res.allowed:
                    raise _deny_access()
                effective_scope = scope_res.effective_scope
                matched_grant_id = scope_res.matched_assignment_id

        # Resolve effective permission codes for FieldAuthorizationPolicy
        effective_scopes = await scope_resolver.get_effective_user_scopes(user.id)
        granted_perms = {item.permission_code for item in effective_scopes.effective_permissions}
        is_self = target_user_id is not None and target_user_id == user.id
        field_policy = FieldAuthorizationPolicy(granted_perms, is_self=is_self)

        ctx = AuthorizationContext(
            user=user,
            subject_id=user.id,
            permission_code=permission_code,
            allowed=True,
            effective_scope=effective_scope,
            matched_grant_id=matched_grant_id,
            decision_id=decision_id,
            scope_filter=scope_filter,
            field_policy=field_policy,
            granted_permissions=granted_perms,
            approval_request_id=approval_id,
        )
        request.state.authz_context = ctx
        request.state.user_id = str(user.id)
        return ctx

    return _enforce
