import uuid
from typing import List, Optional
from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundException
from app.core.logging import get_correlation_id
from app.database.dependencies import get_db
from app.domains.examinations.schemas import (
    ExamMarkEnterRequest,
    ExamMarkResponse,
    ExamRegistrationCreate,
    ExamRegistrationResponse,
    ExamScheduleCreate,
    ExamScheduleResponse,
)
from app.domains.examinations.services import ExaminationsService
from app.domains.students.models import Student
from app.platform.access_control.enforcement import AuthorizationContext, require_permission
from app.platform.identity.dependencies import get_current_user
from app.platform.identity.models import User
from app.schemas.response import APIResponse

router = APIRouter(prefix="/examinations", tags=["Examinations & Grading"])


def get_exam_service(session: AsyncSession = Depends(get_db)) -> ExaminationsService:
    return ExaminationsService(session)


@router.post(
    "/schedules",
    response_model=APIResponse[ExamScheduleResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Create Examination Schedule",
)
async def create_exam_schedule(
    data: ExamScheduleCreate,
    request: Request,
    authz: AuthorizationContext = Depends(require_permission("exam:schedule:manage")),
    service: ExaminationsService = Depends(get_exam_service),
) -> APIResponse[ExamScheduleResponse]:
    created = await service.create_schedule(data, actor_id=authz.subject_id)
    await service.session.commit()
    return APIResponse(
        success=True,
        data=created,
        message=f"Exam schedule '{created.exam_code}' created.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.get(
    "/schedules",
    response_model=APIResponse[List[ExamScheduleResponse]],
    status_code=status.HTTP_200_OK,
    summary="List Examination Schedules",
)
async def list_exam_schedules(
    request: Request,
    semester_id: Optional[uuid.UUID] = Query(None),
    department_id: Optional[uuid.UUID] = Query(None),
    authz: AuthorizationContext = Depends(require_permission("exam:schedule:read")),
    service: ExaminationsService = Depends(get_exam_service),
) -> APIResponse[List[ExamScheduleResponse]]:
    items = await service.list_schedules(
        semester_id=semester_id, department_id=department_id, scope_filter=authz.scope_filter
    )
    return APIResponse(
        success=True,
        data=items,
        message=f"Retrieved {len(items)} exam schedules.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.post(
    "/schedules/{schedule_id}/register",
    response_model=APIResponse[ExamRegistrationResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Register Eligible Student & Issue Hall Ticket",
)
async def register_student_for_exam(
    schedule_id: uuid.UUID,
    data: ExamRegistrationCreate,
    request: Request,
    authz: AuthorizationContext = Depends(require_permission("exam:schedule:manage")),
    service: ExaminationsService = Depends(get_exam_service),
) -> APIResponse[ExamRegistrationResponse]:
    reg = await service.register_student(schedule_id, data, actor_id=authz.subject_id)
    await service.session.commit()
    return APIResponse(
        success=True,
        data=reg,
        message=f"Issued hall ticket {reg.hall_ticket_number}.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.post(
    "/marks/enter",
    response_model=APIResponse[ExamMarkResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Enter Student Examination Marks (Faculty Maker)",
)
async def enter_exam_marks(
    data: ExamMarkEnterRequest,
    request: Request,
    authz: AuthorizationContext = Depends(require_permission("exam:marks:enter")),
    service: ExaminationsService = Depends(get_exam_service),
) -> APIResponse[ExamMarkResponse]:
    mark = await service.enter_marks(data, actor_id=authz.subject_id)
    await service.session.commit()
    return APIResponse(
        success=True,
        data=mark,
        message="Exam marks entered cleanly.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.post(
    "/marks/{mark_id}/verify",
    response_model=APIResponse[ExamMarkResponse],
    status_code=status.HTTP_200_OK,
    summary="Verify Examination Marks (SoD Checker)",
)
async def verify_exam_marks(
    mark_id: uuid.UUID,
    request: Request,
    authz: AuthorizationContext = Depends(require_permission("exam:marks:verify")),
    service: ExaminationsService = Depends(get_exam_service),
) -> APIResponse[ExamMarkResponse]:
    verified = await service.verify_mark(mark_id, actor_id=authz.subject_id)
    await service.session.commit()
    return APIResponse(
        success=True,
        data=verified,
        message="Exam mark verified.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.post(
    "/schedules/{schedule_id}/publish",
    response_model=APIResponse[ExamScheduleResponse],
    status_code=status.HTTP_200_OK,
    summary="Publish Verified Results (COE Authority)",
)
async def publish_exam_results(
    schedule_id: uuid.UUID,
    request: Request,
    authz: AuthorizationContext = Depends(require_permission("exam:results:publish")),
    service: ExaminationsService = Depends(get_exam_service),
) -> APIResponse[ExamScheduleResponse]:
    published = await service.publish_schedule_results(schedule_id, actor_id=authz.subject_id)
    await service.session.commit()
    return APIResponse(
        success=True,
        data=published,
        message="Verified results published and student notifications dispatched.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.get(
    "/students/{student_id}/results",
    response_model=APIResponse[List[ExamMarkResponse]],
    status_code=status.HTTP_200_OK,
    summary="Get Student Published Results",
)
async def get_student_results(
    student_id: uuid.UUID,
    request: Request,
    _authz: AuthorizationContext = Depends(require_permission("exam:schedule:read")),
    service: ExaminationsService = Depends(get_exam_service),
) -> APIResponse[List[ExamMarkResponse]]:
    items = await service.list_student_results(student_id, published_only=True)
    return APIResponse(
        success=True,
        data=items,
        message=f"Retrieved {len(items)} published exam results.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.get(
    "/me/results",
    response_model=APIResponse[List[ExamMarkResponse]],
    status_code=status.HTTP_200_OK,
    summary="Get Current Student's Published Results",
)
async def get_my_exam_results(
    request: Request,
    current_user: User = Depends(get_current_user),
    service: ExaminationsService = Depends(get_exam_service),
) -> APIResponse[List[ExamMarkResponse]]:
    student = (
        await service.session.execute(select(Student).where(Student.user_id == current_user.id))
    ).scalars().first()
    if not student:
        raise NotFoundException("No linked student profile found for current user.")
    items = await service.list_student_results(student.id, published_only=True)
    return APIResponse(
        success=True,
        data=items,
        message=f"Retrieved {len(items)} personal exam results.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )
