import uuid
from typing import List, Optional
from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_correlation_id
from app.database.dependencies import get_db
from app.platform.access_control.enforcement import AuthorizationContext, require_permission
from app.platform.audit.schemas import AuditChainVerifyResponse, AuditLogResponse
from app.platform.audit.services import AuditService
from app.schemas.response import APIResponse

router = APIRouter(prefix="/audit", tags=["Institutional Audit Ledger"])


def get_audit_service(session: AsyncSession = Depends(get_db)) -> AuditService:
    return AuditService(session)


@router.get(
    "/logs",
    response_model=APIResponse[List[AuditLogResponse]],
    status_code=status.HTTP_200_OK,
    summary="Query Scoped Institutional Audit Logs",
)
async def list_institutional_audit_logs(
    request: Request,
    module: Optional[str] = Query(None),
    entity_type: Optional[str] = Query(None),
    entity_id: Optional[uuid.UUID] = Query(None),
    actor_id: Optional[uuid.UUID] = Query(None),
    action: Optional[str] = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    authz: AuthorizationContext = Depends(require_permission("audit:log:read")),
    service: AuditService = Depends(get_audit_service),
) -> APIResponse[List[AuditLogResponse]]:
    logs = await service.list_logs(
        module=module,
        entity_type=entity_type,
        entity_id=entity_id,
        actor_id=actor_id,
        action=action,
        scope_filter=authz.scope_filter,
        skip=skip,
        limit=limit,
    )
    return APIResponse(
        success=True,
        data=logs,
        message=f"Retrieved {len(logs)} institutional audit logs.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.get(
    "/verify-chain",
    response_model=APIResponse[AuditChainVerifyResponse],
    status_code=status.HTTP_200_OK,
    summary="Verify Institutional Audit Ledger Hash-Chain Integrity",
)
async def verify_institutional_audit_chain(
    request: Request,
    _authz: AuthorizationContext = Depends(require_permission("audit:log:read")),
    service: AuditService = Depends(get_audit_service),
) -> APIResponse[AuditChainVerifyResponse]:
    res = await service.verify_chain()
    return APIResponse(
        success=True,
        data=res,
        message=(
            f"Institutional audit chain intact ({res.verified_count}/{res.total_checked} records verified)."
            if res.chain_intact
            else f"Audit chain integrity failure ({len(res.broken_event_ids)} broken records)."
        ),
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )
