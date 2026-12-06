import uuid
from typing import List

from fastapi import APIRouter, Depends, Query, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.datastructures import UploadFile

from app.core.exceptions import BadRequestException
from app.core.logging import get_correlation_id
from app.database.dependencies import get_db
from app.domains.on_duty_proof import (
    on_duty_proof_response,
    parse_json_model,
    parse_multipart_model,
    read_on_duty_proof,
)
from app.domains.on_duty_reasons import OnDutyReasonService
from app.domains.students.on_duty_schemas import (
    ClassCoordinatorAssignmentInput,
    ClassCoordinatorDirectoryResponse,
    ClassCoordinatorRosterResponse,
    ClassSectionCreate,
    ClassSectionUpdate,
    OnDutyReasonAdminDirectoryResponse,
    OnDutyReasonCreate,
    OnDutyReasonResponse,
    StudentOnDutyDecision,
    StudentOnDutyRequestCreate,
    StudentOnDutyRequestResponse,
)
from app.domains.students.on_duty_service import StudentOnDutyService
from app.domains.students.schemas import StudentDetailResponse
from app.platform.access_control.enforcement import AuthorizationContext, require_permission
from app.schemas.response import APIResponse

router = APIRouter(prefix="/students/on-duty-requests", tags=["Student On Duty"])
coordinator_router = APIRouter(
    prefix="/academic/class-coordinators",
    tags=["Class Coordinator Assignments"],
)
reason_admin_router = APIRouter(
    prefix="/academic/on-duty-reasons",
    tags=["On Duty Purposes"],
)


def get_student_on_duty_service(
    session: AsyncSession = Depends(get_db),
) -> StudentOnDutyService:
    return StudentOnDutyService(session)


def get_on_duty_reason_service(
    session: AsyncSession = Depends(get_db),
) -> OnDutyReasonService:
    return OnDutyReasonService(session)


@router.post(
    "",
    response_model=APIResponse[StudentOnDutyRequestResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Submit Student On Duty Request",
)
async def submit_student_on_duty_request(
    request: Request,
    authz: AuthorizationContext = Depends(require_permission("student:od:request")),
    service: StudentOnDutyService = Depends(get_student_on_duty_service),
) -> APIResponse[StudentOnDutyRequestResponse]:
    content_type = request.headers.get("content-type", "").lower()
    if not content_type.startswith("multipart/form-data"):
        parse_json_model(StudentOnDutyRequestCreate, await request.json())
        raise BadRequestException("A proof file is required for Student On Duty requests.")
    form = await request.form()
    raw_data = form.get("data")
    if not isinstance(raw_data, str):
        raise BadRequestException("Multipart request must include the request data.")
    parsed_data = parse_multipart_model(StudentOnDutyRequestCreate, raw_data)
    raw_proof = form.get("proof")
    if not isinstance(raw_proof, UploadFile):
        raise BadRequestException("A proof file is required for Student On Duty requests.")
    parsed_proof = await read_on_duty_proof(raw_proof)
    created = await service.submit(parsed_data, user_id=authz.subject_id, proof=parsed_proof)
    await service.session.commit()
    return APIResponse(
        success=True,
        data=created,
        message="On Duty request submitted to your class coordinator.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.get(
    "/reasons",
    response_model=APIResponse[List[OnDutyReasonResponse]],
    status_code=status.HTTP_200_OK,
    summary="List Active On Duty Purposes for Student",
)
async def list_student_on_duty_reasons(
    request: Request,
    authz: AuthorizationContext = Depends(require_permission("student:od:request")),
    service: OnDutyReasonService = Depends(get_on_duty_reason_service),
) -> APIResponse[List[OnDutyReasonResponse]]:
    items = await service.list_for_student(authz.subject_id)
    return APIResponse(
        success=True,
        data=items,
        message=f"Retrieved {len(items)} active On Duty purposes.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.get(
    "/mine",
    response_model=APIResponse[List[StudentOnDutyRequestResponse]],
    status_code=status.HTTP_200_OK,
    summary="List My Student On Duty Requests",
)
async def list_my_student_on_duty_requests(
    request: Request,
    authz: AuthorizationContext = Depends(require_permission("student:od:read")),
    service: StudentOnDutyService = Depends(get_student_on_duty_service),
) -> APIResponse[List[StudentOnDutyRequestResponse]]:
    items = await service.list_mine(user_id=authz.subject_id)
    return APIResponse(
        success=True,
        data=items,
        message=f"Retrieved {len(items)} On Duty requests.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.get(
    "/{request_id}/proof",
    status_code=status.HTTP_200_OK,
    summary="Download On Duty Proof",
)
async def download_student_on_duty_proof(
    request_id: uuid.UUID,
    authz: AuthorizationContext = Depends(require_permission("student:od:read")),
    service: StudentOnDutyService = Depends(get_student_on_duty_service),
) -> Response:
    proof = await service.get_proof(
        request_id,
        user_id=authz.subject_id,
        scope_filter=authz.scope_filter,
    )
    await service.session.commit()
    return on_duty_proof_response(proof)


@router.get(
    "/review",
    response_model=APIResponse[List[StudentOnDutyRequestResponse]],
    status_code=status.HTTP_200_OK,
    summary="List Student On Duty Requests Awaiting Review",
)
async def list_student_on_duty_review_queue(
    request: Request,
    authz: AuthorizationContext = Depends(require_permission("student:od:read")),
    service: StudentOnDutyService = Depends(get_student_on_duty_service),
) -> APIResponse[List[StudentOnDutyRequestResponse]]:
    items = await service.list_for_review(
        user_id=authz.subject_id,
        scope_filter=authz.scope_filter,
    )
    return APIResponse(
        success=True,
        data=items,
        message=f"Retrieved {len(items)} On Duty requests awaiting your review.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.post(
    "/{request_id}/decision",
    response_model=APIResponse[StudentOnDutyRequestResponse],
    status_code=status.HTTP_200_OK,
    summary="Review Student On Duty Request",
)
async def decide_student_on_duty_request(
    request_id: uuid.UUID,
    data: StudentOnDutyDecision,
    request: Request,
    authz: AuthorizationContext = Depends(require_permission("student:od:decide")),
    service: StudentOnDutyService = Depends(get_student_on_duty_service),
) -> APIResponse[StudentOnDutyRequestResponse]:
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
        message="On Duty request decision recorded.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@coordinator_router.get(
    "",
    response_model=APIResponse[ClassCoordinatorDirectoryResponse],
    status_code=status.HTTP_200_OK,
    summary="List Class Sections and Eligible Coordinators",
)
async def list_class_coordinator_directory(
    request: Request,
    authz: AuthorizationContext = Depends(require_permission("academic:coordinator:manage")),
    service: StudentOnDutyService = Depends(get_student_on_duty_service),
) -> APIResponse[ClassCoordinatorDirectoryResponse]:
    directory = await service.get_coordinator_directory(scope_filter=authz.scope_filter)
    return APIResponse(
        success=True,
        data=directory,
        message=f"Retrieved {len(directory.sections)} class sections.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@coordinator_router.get(
    "/mine/students",
    response_model=APIResponse[ClassCoordinatorRosterResponse],
    status_code=status.HTTP_200_OK,
    summary="List Students in My Assigned Class",
)
async def list_my_class_students(
    request: Request,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    authz: AuthorizationContext = Depends(require_permission("student:profile:read")),
    service: StudentOnDutyService = Depends(get_student_on_duty_service),
) -> APIResponse[ClassCoordinatorRosterResponse]:
    roster = await service.get_my_class_roster(
        user_id=authz.subject_id,
        page=page,
        page_size=page_size,
    )
    await service.session.commit()
    return APIResponse(
        success=True,
        data=roster,
        message=f"Retrieved {len(roster.students)} students from your assigned class.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@coordinator_router.get(
    "/mine/students/{student_id}",
    response_model=APIResponse[StudentDetailResponse],
    status_code=status.HTTP_200_OK,
    summary="Get Student Dossier from My Assigned Class",
)
async def get_my_class_student_detail(
    student_id: uuid.UUID,
    request: Request,
    authz: AuthorizationContext = Depends(require_permission("student:profile:read")),
    service: StudentOnDutyService = Depends(get_student_on_duty_service),
) -> APIResponse[StudentDetailResponse]:
    student = await service.get_my_class_student_detail(
        student_id=student_id,
        user_id=authz.subject_id,
    )
    await service.session.commit()
    return APIResponse(
        success=True,
        data=StudentDetailResponse.model_validate(student),
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@coordinator_router.post(
    "/sections",
    response_model=APIResponse[ClassCoordinatorDirectoryResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Create Class Section",
)
async def create_class_section(
    data: ClassSectionCreate,
    request: Request,
    authz: AuthorizationContext = Depends(require_permission("academic:coordinator:manage")),
    service: StudentOnDutyService = Depends(get_student_on_duty_service),
) -> APIResponse[ClassCoordinatorDirectoryResponse]:
    directory = await service.create_class_section(
        data=data,
        actor_id=authz.subject_id,
        scope_filter=authz.scope_filter,
    )
    await service.session.commit()
    return APIResponse(
        success=True,
        data=directory,
        message="Class created successfully.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@coordinator_router.delete(
    "/sections/{section_id}",
    response_model=APIResponse[ClassCoordinatorDirectoryResponse],
    status_code=status.HTTP_200_OK,
    summary="Delete Class Section",
)
async def delete_class_section(
    section_id: uuid.UUID,
    request: Request,
    authz: AuthorizationContext = Depends(require_permission("academic:coordinator:manage")),
    service: StudentOnDutyService = Depends(get_student_on_duty_service),
) -> APIResponse[ClassCoordinatorDirectoryResponse]:
    directory = await service.deactivate_class_section(
        section_id=section_id,
        actor_id=authz.subject_id,
        scope_filter=authz.scope_filter,
    )
    await service.session.commit()
    return APIResponse(
        success=True,
        data=directory,
        message="Class deleted. Historical records were retained.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@coordinator_router.patch(
    "/sections/{section_id}",
    response_model=APIResponse[ClassCoordinatorDirectoryResponse],
    status_code=status.HTTP_200_OK,
    summary="Edit Class Section",
)
async def update_class_section(
    section_id: uuid.UUID,
    data: ClassSectionUpdate,
    request: Request,
    authz: AuthorizationContext = Depends(require_permission("academic:coordinator:manage")),
    service: StudentOnDutyService = Depends(get_student_on_duty_service),
) -> APIResponse[ClassCoordinatorDirectoryResponse]:
    directory = await service.update_class_section(
        section_id=section_id,
        data=data,
        actor_id=authz.subject_id,
        scope_filter=authz.scope_filter,
    )
    await service.session.commit()
    return APIResponse(
        success=True,
        data=directory,
        message="Class updated successfully.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@coordinator_router.post(
    "/batches/{batch_id}/promote",
    response_model=APIResponse[ClassCoordinatorDirectoryResponse],
    status_code=status.HTTP_200_OK,
    summary="Promote Batch to Next Semester",
)
async def promote_batch_semester(
    batch_id: uuid.UUID,
    request: Request,
    authz: AuthorizationContext = Depends(require_permission("academic:coordinator:manage")),
    service: StudentOnDutyService = Depends(get_student_on_duty_service),
) -> APIResponse[ClassCoordinatorDirectoryResponse]:
    directory = await service.promote_batch_semester(
        batch_id=batch_id,
        actor_id=authz.subject_id,
        scope_filter=authz.scope_filter,
    )
    await service.session.commit()
    return APIResponse(
        success=True,
        data=directory,
        message="Batch advanced by one semester.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@coordinator_router.put(
    "/{section_id}",
    response_model=APIResponse[ClassCoordinatorDirectoryResponse],
    status_code=status.HTTP_200_OK,
    summary="Assign Class Coordinator",
)
async def assign_class_coordinator(
    section_id: uuid.UUID,
    data: ClassCoordinatorAssignmentInput,
    request: Request,
    authz: AuthorizationContext = Depends(require_permission("academic:coordinator:manage")),
    service: StudentOnDutyService = Depends(get_student_on_duty_service),
) -> APIResponse[ClassCoordinatorDirectoryResponse]:
    directory = await service.assign_class_coordinator(
        section_id=section_id,
        staff_id=data.staff_id,
        actor_id=authz.subject_id,
        scope_filter=authz.scope_filter,
    )
    await service.session.commit()
    return APIResponse(
        success=True,
        data=directory,
        message="Class coordinator assignment saved.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@reason_admin_router.get(
    "",
    response_model=APIResponse[OnDutyReasonAdminDirectoryResponse],
    status_code=status.HTTP_200_OK,
    summary="List Dean's School On Duty Purposes",
)
async def list_dean_on_duty_reasons(
    request: Request,
    authz: AuthorizationContext = Depends(require_permission("academic:od-reason:manage")),
    service: OnDutyReasonService = Depends(get_on_duty_reason_service),
) -> APIResponse[OnDutyReasonAdminDirectoryResponse]:
    directory = await service.list_for_dean(
        actor_id=authz.subject_id,
        scope_filter=authz.scope_filter,
    )
    return APIResponse(
        success=True,
        data=directory,
        message="Retrieved On Duty purposes for your school.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@reason_admin_router.post(
    "",
    response_model=APIResponse[OnDutyReasonAdminDirectoryResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Add School On Duty Purpose",
)
async def create_dean_on_duty_reason(
    data: OnDutyReasonCreate,
    request: Request,
    authz: AuthorizationContext = Depends(require_permission("academic:od-reason:manage")),
    service: OnDutyReasonService = Depends(get_on_duty_reason_service),
) -> APIResponse[OnDutyReasonAdminDirectoryResponse]:
    directory = await service.create_for_dean(
        data,
        actor_id=authz.subject_id,
        scope_filter=authz.scope_filter,
    )
    await service.session.commit()
    return APIResponse(
        success=True,
        data=directory,
        message="On Duty purpose added.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@reason_admin_router.delete(
    "/{reason_id}",
    response_model=APIResponse[OnDutyReasonAdminDirectoryResponse],
    status_code=status.HTTP_200_OK,
    summary="Deactivate School On Duty Purpose",
)
async def deactivate_dean_on_duty_reason(
    reason_id: uuid.UUID,
    request: Request,
    authz: AuthorizationContext = Depends(require_permission("academic:od-reason:manage")),
    service: OnDutyReasonService = Depends(get_on_duty_reason_service),
) -> APIResponse[OnDutyReasonAdminDirectoryResponse]:
    directory = await service.deactivate_for_dean(
        reason_id,
        actor_id=authz.subject_id,
        scope_filter=authz.scope_filter,
    )
    await service.session.commit()
    return APIResponse(
        success=True,
        data=directory,
        message="On Duty purpose deactivated.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )
