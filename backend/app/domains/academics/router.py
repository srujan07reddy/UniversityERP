import uuid
from typing import List, Optional
from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_correlation_id
from app.database.dependencies import get_db
from app.domains.academics.schemas import (
    CourseEnrollmentCreate,
    CourseEnrollmentResponse,
    CourseOfferingCreate,
    CourseOfferingResponse,
    TimetableSlotCreate,
    TimetableSlotResponse,
    TimetableSlotUpdate,
)
from app.domains.academics.services import AcademicsService
from app.platform.access_control.enforcement import AuthorizationContext, require_permission
from app.platform.identity.dependencies import get_current_user
from app.platform.identity.models import User
from app.schemas.response import APIResponse

router = APIRouter(prefix="/academics", tags=["Academics & Timetable"])


def get_academics_service(session: AsyncSession = Depends(get_db)) -> AcademicsService:
    return AcademicsService(session)


@router.post(
    "/offerings",
    response_model=APIResponse[CourseOfferingResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Create Course Offering",
)
async def create_course_offering(
    data: CourseOfferingCreate,
    request: Request,
    authz: AuthorizationContext = Depends(require_permission("academic:course:manage")),
    service: AcademicsService = Depends(get_academics_service),
) -> APIResponse[CourseOfferingResponse]:
    created = await service.create_offering(data, actor_id=authz.subject_id)
    await service.session.commit()
    return APIResponse(
        success=True,
        data=created,
        message=f"Course offering '{created.offering_code}' created.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.get(
    "/offerings",
    response_model=APIResponse[List[CourseOfferingResponse]],
    status_code=status.HTTP_200_OK,
    summary="List Course Offerings (Scoped)",
)
async def list_course_offerings(
    request: Request,
    department_id: Optional[uuid.UUID] = Query(None),
    semester_id: Optional[uuid.UUID] = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    authz: AuthorizationContext = Depends(require_permission("academic:course:read")),
    service: AcademicsService = Depends(get_academics_service),
) -> APIResponse[List[CourseOfferingResponse]]:
    items = await service.list_offerings(
        department_id=department_id,
        semester_id=semester_id,
        scope_filter=authz.scope_filter,
        skip=skip,
        limit=limit,
    )
    return APIResponse(
        success=True,
        data=items,
        message=f"Retrieved {len(items)} course offerings.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.post(
    "/enrollments",
    response_model=APIResponse[CourseEnrollmentResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Enroll Student in Course Offering",
)
async def enroll_student_in_course(
    data: CourseEnrollmentCreate,
    request: Request,
    authz: AuthorizationContext = Depends(require_permission("academic:course:manage")),
    service: AcademicsService = Depends(get_academics_service),
) -> APIResponse[CourseEnrollmentResponse]:
    enrolled = await service.enroll_student(data, actor_id=authz.subject_id)
    await service.session.commit()
    return APIResponse(
        success=True,
        data=enrolled,
        message="Student enrolled successfully.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.get(
    "/enrollments/my",
    response_model=APIResponse[List[CourseEnrollmentResponse]],
    status_code=status.HTTP_200_OK,
    summary="Get Current Student's Enrollments",
)
async def list_my_enrollments(
    request: Request,
    current_user: User = Depends(get_current_user),
    service: AcademicsService = Depends(get_academics_service),
) -> APIResponse[List[CourseEnrollmentResponse]]:
    items = await service.list_my_enrollments(current_user.id)
    return APIResponse(
        success=True,
        data=items,
        message=f"Retrieved {len(items)} enrollments.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.post(
    "/timetable-slots",
    response_model=APIResponse[TimetableSlotResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Add Conflict-Checked Timetable Slot",
)
async def add_timetable_slot(
    data: TimetableSlotCreate,
    request: Request,
    authz: AuthorizationContext = Depends(require_permission("academic:timetable:manage")),
    service: AcademicsService = Depends(get_academics_service),
) -> APIResponse[TimetableSlotResponse]:
    slot = await service.add_timetable_slot(
        data,
        actor_id=authz.subject_id,
        scope_filter=authz.scope_filter,
    )
    await service.session.commit()
    return APIResponse(
        success=True,
        data=slot,
        message="Timetable slot scheduled cleanly.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.put(
    "/timetable-slots/{slot_id}",
    response_model=APIResponse[TimetableSlotResponse],
    status_code=status.HTTP_200_OK,
    summary="Update Conflict-Checked Timetable Slot",
)
async def update_timetable_slot(
    slot_id: uuid.UUID,
    data: TimetableSlotUpdate,
    request: Request,
    authz: AuthorizationContext = Depends(require_permission("academic:timetable:manage")),
    service: AcademicsService = Depends(get_academics_service),
) -> APIResponse[TimetableSlotResponse]:
    slot = await service.update_timetable_slot(
        slot_id,
        data,
        actor_id=authz.subject_id,
        scope_filter=authz.scope_filter,
    )
    await service.session.commit()
    return APIResponse(
        success=True,
        data=slot,
        message="Timetable slot updated successfully.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.delete(
    "/timetable-slots/{slot_id}",
    response_model=APIResponse[TimetableSlotResponse],
    status_code=status.HTTP_200_OK,
    summary="Delete Timetable Slot",
)
async def delete_timetable_slot(
    slot_id: uuid.UUID,
    request: Request,
    authz: AuthorizationContext = Depends(require_permission("academic:timetable:manage")),
    service: AcademicsService = Depends(get_academics_service),
) -> APIResponse[TimetableSlotResponse]:
    slot = await service.delete_timetable_slot(
        slot_id,
        actor_id=authz.subject_id,
        scope_filter=authz.scope_filter,
    )
    await service.session.commit()
    return APIResponse(
        success=True,
        data=slot,
        message="Timetable slot deleted successfully.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.get(
    "/timetable-slots",
    response_model=APIResponse[List[TimetableSlotResponse]],
    status_code=status.HTTP_200_OK,
    summary="List Timetable Slots",
)
async def list_timetable_slots(
    request: Request,
    course_offering_id: Optional[uuid.UUID] = Query(None),
    semester_id: Optional[uuid.UUID] = Query(None),
    authz: AuthorizationContext = Depends(require_permission("academic:timetable:read")),
    service: AcademicsService = Depends(get_academics_service),
) -> APIResponse[List[TimetableSlotResponse]]:
    slots = await service.list_timetable_slots(
        course_offering_id=course_offering_id,
        semester_id=semester_id,
        scope_filter=authz.scope_filter,
    )
    return APIResponse(
        success=True,
        data=slots,
        message=f"Retrieved {len(slots)} timetable slots.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )
