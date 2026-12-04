import uuid
from typing import List, Optional
from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundException
from app.core.logging import get_correlation_id
from app.database.dependencies import get_db
from app.domains.attendance.schemas import (
    AttendanceBatchMarkRequest,
    AttendanceSessionCreate,
    AttendanceSessionResponse,
    BiometricPunchLogResponse,
    BiometricSyncBatchRequest,
    BiometricSyncSummaryResponse,
    StudentAttendanceSummaryResponse,
)
from app.domains.attendance.services import AttendanceService
from app.domains.students.models import Student
from app.platform.access_control.enforcement import AuthorizationContext, require_permission
from app.platform.identity.dependencies import get_current_user
from app.platform.identity.models import User
from app.schemas.response import APIResponse

router = APIRouter(prefix="/attendance", tags=["Attendance & Compliance"])


def get_attendance_service(session: AsyncSession = Depends(get_db)) -> AttendanceService:
    return AttendanceService(session)


@router.post(
    "/sessions",
    response_model=APIResponse[AttendanceSessionResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Create Class Attendance Session",
)
async def create_attendance_session(
    data: AttendanceSessionCreate,
    request: Request,
    authz: AuthorizationContext = Depends(require_permission("academic:attendance:mark")),
    service: AttendanceService = Depends(get_attendance_service),
) -> APIResponse[AttendanceSessionResponse]:
    created = await service.create_session(data, actor_id=authz.subject_id)
    await service.session.commit()
    return APIResponse(
        success=True,
        data=created,
        message="Attendance session created.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.post(
    "/sessions/{session_id}/mark",
    response_model=APIResponse[AttendanceSessionResponse],
    status_code=status.HTTP_200_OK,
    summary="Batch Mark Student Attendance",
)
async def mark_session_attendance(
    session_id: uuid.UUID,
    data: AttendanceBatchMarkRequest,
    request: Request,
    authz: AuthorizationContext = Depends(require_permission("academic:attendance:mark")),
    service: AttendanceService = Depends(get_attendance_service),
) -> APIResponse[AttendanceSessionResponse]:
    updated = await service.mark_attendance(session_id, data, actor_id=authz.subject_id)
    await service.session.commit()
    return APIResponse(
        success=True,
        data=updated,
        message="Attendance recorded and compliance evaluated.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.post(
    "/sessions/{session_id}/verify",
    response_model=APIResponse[AttendanceSessionResponse],
    status_code=status.HTTP_200_OK,
    summary="Verify & Lock Attendance Session",
)
async def verify_attendance_session(
    session_id: uuid.UUID,
    request: Request,
    authz: AuthorizationContext = Depends(require_permission("academic:attendance:verify")),
    service: AttendanceService = Depends(get_attendance_service),
) -> APIResponse[AttendanceSessionResponse]:
    verified = await service.verify_session(session_id, actor_id=authz.subject_id)
    await service.session.commit()
    return APIResponse(
        success=True,
        data=verified,
        message="Attendance session verified and locked.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.get(
    "/offerings/{offering_id}/sessions",
    response_model=APIResponse[List[AttendanceSessionResponse]],
    status_code=status.HTTP_200_OK,
    summary="List Offering Attendance Sessions",
)
async def list_offering_sessions(
    offering_id: uuid.UUID,
    request: Request,
    _authz: AuthorizationContext = Depends(require_permission("academic:attendance:read")),
    service: AttendanceService = Depends(get_attendance_service),
) -> APIResponse[List[AttendanceSessionResponse]]:
    sessions = await service.list_offering_sessions(offering_id)
    return APIResponse(
        success=True,
        data=sessions,
        message=f"Retrieved {len(sessions)} attendance sessions.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.get(
    "/students/{student_id}/summary",
    response_model=APIResponse[StudentAttendanceSummaryResponse],
    status_code=status.HTTP_200_OK,
    summary="Get Student Attendance Summary",
)
async def get_student_attendance_summary(
    student_id: uuid.UUID,
    request: Request,
    course_offering_id: Optional[uuid.UUID] = Query(None),
    _authz: AuthorizationContext = Depends(require_permission("academic:attendance:read")),
    service: AttendanceService = Depends(get_attendance_service),
) -> APIResponse[StudentAttendanceSummaryResponse]:
    summary = await service.get_student_summary(student_id, course_offering_id=course_offering_id)
    return APIResponse(
        success=True,
        data=summary,
        message="Student attendance compliance summary retrieved.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.get(
    "/me/summary",
    response_model=APIResponse[StudentAttendanceSummaryResponse],
    status_code=status.HTTP_200_OK,
    summary="Get Current Student's Attendance Summary",
)
async def get_my_attendance_summary(
    request: Request,
    course_offering_id: Optional[uuid.UUID] = Query(None),
    current_user: User = Depends(get_current_user),
    service: AttendanceService = Depends(get_attendance_service),
) -> APIResponse[StudentAttendanceSummaryResponse]:
    student = (
        await service.session.execute(select(Student).where(Student.user_id == current_user.id))
    ).scalars().first()
    if not student:
        raise NotFoundException("No linked student profile found for current user.")
    summary = await service.get_student_summary(student.id, course_offering_id=course_offering_id)
    return APIResponse(
        success=True,
        data=summary,
        message="Personal attendance summary retrieved.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.post(
    "/biometric-sync",
    response_model=APIResponse[BiometricSyncSummaryResponse],
    status_code=status.HTTP_200_OK,
    summary="Ingest Hardware Biometric Attendance Punches",
)
async def sync_biometric_attendance(
    data: BiometricSyncBatchRequest,
    request: Request,
    authz: AuthorizationContext = Depends(require_permission("attendance:biometric:sync")),
    service: AttendanceService = Depends(get_attendance_service),
) -> APIResponse[BiometricSyncSummaryResponse]:
    res = await service.sync_biometric_punches(data, actor_id=authz.subject_id)
    await service.session.commit()
    return APIResponse(
        success=True,
        data=res,
        message=f"Processed {res.ingested_count} biometric punches.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.get(
    "/biometric-logs",
    response_model=APIResponse[List[BiometricPunchLogResponse]],
    status_code=status.HTTP_200_OK,
    summary="List Recent Biometric Device Logs",
)
async def list_biometric_logs(
    request: Request,
    limit: int = Query(100, ge=1, le=500),
    _authz: AuthorizationContext = Depends(require_permission("academic:attendance:read")),
    service: AttendanceService = Depends(get_attendance_service),
) -> APIResponse[List[BiometricPunchLogResponse]]:
    items = await service.list_biometric_logs(limit=limit)
    return APIResponse(
        success=True,
        data=items,
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )
