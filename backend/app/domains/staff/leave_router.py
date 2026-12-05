import uuid
from typing import List, Optional

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_correlation_id
from app.database.dependencies import get_db
from app.domains.staff.leave_schemas import (
    StaffLeaveDecision,
    StaffLeaveRequestCreate,
    StaffLeaveRequestResponse,
)
from app.domains.staff.leave_services import StaffLeaveService
from app.platform.access_control.enforcement import AuthorizationContext, require_permission
from app.schemas.response import APIResponse

router = APIRouter(prefix="/staff/leave-requests", tags=["Staff Leave"])


def get_staff_leave_service(session: AsyncSession = Depends(get_db)) -> StaffLeaveService:
    return StaffLeaveService(session)


@router.post(
    "",
    response_model=APIResponse[StaffLeaveRequestResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Submit Staff Leave Request",
)
async def submit_leave_request(
    data: StaffLeaveRequestCreate,
    request: Request,
    authz: AuthorizationContext = Depends(require_permission("staff:leave:request")),
    service: StaffLeaveService = Depends(get_staff_leave_service),
) -> APIResponse[StaffLeaveRequestResponse]:
    created = await service.submit(data, user_id=authz.subject_id)
    await service.session.commit()
    return APIResponse(
        success=True,
        data=created,
        message="Leave request submitted.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.get(
    "/mine",
    response_model=APIResponse[List[StaffLeaveRequestResponse]],
    status_code=status.HTTP_200_OK,
    summary="List My Staff Leave Requests",
)
async def list_my_leave_requests(
    request: Request,
    authz: AuthorizationContext = Depends(require_permission("staff:leave:request")),
    service: StaffLeaveService = Depends(get_staff_leave_service),
) -> APIResponse[List[StaffLeaveRequestResponse]]:
    items = await service.list_mine(user_id=authz.subject_id)
    return APIResponse(
        success=True,
        data=items,
        message=f"Retrieved {len(items)} leave requests.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.get(
    "",
    response_model=APIResponse[List[StaffLeaveRequestResponse]],
    status_code=status.HTTP_200_OK,
    summary="List School Leave Requests",
)
async def list_school_leave_requests(
    request: Request,
    leave_status: Optional[str] = Query(None, alias="status", pattern="^(PENDING|APPROVED|REJECTED)$"),
    authz: AuthorizationContext = Depends(require_permission("staff:leave:read")),
    service: StaffLeaveService = Depends(get_staff_leave_service),
) -> APIResponse[List[StaffLeaveRequestResponse]]:
    items = await service.list_for_dean(scope_filter=authz.scope_filter, status=leave_status)
    return APIResponse(
        success=True,
        data=items,
        message=f"Retrieved {len(items)} school leave requests.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.post(
    "/{request_id}/decision",
    response_model=APIResponse[StaffLeaveRequestResponse],
    status_code=status.HTTP_200_OK,
    summary="Approve or Reject Staff Leave Request",
)
async def decide_leave_request(
    request_id: uuid.UUID,
    data: StaffLeaveDecision,
    request: Request,
    authz: AuthorizationContext = Depends(require_permission("staff:leave:decide")),
    service: StaffLeaveService = Depends(get_staff_leave_service),
) -> APIResponse[StaffLeaveRequestResponse]:
    updated = await service.decide(
        request_id,
        data,
        actor_id=authz.subject_id,
        scope_filter=authz.scope_filter,
    )
    await service.session.commit()
    return APIResponse(
        success=True,
        data=updated,
        message=f"Leave request {data.decision.lower()}.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )
