import uuid
from typing import List, Optional
from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AuthorizationException
from pathlib import Path
from app.core.config import settings
from app.core.logging import get_correlation_id
from app.database.dependencies import get_db
from app.platform.access_control.cache import authz_cache_manager
from app.platform.access_control.enforcement import AuthorizationContext, require_permission
from app.platform.access_control.environment import extract_verified_client_ip
from app.platform.access_control.governance_service import AccessCertificationService, AuditVerificationService
from app.platform.identity.dependencies import get_current_user
from app.platform.identity.models import User
from app.platform.access_control.pap_service import NetworkZoneService, PolicyAdministrationService
from app.platform.access_control.pdp import AuthorizationRequest, PolicyDecisionPoint
from app.platform.access_control.repositories import AccessControlAuditRepository
from app.platform.access_control.sod_delegation_service import (
    ApprovalRequestService,
    DelegationService,
    SoDService,
)
from app.platform.access_control.schemas import (
    ApprovalActionRequest,
    ApprovalRequestCreate,
    ApprovalRequestResponse,
    AuditChainVerificationResponse,
    AuthorizationAuditEventResponse,
    AuthorizationEvaluationRequest,
    AuthorizationEvaluationResponse,
    CertificationCampaignCreate,
    CertificationCampaignResponse,
    CertificationDecisionRequest,
    CertificationItemResponse,
    DelegationCreate,
    DelegationResponse,
    DelegationRevokeRequest,
    EffectivePermissionItem,
    NetworkZoneCreate,
    NetworkZoneResponse,
    NetworkZoneVerifyRequest,
    PermissionCreate,
    PermissionResponse,
    PolicyActivateRequest,
    PolicyApproveRequest,
    PolicyCreate,
    PolicyDeactivateRequest,
    PolicyResponse,
    PolicyRollbackRequest,
    PolicyUpdate,
    PolicyVersionHistoryResponse,
    RoleCreate,
    RolePermissionUpdate,
    RoleResponse,
    RoleUpdate,
    RoleVersionHistoryResponse,
    ScopeCheckRequest,
    ScopeCheckResponse,
    SoDCheckRequest,
    SoDCheckResponse,
    SoDConflictRuleCreate,
    SoDConflictRuleResponse,
    UserEffectiveScopesResponse,
    UserRoleAssignmentCreate,
    UserRoleAssignmentResponse,
    UserRoleAssignmentRevoke,
)
from app.platform.access_control.services import (
    PermissionService,
    RoleAssignmentService,
    RoleService,
    ScopeResolverService,
)
from app.schemas.response import APIResponse

router = APIRouter(prefix="/access-control", tags=["Access Control & Authorization"])


def get_permission_service(session: AsyncSession = Depends(get_db)) -> PermissionService:
    return PermissionService(session)


def get_role_service(session: AsyncSession = Depends(get_db)) -> RoleService:
    return RoleService(session)


def get_role_assignment_service(session: AsyncSession = Depends(get_db)) -> RoleAssignmentService:
    return RoleAssignmentService(session)


def get_scope_resolver_service(session: AsyncSession = Depends(get_db)) -> ScopeResolverService:
    return ScopeResolverService(session)


def get_pap_service(session: AsyncSession = Depends(get_db)) -> PolicyAdministrationService:
    return PolicyAdministrationService(session)


def get_network_zone_service(session: AsyncSession = Depends(get_db)) -> NetworkZoneService:
    return NetworkZoneService(session)


def get_pdp_service(session: AsyncSession = Depends(get_db)) -> PolicyDecisionPoint:
    return PolicyDecisionPoint(session)


def get_sod_service(session: AsyncSession = Depends(get_db)) -> SoDService:
    return SoDService(session)


def get_approval_service(session: AsyncSession = Depends(get_db)) -> ApprovalRequestService:
    return ApprovalRequestService(session)


def get_delegation_service(session: AsyncSession = Depends(get_db)) -> DelegationService:
    return DelegationService(session)


def get_certification_service(session: AsyncSession = Depends(get_db)) -> AccessCertificationService:
    return AccessCertificationService(session)


def get_audit_verification_service(session: AsyncSession = Depends(get_db)) -> AuditVerificationService:
    return AuditVerificationService(session)


SYSTEM_INTERNAL_ACTOR_ID = uuid.UUID("00000000-0000-0000-0000-000000000001")


def get_current_actor_id(request: Request) -> uuid.UUID:
    actor_header = request.headers.get("X-Actor-ID")
    if actor_header:
        try:
            return uuid.UUID(actor_header)
        except ValueError:
            pass
    if hasattr(request.state, "user_id") and request.state.user_id:
        return uuid.UUID(str(request.state.user_id))
    # Standard apex system administrator UUID fallback
    return SYSTEM_INTERNAL_ACTOR_ID


# ==============================================================================
# 1. Permissions Endpoints
# ==============================================================================

@router.get(
    "/permissions",
    response_model=APIResponse[List[PermissionResponse]],
    status_code=status.HTTP_200_OK,
    summary="List Permissions Catalog",
)
async def list_permissions(
    request: Request,
    domain: Optional[str] = Query(None, description="Filter by permission domain"),
    action: Optional[str] = Query(None, description="Filter by permission action"),
    risk_level: Optional[str] = Query(None, description="Filter by risk level (LOW, STANDARD, SENSITIVE, CRITICAL)"),
    is_active: Optional[bool] = Query(None, description="Filter by active status"),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    service: PermissionService = Depends(get_permission_service),
) -> APIResponse[List[PermissionResponse]]:
    perms = await service.list_permissions(
        domain=domain,
        action=action,
        risk_level=risk_level,
        is_active=is_active,
        skip=skip,
        limit=limit,
    )
    return APIResponse(
        success=True,
        data=perms,
        message=f"Retrieved {len(perms)} permissions successfully.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.post(
    "/permissions",
    response_model=APIResponse[PermissionResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Register New Permission",
)
async def create_permission(
    data: PermissionCreate,
    request: Request,
    service: PermissionService = Depends(get_permission_service),
) -> APIResponse[PermissionResponse]:
    created = await service.create_permission(data)
    await service.session.commit()
    return APIResponse(
        success=True,
        data=created,
        message="Permission registered successfully.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.get(
    "/permissions/{permission_id}",
    response_model=APIResponse[PermissionResponse],
    status_code=status.HTTP_200_OK,
    summary="Get Permission by ID",
)
async def get_permission(
    permission_id: uuid.UUID,
    request: Request,
    service: PermissionService = Depends(get_permission_service),
) -> APIResponse[PermissionResponse]:
    perm = await service.get_permission(permission_id)
    return APIResponse(
        success=True,
        data=perm,
        message="Permission retrieved successfully.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


# ==============================================================================
# 2. Roles Endpoints
# ==============================================================================

@router.get(
    "/roles",
    response_model=APIResponse[List[RoleResponse]],
    status_code=status.HTTP_200_OK,
    summary="List Roles",
)
async def list_roles(
    request: Request,
    status_filter: Optional[str] = Query(None, alias="status", description="Filter by status (DRAFT, ACTIVE, DEPRECATED, ARCHIVED)"),
    is_system: Optional[bool] = Query(None, description="Filter by system role flag"),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    service: RoleService = Depends(get_role_service),
) -> APIResponse[List[RoleResponse]]:
    roles = await service.list_roles(status=status_filter, is_system=is_system, skip=skip, limit=limit)
    return APIResponse(
        success=True,
        data=roles,
        message=f"Retrieved {len(roles)} roles successfully.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.post(
    "/roles",
    response_model=APIResponse[RoleResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Create Configurable Role",
)
async def create_role(
    data: RoleCreate,
    request: Request,
    service: RoleService = Depends(get_role_service),
) -> APIResponse[RoleResponse]:
    role = await service.create_role(data)
    await service.session.commit()
    return APIResponse(
        success=True,
        data=role,
        message="Role created successfully with version 1.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.get(
    "/roles/{role_id}",
    response_model=APIResponse[RoleResponse],
    status_code=status.HTTP_200_OK,
    summary="Get Role Details",
)
async def get_role(
    role_id: uuid.UUID,
    request: Request,
    service: RoleService = Depends(get_role_service),
) -> APIResponse[RoleResponse]:
    role = await service.get_role(role_id)
    return APIResponse(
        success=True,
        data=role,
        message="Role details retrieved successfully.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.put(
    "/roles/{role_id}",
    response_model=APIResponse[RoleResponse],
    status_code=status.HTTP_200_OK,
    summary="Update Role Metadata (OCC Protected)",
)
async def update_role(
    role_id: uuid.UUID,
    data: RoleUpdate,
    request: Request,
    service: RoleService = Depends(get_role_service),
) -> APIResponse[RoleResponse]:
    updated_role = await service.update_role(role_id, data)
    await service.session.commit()
    return APIResponse(
        success=True,
        data=updated_role,
        message=f"Role updated successfully to version {updated_role.version}.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.put(
    "/roles/{role_id}/permissions",
    response_model=APIResponse[RoleResponse],
    status_code=status.HTTP_200_OK,
    summary="Update Role Permissions (OCC Protected)",
)
async def update_role_permissions(
    role_id: uuid.UUID,
    data: RolePermissionUpdate,
    request: Request,
    service: RoleService = Depends(get_role_service),
) -> APIResponse[RoleResponse]:
    updated_role = await service.update_role_permissions(role_id, data)
    await service.session.commit()
    return APIResponse(
        success=True,
        data=updated_role,
        message=f"Role permissions updated successfully to version {updated_role.version}.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.get(
    "/roles/{role_id}/history",
    response_model=APIResponse[List[RoleVersionHistoryResponse]],
    status_code=status.HTTP_200_OK,
    summary="Get Role Version History",
)
async def get_role_history(
    role_id: uuid.UUID,
    request: Request,
    service: RoleService = Depends(get_role_service),
) -> APIResponse[List[RoleVersionHistoryResponse]]:
    history = await service.get_role_history(role_id)
    return APIResponse(
        success=True,
        data=history,
        message=f"Retrieved {len(history)} version history records.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.delete(
    "/roles/{role_id}",
    response_model=APIResponse[None],
    status_code=status.HTTP_200_OK,
    summary="Delete Configurable Role (Protected by RESTRICT)",
)
async def delete_role(
    role_id: uuid.UUID,
    request: Request,
    service: RoleService = Depends(get_role_service),
) -> APIResponse[None]:
    await service.delete_role(role_id)
    await service.session.commit()
    return APIResponse(
        success=True,
        data=None,
        message="Role deleted successfully.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


# ==============================================================================
# 3. User Role Assignments Endpoints (Stage 4.2)
# ==============================================================================

@router.post(
    "/assignments",
    response_model=APIResponse[UserRoleAssignmentResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Assign Role to User with Organizational Scope",
)
async def assign_role(
    data: UserRoleAssignmentCreate,
    request: Request,
    current_user: User = Depends(get_current_user),
    service: RoleAssignmentService = Depends(get_role_assignment_service),
) -> APIResponse[UserRoleAssignmentResponse]:
    assignment = await service.assign_role(data, actor_id=current_user.id)
    await service.session.commit()

    if settings.ENVIRONMENT == "development":
        try:
            cred_file = Path(__file__).resolve().parents[4] / "TEST_CREDENTIALS.md"
            role_label = assignment.role.code if getattr(assignment, "role", None) else str(data.role_id)
            with cred_file.open("a", encoding="utf-8") as f:
                f.write(
                    f"- **Role Assigned:** `{role_label}` → User `{data.user_id}` (Scope: `{data.scope_type}`)\n"
                )
        except Exception:
            pass
    return APIResponse(
        success=True,
        data=assignment,
        message=f"Role '{assignment.role_code}' assigned to user with scope {assignment.scope_type}.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.get(
    "/assignments",
    response_model=APIResponse[List[UserRoleAssignmentResponse]],
    status_code=status.HTTP_200_OK,
    summary="List User Role Assignments",
)
async def list_assignments(
    request: Request,
    user_id: Optional[uuid.UUID] = Query(None, description="Filter by target user ID"),
    role_id: Optional[uuid.UUID] = Query(None, description="Filter by role ID"),
    status_filter: Optional[str] = Query(None, alias="status", description="Filter by status (ACTIVE, INACTIVE, REVOKED, EXPIRED)"),
    scope_type: Optional[str] = Query(None, description="Filter by scope type"),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    service: RoleAssignmentService = Depends(get_role_assignment_service),
    scope_service: ScopeResolverService = Depends(get_scope_resolver_service),
) -> APIResponse[List[UserRoleAssignmentResponse]]:
    actor_id = get_current_actor_id(request)
    # Area 5: Protection against unauthorized identity enumeration & information disclosure
    # Users can list their own assignments; querying another user or global listing requires 'access:assignment:read'
    if actor_id != SYSTEM_INTERNAL_ACTOR_ID and (user_id is None or user_id != actor_id):
        auth = await scope_service.is_authorized(actor_id, "access:assignment:read")
        if not auth.allowed:
            raise AuthorizationException(
                "Access denied: inspecting institutional role assignments requires 'access:assignment:read' permission."
            )

    assignments = await service.list_assignments(
        user_id=user_id,
        role_id=role_id,
        status_filter=status_filter,
        scope_type=scope_type,
        skip=skip,
        limit=limit,
    )
    return APIResponse(
        success=True,
        data=assignments,
        message=f"Retrieved {len(assignments)} role assignments successfully.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.get(
    "/assignments/{assignment_id}",
    response_model=APIResponse[UserRoleAssignmentResponse],
    status_code=status.HTTP_200_OK,
    summary="Get Assignment Details",
)
async def get_assignment(
    assignment_id: uuid.UUID,
    request: Request,
    service: RoleAssignmentService = Depends(get_role_assignment_service),
    scope_service: ScopeResolverService = Depends(get_scope_resolver_service),
) -> APIResponse[UserRoleAssignmentResponse]:
    actor_id = get_current_actor_id(request)
    assignment = await service.get_assignment(assignment_id)
    # Area 5: Protection against unauthorized assignment detail view
    if actor_id != SYSTEM_INTERNAL_ACTOR_ID and assignment.user_id != actor_id:
        auth = await scope_service.is_authorized(actor_id, "access:assignment:read")
        if not auth.allowed:
            raise AuthorizationException(
                "Access denied: viewing another user's role assignment requires 'access:assignment:read' permission."
            )

    return APIResponse(
        success=True,
        data=assignment,
        message="Role assignment retrieved successfully.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.post(
    "/assignments/{assignment_id}/revoke",
    response_model=APIResponse[UserRoleAssignmentResponse],
    status_code=status.HTTP_200_OK,
    summary="Revoke User Role Assignment",
)
async def revoke_assignment(
    assignment_id: uuid.UUID,
    data: UserRoleAssignmentRevoke,
    request: Request,
    service: RoleAssignmentService = Depends(get_role_assignment_service),
) -> APIResponse[UserRoleAssignmentResponse]:
    actor_id = get_current_actor_id(request)
    revoked = await service.revoke_assignment(
        assignment_id=assignment_id,
        reason=data.revocation_reason,
        actor_id=actor_id,
    )
    await service.session.commit()
    return APIResponse(
        success=True,
        data=revoked,
        message="Role assignment revoked successfully.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


# ==============================================================================
# 4. Scope Resolution Endpoints (Stage 4.2 Engine)
# ==============================================================================

@router.post(
    "/check-scope",
    response_model=APIResponse[ScopeCheckResponse],
    status_code=status.HTTP_200_OK,
    summary="Evaluate User Permission and Organizational Scope Boundary",
)
async def check_scope(
    data: ScopeCheckRequest,
    request: Request,
    service: ScopeResolverService = Depends(get_scope_resolver_service),
) -> APIResponse[ScopeCheckResponse]:
    """
    Evaluates organizational scope boundary containment for a user and target resource unit.
    Note: Scope containment is a prerequisite boundary check; full contextual authorization
    combining resource attributes, ownership, and environmental policies executes in Stage 4.3.
    """
    result = await service.is_authorized(
        user_id=data.user_id,
        permission_code=data.permission_code,
        target_unit_id=data.target_unit_id,
        target_user_id=data.target_user_id,
    )
    return APIResponse(
        success=True,
        data=result,
        message=f"Scope boundary check evaluated: {'ALLOW' if result.allowed else 'DENY'}.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.get(
    "/users/{user_id}/effective-scopes",
    response_model=APIResponse[UserEffectiveScopesResponse],
    status_code=status.HTTP_200_OK,
    summary="Get Consolidated Effective Scopes for User",
)
async def get_user_effective_scopes(
    user_id: uuid.UUID,
    request: Request,
    service: ScopeResolverService = Depends(get_scope_resolver_service),
) -> APIResponse[UserEffectiveScopesResponse]:
    actor_id = get_current_actor_id(request)
    # Area 5: Protection against unauthorized identity enumeration & information disclosure
    # Users can view their own effective scopes; viewing another user's scopes requires 'access:assignment:read'
    if actor_id != SYSTEM_INTERNAL_ACTOR_ID and actor_id != user_id:
        auth = await service.is_authorized(actor_id, "access:assignment:read")
        if not auth.allowed:
            raise AuthorizationException(
                "Access denied: viewing another user's effective scopes requires 'access:assignment:read' permission."
            )

    effective = await service.get_effective_user_scopes(user_id)
    return APIResponse(
        success=True,
        data=effective,
        message=f"Retrieved {len(effective.effective_permissions)} effective permissions for user.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


# ==============================================================================
# 5. Policy Administration Point (PAP) Endpoints (Stage 4.3)
# ==============================================================================

@router.post(
    "/policies",
    response_model=APIResponse[PolicyResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Create Draft Contextual ABAC Policy",
)
async def create_policy(
    data: PolicyCreate,
    request: Request,
    service: PolicyAdministrationService = Depends(get_pap_service),
) -> APIResponse[PolicyResponse]:
    actor_id = get_current_actor_id(request)
    created = await service.create_policy(data, actor_id=actor_id)
    await service.session.commit()
    return APIResponse(
        success=True,
        data=created,
        message="Policy created in DRAFT status (version 1).",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.get(
    "/policies",
    response_model=APIResponse[List[PolicyResponse]],
    status_code=status.HTTP_200_OK,
    summary="List Contextual ABAC Policies",
)
async def list_policies(
    request: Request,
    status_filter: Optional[str] = Query(None, alias="status"),
    target_action: Optional[str] = Query(None),
    target_resource_type: Optional[str] = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    service: PolicyAdministrationService = Depends(get_pap_service),
) -> APIResponse[List[PolicyResponse]]:
    policies = await service.list_policies(
        status_filter=status_filter,
        target_action=target_action,
        target_resource_type=target_resource_type,
        skip=skip,
        limit=limit,
    )
    return APIResponse(
        success=True,
        data=policies,
        message=f"Retrieved {len(policies)} policies successfully.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.get(
    "/policies/{policy_id}",
    response_model=APIResponse[PolicyResponse],
    status_code=status.HTTP_200_OK,
    summary="Get Policy Details",
)
async def get_policy(
    policy_id: uuid.UUID,
    request: Request,
    service: PolicyAdministrationService = Depends(get_pap_service),
) -> APIResponse[PolicyResponse]:
    policy = await service.get_policy(policy_id)
    return APIResponse(
        success=True,
        data=policy,
        message="Policy retrieved successfully.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.put(
    "/policies/{policy_id}",
    response_model=APIResponse[PolicyResponse],
    status_code=status.HTTP_200_OK,
    summary="Update Policy (OCC Protected; resets approval)",
)
async def update_policy(
    policy_id: uuid.UUID,
    data: PolicyUpdate,
    request: Request,
    service: PolicyAdministrationService = Depends(get_pap_service),
) -> APIResponse[PolicyResponse]:
    actor_id = get_current_actor_id(request)
    updated = await service.update_policy(policy_id, data, actor_id=actor_id)
    await service.session.commit()
    return APIResponse(
        success=True,
        data=updated,
        message=f"Policy updated to version {updated.version} (DRAFT pending re-approval).",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.post(
    "/policies/{policy_id}/approve",
    response_model=APIResponse[PolicyResponse],
    status_code=status.HTTP_200_OK,
    summary="Approve Policy Version (Enforces SoD Author & Editor Independence)",
)
async def approve_policy(
    policy_id: uuid.UUID,
    data: PolicyApproveRequest,
    request: Request,
    service: PolicyAdministrationService = Depends(get_pap_service),
) -> APIResponse[PolicyResponse]:
    actor_id = get_current_actor_id(request)
    approved = await service.approve_policy(policy_id, data, actor_id=actor_id)
    await service.session.commit()
    return APIResponse(
        success=True,
        data=approved,
        message=f"Policy version {approved.version} approved and cryptographically bound.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.post(
    "/policies/{policy_id}/activate",
    response_model=APIResponse[PolicyResponse],
    status_code=status.HTTP_200_OK,
    summary="Activate Approved Policy",
)
async def activate_policy(
    policy_id: uuid.UUID,
    data: PolicyActivateRequest,
    request: Request,
    service: PolicyAdministrationService = Depends(get_pap_service),
) -> APIResponse[PolicyResponse]:
    actor_id = get_current_actor_id(request)
    activated = await service.activate_policy(policy_id, data, actor_id=actor_id)
    await service.session.commit()
    return APIResponse(
        success=True,
        data=activated,
        message=f"Policy '{activated.code}' activated at version {activated.version}.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.post(
    "/policies/{policy_id}/deactivate",
    response_model=APIResponse[PolicyResponse],
    status_code=status.HTTP_200_OK,
    summary="Deactivate Policy",
)
async def deactivate_policy(
    policy_id: uuid.UUID,
    data: PolicyDeactivateRequest,
    request: Request,
    service: PolicyAdministrationService = Depends(get_pap_service),
) -> APIResponse[PolicyResponse]:
    actor_id = get_current_actor_id(request)
    deactivated = await service.deactivate_policy(policy_id, data, actor_id=actor_id)
    await service.session.commit()
    return APIResponse(
        success=True,
        data=deactivated,
        message=f"Policy '{deactivated.code}' deactivated.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.post(
    "/policies/{policy_id}/rollback",
    response_model=APIResponse[PolicyResponse],
    status_code=status.HTTP_200_OK,
    summary="Rollback Policy to Previous Version",
)
async def rollback_policy(
    policy_id: uuid.UUID,
    data: PolicyRollbackRequest,
    request: Request,
    service: PolicyAdministrationService = Depends(get_pap_service),
) -> APIResponse[PolicyResponse]:
    actor_id = get_current_actor_id(request)
    rolled = await service.rollback_policy(policy_id, data, actor_id=actor_id)
    await service.session.commit()
    return APIResponse(
        success=True,
        data=rolled,
        message=f"Policy rolled back to version {data.target_version} as new DRAFT version {rolled.version}.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.get(
    "/policies/{policy_id}/history",
    response_model=APIResponse[List[PolicyVersionHistoryResponse]],
    status_code=status.HTTP_200_OK,
    summary="Get Immutable Policy Version History",
)
async def get_policy_history(
    policy_id: uuid.UUID,
    request: Request,
    service: PolicyAdministrationService = Depends(get_pap_service),
) -> APIResponse[List[PolicyVersionHistoryResponse]]:
    history = await service.get_policy_history(policy_id)
    return APIResponse(
        success=True,
        data=history,
        message=f"Retrieved {len(history)} policy version history entries.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


# ==============================================================================
# 6. Network Zones, PDP Evaluation & Audit Endpoints (Stage 4.3)
# ==============================================================================

@router.post(
    "/network-zones",
    response_model=APIResponse[NetworkZoneResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Register Campus or Trusted Network Zone",
)
async def create_network_zone(
    data: NetworkZoneCreate,
    request: Request,
    service: NetworkZoneService = Depends(get_network_zone_service),
) -> APIResponse[NetworkZoneResponse]:
    zone = await service.create_zone(data)
    await service.session.commit()
    return APIResponse(
        success=True,
        data=zone,
        message=f"Network zone '{zone.zone_code}' registered ({zone.verification_status}).",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.get(
    "/network-zones",
    response_model=APIResponse[List[NetworkZoneResponse]],
    status_code=status.HTTP_200_OK,
    summary="List Registered Network Zones",
)
async def list_network_zones(
    request: Request,
    verification_status: Optional[str] = Query(None),
    service: NetworkZoneService = Depends(get_network_zone_service),
) -> APIResponse[List[NetworkZoneResponse]]:
    zones = await service.list_zones(verification_status=verification_status)
    return APIResponse(
        success=True,
        data=zones,
        message=f"Retrieved {len(zones)} network zones.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.post(
    "/network-zones/{zone_id}/verify",
    response_model=APIResponse[NetworkZoneResponse],
    status_code=status.HTTP_200_OK,
    summary="Verify Campus Network Zone",
)
async def verify_network_zone(
    zone_id: uuid.UUID,
    _data: NetworkZoneVerifyRequest,
    request: Request,
    service: NetworkZoneService = Depends(get_network_zone_service),
) -> APIResponse[NetworkZoneResponse]:
    actor_id = get_current_actor_id(request)
    zone = await service.verify_zone(zone_id, actor_id=actor_id)
    await service.session.commit()
    return APIResponse(
        success=True,
        data=zone,
        message=f"Network zone '{zone.zone_code}' marked VERIFIED.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.post(
    "/evaluate",
    response_model=APIResponse[AuthorizationEvaluationResponse],
    status_code=status.HTTP_200_OK,
    summary="Evaluate Contextual Authorization via Policy Decision Point (PDP)",
)
async def evaluate_authorization(
    data: AuthorizationEvaluationRequest,
    request: Request,
    pdp: PolicyDecisionPoint = Depends(get_pdp_service),
) -> APIResponse[AuthorizationEvaluationResponse]:
    client_ip = extract_verified_client_ip(request)
    corr_id = request.headers.get("X-Request-ID") or get_correlation_id()
    pdp_req = AuthorizationRequest(
        subject_id=data.subject_id,
        action=data.action,
        resource_type=data.resource_type,
        resource_id=data.resource_id,
        target_unit_id=data.target_unit_id,
        target_user_id=data.target_user_id,
        expected_university_id=data.expected_university_id,
        client_ip=client_ip,
        client_metadata=data.client_metadata,
        correlation_id=corr_id,
    )
    decision = await pdp.evaluate(pdp_req)
    return APIResponse(
        success=True,
        data=decision,
        message=f"PDP evaluation completed: {decision.decision} ({decision.decision_code}).",
        request_id=corr_id,
    )


@router.get(
    "/audit-events",
    response_model=APIResponse[List[AuthorizationAuditEventResponse]],
    status_code=status.HTTP_200_OK,
    summary="Query Authorization Audit Events",
)
async def list_audit_events(
    request: Request,
    subject_id: Optional[uuid.UUID] = Query(None),
    decision: Optional[str] = Query(None),
    action: Optional[str] = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    session: AsyncSession = Depends(get_db),
    scope_service: ScopeResolverService = Depends(get_scope_resolver_service),
) -> APIResponse[List[AuthorizationAuditEventResponse]]:
    actor_id = get_current_actor_id(request)
    if actor_id != SYSTEM_INTERNAL_ACTOR_ID and (subject_id is None or subject_id != actor_id):
        auth = await scope_service.is_authorized(actor_id, "audit:log:read")
        if not auth.allowed:
            raise AuthorizationException(
                "Access denied: inspecting authorization audit logs requires 'audit:log:read' permission."
            )
    repo = AccessControlAuditRepository(session)
    events = await repo.list_events(
        subject_id=subject_id,
        decision=decision,
        action=action,
        skip=skip,
        limit=limit,
    )
    return APIResponse(
        success=True,
        data=[AuthorizationAuditEventResponse.model_validate(e) for e in events],
        message=f"Retrieved {len(events)} audit events.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


# ==============================================================================
# 7. Separation of Duties (SoD) Matrix Endpoints (Stage 4.4)
# ==============================================================================

@router.get(
    "/sod-rules",
    response_model=APIResponse[List[SoDConflictRuleResponse]],
    status_code=status.HTTP_200_OK,
    summary="List Separation of Duties (SoD) Conflict Rules",
)
async def list_sod_rules(
    request: Request,
    is_active: Optional[bool] = Query(None),
    service: SoDService = Depends(get_sod_service),
) -> APIResponse[List[SoDConflictRuleResponse]]:
    rules = await service.list_rules(is_active=is_active)
    return APIResponse(
        success=True,
        data=rules,
        message=f"Retrieved {len(rules)} SoD rules.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.post(
    "/sod-rules",
    response_model=APIResponse[SoDConflictRuleResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Create Separation of Duties (SoD) Conflict Rule",
)
async def create_sod_rule(
    data: SoDConflictRuleCreate,
    request: Request,
    service: SoDService = Depends(get_sod_service),
) -> APIResponse[SoDConflictRuleResponse]:
    rule = await service.create_rule(data)
    await service.session.commit()
    return APIResponse(
        success=True,
        data=rule,
        message=f"SoD conflict rule '{rule.rule_code}' created.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.post(
    "/sod-rules/check",
    response_model=APIResponse[SoDCheckResponse],
    status_code=status.HTTP_200_OK,
    summary="Evaluate SoD Conflicts for Candidate Permissions",
)
async def check_sod_conflicts(
    data: SoDCheckRequest,
    request: Request,
    service: SoDService = Depends(get_sod_service),
) -> APIResponse[SoDCheckResponse]:
    result = await service.check_user_sod_conflicts(
        user_id=data.user_id,
        candidate_permissions=data.candidate_permissions,
        scope_type=data.scope_type,
        scope_unit_id=data.scope_unit_id,
    )
    return APIResponse(
        success=True,
        data=result,
        message="SoD validation passed." if result.passed else f"SoD conflict detected ({len(result.conflicts)}).",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


# ==============================================================================
# 8. Two-Person Quorum Approval Endpoints (Stage 4.4)
# ==============================================================================

@router.post(
    "/approvals",
    response_model=APIResponse[ApprovalRequestResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Create Two-Person Approval Request",
)
async def create_approval_request(
    data: ApprovalRequestCreate,
    request: Request,
    service: ApprovalRequestService = Depends(get_approval_service),
) -> APIResponse[ApprovalRequestResponse]:
    actor_id = get_current_actor_id(request)
    created = await service.create_request(data, requester_id=actor_id)
    await service.session.commit()
    return APIResponse(
        success=True,
        data=created,
        message="Approval request created in PENDING_REVIEW status.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.get(
    "/approvals",
    response_model=APIResponse[List[ApprovalRequestResponse]],
    status_code=status.HTTP_200_OK,
    summary="List Approval Requests",
)
async def list_approval_requests(
    request: Request,
    requester_id: Optional[uuid.UUID] = Query(None),
    approval_status: Optional[str] = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    service: ApprovalRequestService = Depends(get_approval_service),
) -> APIResponse[List[ApprovalRequestResponse]]:
    items = await service.list_requests(
        requester_id=requester_id,
        approval_status=approval_status,
        skip=skip,
        limit=limit,
    )
    return APIResponse(
        success=True,
        data=items,
        message=f"Retrieved {len(items)} approval requests.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.get(
    "/approvals/{request_id}",
    response_model=APIResponse[ApprovalRequestResponse],
    status_code=status.HTTP_200_OK,
    summary="Get Approval Request Details",
)
async def get_approval_request(
    request_id: uuid.UUID,
    request: Request,
    service: ApprovalRequestService = Depends(get_approval_service),
) -> APIResponse[ApprovalRequestResponse]:
    item = await service.get_request(request_id)
    return APIResponse(
        success=True,
        data=item,
        message="Approval request retrieved successfully.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.post(
    "/approvals/{request_id}/recommend",
    response_model=APIResponse[ApprovalRequestResponse],
    status_code=status.HTTP_200_OK,
    summary="Endorse/Recommend Approval Request",
)
async def recommend_approval_request(
    request_id: uuid.UUID,
    data: ApprovalActionRequest,
    request: Request,
    service: ApprovalRequestService = Depends(get_approval_service),
) -> APIResponse[ApprovalRequestResponse]:
    actor_id = get_current_actor_id(request)
    updated = await service.recommend_request(request_id, data, recommender_id=actor_id)
    await service.session.commit()
    return APIResponse(
        success=True,
        data=updated,
        message="Approval request recommended.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.post(
    "/approvals/{request_id}/approve",
    response_model=APIResponse[ApprovalRequestResponse],
    status_code=status.HTTP_200_OK,
    summary="Approve Two-Person Quorum Request",
)
async def approve_approval_request(
    request_id: uuid.UUID,
    data: ApprovalActionRequest,
    request: Request,
    service: ApprovalRequestService = Depends(get_approval_service),
) -> APIResponse[ApprovalRequestResponse]:
    actor_id = get_current_actor_id(request)
    updated = await service.approve_request(request_id, data, approver_id=actor_id)
    await service.session.commit()
    return APIResponse(
        success=True,
        data=updated,
        message="Approval request approved.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.post(
    "/approvals/{request_id}/reject",
    response_model=APIResponse[ApprovalRequestResponse],
    status_code=status.HTTP_200_OK,
    summary="Reject Approval Request",
)
async def reject_approval_request(
    request_id: uuid.UUID,
    data: ApprovalActionRequest,
    request: Request,
    service: ApprovalRequestService = Depends(get_approval_service),
) -> APIResponse[ApprovalRequestResponse]:
    actor_id = get_current_actor_id(request)
    updated = await service.reject_request(request_id, data, actor_id=actor_id)
    await service.session.commit()
    return APIResponse(
        success=True,
        data=updated,
        message="Approval request rejected.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.post(
    "/approvals/{request_id}/cancel",
    response_model=APIResponse[ApprovalRequestResponse],
    status_code=status.HTTP_200_OK,
    summary="Cancel Pending Approval Request",
)
async def cancel_approval_request(
    request_id: uuid.UUID,
    request: Request,
    service: ApprovalRequestService = Depends(get_approval_service),
) -> APIResponse[ApprovalRequestResponse]:
    actor_id = get_current_actor_id(request)
    updated = await service.cancel_request(request_id, actor_id=actor_id)
    await service.session.commit()
    return APIResponse(
        success=True,
        data=updated,
        message="Approval request cancelled.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.post(
    "/approvals/{request_id}/enact",
    response_model=APIResponse[ApprovalRequestResponse],
    status_code=status.HTTP_200_OK,
    summary="Enact Approved Request",
)
async def enact_approval_request(
    request_id: uuid.UUID,
    request: Request,
    service: ApprovalRequestService = Depends(get_approval_service),
) -> APIResponse[ApprovalRequestResponse]:
    actor_id = get_current_actor_id(request)
    updated = await service.enact_request(request_id, executor_id=actor_id)
    await service.session.commit()
    return APIResponse(
        success=True,
        data=updated,
        message="Approved request enacted.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


# ==============================================================================
# 9. Temporary Operational Delegation Endpoints (Stage 4.4)
# ==============================================================================

@router.post(
    "/delegations",
    response_model=APIResponse[DelegationResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Create Time-Bounded Operational Delegation",
)
async def create_delegation(
    data: DelegationCreate,
    request: Request,
    service: DelegationService = Depends(get_delegation_service),
) -> APIResponse[DelegationResponse]:
    actor_id = get_current_actor_id(request)
    created = await service.create_delegation(data, delegator_id=actor_id)
    await service.session.commit()
    return APIResponse(
        success=True,
        data=created,
        message="Temporary operational delegation created.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.get(
    "/delegations",
    response_model=APIResponse[List[DelegationResponse]],
    status_code=status.HTTP_200_OK,
    summary="List Operational Delegations",
)
async def list_delegations(
    request: Request,
    delegator_id: Optional[uuid.UUID] = Query(None),
    delegatee_id: Optional[uuid.UUID] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    service: DelegationService = Depends(get_delegation_service),
) -> APIResponse[List[DelegationResponse]]:
    items = await service.list_delegations(
        delegator_id=delegator_id,
        delegatee_id=delegatee_id,
        status_filter=status_filter,
        skip=skip,
        limit=limit,
    )
    return APIResponse(
        success=True,
        data=items,
        message=f"Retrieved {len(items)} delegations.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.get(
    "/delegations/{delegation_id}",
    response_model=APIResponse[DelegationResponse],
    status_code=status.HTTP_200_OK,
    summary="Get Delegation Details",
)
async def get_delegation(
    delegation_id: uuid.UUID,
    request: Request,
    service: DelegationService = Depends(get_delegation_service),
) -> APIResponse[DelegationResponse]:
    item = await service.get_delegation(delegation_id)
    return APIResponse(
        success=True,
        data=item,
        message="Delegation retrieved successfully.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.post(
    "/delegations/{delegation_id}/revoke",
    response_model=APIResponse[DelegationResponse],
    status_code=status.HTTP_200_OK,
    summary="Revoke Active Operational Delegation",
)
async def revoke_delegation(
    delegation_id: uuid.UUID,
    data: DelegationRevokeRequest,
    request: Request,
    service: DelegationService = Depends(get_delegation_service),
) -> APIResponse[DelegationResponse]:
    actor_id = get_current_actor_id(request)
    revoked = await service.revoke_delegation(
        delegation_id,
        reason=data.revocation_reason,
        actor_id=actor_id,
        is_system_override=(actor_id == SYSTEM_INTERNAL_ACTOR_ID),
    )
    await service.session.commit()
    return APIResponse(
        success=True,
        data=revoked,
        message="Delegation revoked immediately.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


# ==============================================================================
# 10. Central Authorization Engine & Cache Sync Endpoints (Stage 4.5)
# ==============================================================================

@router.get(
    "/me/authorization-summary",
    response_model=APIResponse[UserEffectiveScopesResponse],
    status_code=status.HTTP_200_OK,
    summary="Get Authenticated User's Consolidated Authorization Summary",
)
async def get_my_authorization_summary(
    request: Request,
    current_user: User = Depends(get_current_user),
    scope_service: ScopeResolverService = Depends(get_scope_resolver_service),
) -> APIResponse[UserEffectiveScopesResponse]:
    effective = await scope_service.get_effective_user_scopes(current_user.id)
    return APIResponse(
        success=True,
        data=effective,
        message=f"Resolved {len(effective.effective_permissions)} effective permissions for authenticated user.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.post(
    "/cache/sync-outbox",
    response_model=APIResponse[dict],
    status_code=status.HTTP_200_OK,
    summary="Synchronize Transactional Outbox Events to Authorization Cache",
)
async def sync_authorization_outbox(
    request: Request,
    _authz: AuthorizationContext = Depends(require_permission("access:role:manage")),
    session: AsyncSession = Depends(get_db),
) -> APIResponse[dict]:
    synced = await authz_cache_manager.sync_outbox_events(session)
    await session.commit()
    return APIResponse(
        success=True,
        data={"synced_events": synced},
        message=f"Synchronized {synced} authorization outbox events.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


# ==============================================================================
# 11. Periodic Access Certification & Tamper-Evident Audit Endpoints (Stage 4.6)
# ==============================================================================

@router.post(
    "/certifications/campaigns",
    response_model=APIResponse[CertificationCampaignResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Create and Launch Periodic Access Certification Campaign",
)
async def create_certification_campaign(
    data: CertificationCampaignCreate,
    request: Request,
    service: AccessCertificationService = Depends(get_certification_service),
) -> APIResponse[CertificationCampaignResponse]:
    actor_id = get_current_actor_id(request)
    campaign = await service.create_campaign(data, actor_id=actor_id)
    await service.session.commit()
    return APIResponse(
        success=True,
        data=campaign,
        message=f"Certification campaign '{campaign.campaign_code}' launched with {campaign.items_count} review items.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.get(
    "/certifications/campaigns",
    response_model=APIResponse[List[CertificationCampaignResponse]],
    status_code=status.HTTP_200_OK,
    summary="List Access Certification Campaigns",
)
async def list_certification_campaigns(
    request: Request,
    status_filter: Optional[str] = Query(None, alias="status"),
    service: AccessCertificationService = Depends(get_certification_service),
) -> APIResponse[List[CertificationCampaignResponse]]:
    campaigns = await service.list_campaigns(status_filter=status_filter)
    return APIResponse(
        success=True,
        data=campaigns,
        message=f"Retrieved {len(campaigns)} certification campaigns.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.get(
    "/certifications/campaigns/{campaign_id}",
    response_model=APIResponse[CertificationCampaignResponse],
    status_code=status.HTTP_200_OK,
    summary="Get Certification Campaign Summary",
)
async def get_certification_campaign(
    campaign_id: uuid.UUID,
    request: Request,
    service: AccessCertificationService = Depends(get_certification_service),
) -> APIResponse[CertificationCampaignResponse]:
    campaign = await service.get_campaign(campaign_id)
    return APIResponse(
        success=True,
        data=campaign,
        message="Certification campaign retrieved.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.get(
    "/certifications/campaigns/{campaign_id}/items",
    response_model=APIResponse[List[CertificationItemResponse]],
    status_code=status.HTTP_200_OK,
    summary="List Access Certification Review Items",
)
async def list_certification_items(
    campaign_id: uuid.UUID,
    request: Request,
    decision: Optional[str] = Query(None),
    service: AccessCertificationService = Depends(get_certification_service),
) -> APIResponse[List[CertificationItemResponse]]:
    items = await service.list_campaign_items(campaign_id, decision=decision)
    return APIResponse(
        success=True,
        data=items,
        message=f"Retrieved {len(items)} certification items.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.post(
    "/certifications/items/{item_id}/decide",
    response_model=APIResponse[CertificationItemResponse],
    status_code=status.HTTP_200_OK,
    summary="Certify or Revoke User Role Assignment",
)
async def decide_certification_item(
    item_id: uuid.UUID,
    data: CertificationDecisionRequest,
    request: Request,
    service: AccessCertificationService = Depends(get_certification_service),
) -> APIResponse[CertificationItemResponse]:
    actor_id = get_current_actor_id(request)
    decided = await service.decide_item(item_id, data, reviewer_id=actor_id)
    await service.session.commit()
    return APIResponse(
        success=True,
        data=decided,
        message=f"Certification item marked '{decided.decision}'.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.post(
    "/certifications/campaigns/{campaign_id}/complete",
    response_model=APIResponse[CertificationCampaignResponse],
    status_code=status.HTTP_200_OK,
    summary="Complete Access Certification Campaign",
)
async def complete_certification_campaign(
    campaign_id: uuid.UUID,
    request: Request,
    service: AccessCertificationService = Depends(get_certification_service),
) -> APIResponse[CertificationCampaignResponse]:
    completed = await service.complete_campaign(campaign_id)
    await service.session.commit()
    return APIResponse(
        success=True,
        data=completed,
        message=f"Certification campaign '{completed.campaign_code}' completed.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.get(
    "/audit-events/verify-chain",
    response_model=APIResponse[AuditChainVerificationResponse],
    status_code=status.HTTP_200_OK,
    summary="Verify Tamper-Evident Authorization Audit Hash Chain",
)
async def verify_audit_event_chain(
    request: Request,
    service: AuditVerificationService = Depends(get_audit_verification_service),
) -> APIResponse[AuditChainVerificationResponse]:
    result = await service.verify_audit_chain()
    return APIResponse(
        success=True,
        data=result,
        message=(
            f"Audit chain intact ({result.verified_count}/{result.total_checked} records verified)."
            if result.chain_intact
            else f"Audit chain integrity failure ({len(result.broken_decision_ids)} broken records)."
        ),
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )
