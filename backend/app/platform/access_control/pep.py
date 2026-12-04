import uuid
from typing import Any, Callable, Dict, Optional
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AuthenticationException, AuthorizationException
from app.core.logging import get_correlation_id
from app.core.security import decode_jwt
from app.database.dependencies import get_db
from app.platform.access_control.environment import extract_verified_client_ip
from app.platform.access_control.pdp import AuthorizationRequest, PolicyDecisionPoint
from app.platform.access_control.schemas import AuthorizationEvaluationResponse

_bearer = HTTPBearer(auto_error=False)


async def evaluate_and_enforce_policy(
    *,
    session: AsyncSession,
    pdp_request: AuthorizationRequest,
) -> AuthorizationEvaluationResponse:
    """
    Executes PDP evaluation and enforces uniform opaque 403 ACCESS_DENIED on denial
    (preventing external resource existence or ownership enumeration, Section 11.6.3).
    """
    pdp = PolicyDecisionPoint(session)
    decision = await pdp.evaluate(pdp_request)
    if not decision.allowed:
        exc = AuthorizationException(
            message="Access denied: you are not authorized to perform this operation on the requested resource."
        )
        exc.code = "ACCESS_DENIED"
        raise exc
    return decision


def require_policy(
    action: str,
    resource_type: str,
    *,
    resource_id_param: Optional[str] = None,
    university_id_param: Optional[str] = None,
) -> Callable[..., Any]:
    """
    FastAPI Policy Enforcement Point (PEP) route dependency (Section 11.1).
    Validates Bearer JWT claims, extracts proxy-verified client IP, strips spoofable client
    claims, invokes PDP, and enforces opaque 403 ACCESS_DENIED on failure.
    """

    async def _dependency(
        request: Request,
        credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer),
        session: AsyncSession = Depends(get_db),
    ) -> AuthorizationEvaluationResponse:
        if not credentials or not credentials.credentials:
            raise AuthenticationException("Authorization header with Bearer token is required.")

        claims = decode_jwt(credentials.credentials)
        if claims.get("type") != "access":
            raise AuthenticationException("Invalid token type. Access token required.")

        try:
            subject_id = uuid.UUID(str(claims["sub"]))
        except (KeyError, ValueError) as exc:
            raise AuthenticationException("Malformed subject claim in token.") from exc

        # Extract verified client IP (raises 400 on malformed/ambiguous/excessive proxy chains)
        client_ip = extract_verified_client_ip(request)

        resource_id: Optional[uuid.UUID] = None
        if resource_id_param and resource_id_param in request.path_params:
            try:
                resource_id = uuid.UUID(str(request.path_params[resource_id_param]))
            except ValueError as exc:
                raise AuthorizationException("Access denied.") from exc

        university_id: Optional[uuid.UUID] = None
        if university_id_param and university_id_param in request.path_params:
            try:
                university_id = uuid.UUID(str(request.path_params[university_id_param]))
            except ValueError:
                university_id = None

        pdp_req = AuthorizationRequest(
            subject_id=subject_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            expected_university_id=university_id,
            client_ip=client_ip,
            jwt_claims=claims,
            correlation_id=request.headers.get("X-Request-ID") or get_correlation_id(),
            verify_live_session=True,
        )
        return await evaluate_and_enforce_policy(session=session, pdp_request=pdp_req)

    return _dependency
