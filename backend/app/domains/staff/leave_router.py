import uuid
from typing import List, Optional

from fastapi import APIRouter, Depends, Query, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.datastructures import UploadFile

from app.core.logging import get_correlation_id
from app.database.dependencies import get_db
from app.core.exceptions import BadRequestException
from app.domains.on_duty_proof import (
    on_duty_proof_response,
    parse_json_model,
    parse_multipart_model,
    read_on_duty_proof,
)
from app.domains.on_duty_reasons import OnDutyReasonService
from app.domains.staff.leave_schemas import (
    StaffLeaveDecision,
    StaffLeaveRequestCreate,
    StaffLeaveRequestResponse,
)
from app.domains.students.on_duty_schemas import OnDutyReasonResponse
from app.domains.staff.leave_services import StaffLeaveService
from app.platform.access_control.enforcement import AuthorizationContext, require_permission
from app.schemas.response import APIResponse

router = APIRouter(prefix="/staff/leave-requests", tags=["Staff Leave"])


def get_staff_leave_service(session: AsyncSession = Depends(get_db)) -> StaffLeaveService:
    return StaffLeaveService(session)


def get_on_duty_reason_service(
    session: AsyncSession = Depends(get_db),
) -> OnDutyReasonService:
    return OnDutyReasonService(session)


@router.post(
    "",
    response_model=APIResponse[StaffLeaveRequestResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Submit Staff Leave Request",
)
async def submit_leave_request(
    request: Request,
    authz: AuthorizationContext = Depends(require_permission("staff:leave:request")),
    service: StaffLeaveService = Depends(get_staff_leave_service),
) -> APIResponse[StaffLeaveRequestResponse]:
    content_type = request.headers.get("content-type", "").lower()
    if content_type.startswith("multipart/form-data"):
        form = await request.form()
        raw_data = form.get("data")
        if not isinstance(raw_data, str):
            raise BadRequestException("Multipart request must include the request data.")
        parsed_data = parse_multipart_model(StaffLeaveRequestCreate, raw_data)
        raw_proof = form.get("proof")
        if raw_proof is not None and not isinstance(raw_proof, UploadFile):
            raise BadRequestException("The proof upload is invalid.")
        parsed_proof = await read_on_duty_proof(raw_proof) if raw_proof else None
    else:
        parsed_data = parse_json_model(StaffLeaveRequestCreate, await request.json())
        parsed_proof = None
    created = await service.submit(parsed_data, user_id=authz.subject_id, proof=parsed_proof)
    await service.session.commit()
    return APIResponse(
        success=True,
        data=created,
        message="Leave request submitted.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.get(
    "/on-duty-reasons",
    response_model=APIResponse[List[OnDutyReasonResponse]],
    status_code=status.HTTP_200_OK,
    summary="List Active On Duty Purposes for Staff",
)
async def list_staff_on_duty_reasons(
    request: Request,
    authz: AuthorizationContext = Depends(require_permission("staff:leave:request")),
    service: OnDutyReasonService = Depends(get_on_duty_reason_service),
) -> APIResponse[List[OnDutyReasonResponse]]:
    items = await service.list_for_staff(authz.subject_id)
    return APIResponse(
        success=True,
        data=items,
        message=f"Retrieved {len(items)} active On Duty purposes.",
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
    "/mine/{request_id}/proof",
    status_code=status.HTTP_200_OK,
    summary="Download My On Duty Proof",
)
async def download_my_leave_proof(
    request_id: uuid.UUID,
    authz: AuthorizationContext = Depends(require_permission("staff:leave:request")),
    service: StaffLeaveService = Depends(get_staff_leave_service),
) -> Response:
    proof = await service.get_proof(
        request_id,
        actor_id=authz.subject_id,
        scope_filter=authz.scope_filter,
        requester_only=True,
    )
    await service.session.commit()
    return on_duty_proof_response(proof)


@router.get(
    "/{request_id}/proof",
    status_code=status.HTTP_200_OK,
    summary="Download Staff On Duty Proof",
)
async def download_staff_leave_proof(
    request_id: uuid.UUID,
    authz: AuthorizationContext = Depends(require_permission("staff:leave:read")),
    service: StaffLeaveService = Depends(get_staff_leave_service),
) -> Response:
    proof = await service.get_proof(
        request_id,
        actor_id=authz.subject_id,
        scope_filter=authz.scope_filter,
    )
    await service.session.commit()
    return on_duty_proof_response(proof)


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
    items = await service.list_for_approver(
        user_id=authz.subject_id,
        scope_filter=authz.scope_filter,
        status=leave_status,
    )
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
