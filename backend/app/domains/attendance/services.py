import uuid
from datetime import datetime, timezone
from typing import List, Optional
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictException, NotFoundException
from app.domains.academics.models import CourseOffering
from app.domains.attendance.models import AttendanceRecord, AttendanceSession, BiometricPunchLog
from app.domains.attendance.repositories import AttendanceRepository
from app.domains.attendance.schemas import (
    AttendanceBatchMarkRequest,
    AttendanceSessionCreate,
    AttendanceSessionResponse,
    BiometricPunchLogResponse,
    BiometricSyncBatchRequest,
    BiometricSyncSummaryResponse,
    StudentAttendanceSummaryResponse,
)
from app.domains.staff.models import Staff
from app.domains.students.models import Student
from app.platform.audit.schemas import AuditLogCreate
from app.platform.audit.services import AuditService
from app.platform.notifications.schemas import NotificationDispatchRequest
from app.platform.notifications.services import NotificationService


class AttendanceService:
    """
    Course attendance register supporting faculty batch marking, HOD verification/locking,
    75% eligibility calculation, and automated low-attendance alerts.
    """

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = AttendanceRepository(session)
        self.audit = AuditService(session)
        self.notifications = NotificationService(session)

    async def create_session(
        self, data: AttendanceSessionCreate, *, actor_id: uuid.UUID
    ) -> AttendanceSessionResponse:
        offering = (
            await self.session.execute(
                select(CourseOffering).where(CourseOffering.id == data.course_offering_id)
            )
        ).scalars().first()
        if not offering:
            raise NotFoundException(f"Course offering '{data.course_offering_id}' not found")

        att_session = AttendanceSession(
            course_offering_id=offering.id,
            department_id=offering.department_id,
            conducted_by_id=actor_id,
            session_date=data.session_date,
            topic=data.topic,
            status="OPEN",
        )
        self.session.add(att_session)
        await self.session.flush()

        reloaded = await self.repo.get_session_by_id(att_session.id)
        return AttendanceSessionResponse.model_validate(reloaded)

    async def mark_attendance(
        self,
        session_id: uuid.UUID,
        data: AttendanceBatchMarkRequest,
        *,
        actor_id: uuid.UUID,
    ) -> AttendanceSessionResponse:
        att_session = await self.repo.get_session_by_id(session_id)
        if not att_session:
            raise NotFoundException(f"Attendance session '{session_id}' not found")
        if att_session.status in ("VERIFIED", "LOCKED"):
            raise ConflictException(f"Cannot modify attendance in '{att_session.status}' status")

        existing_map = {r.student_id: r for r in att_session.records}
        for item in data.records:
            if item.student_id in existing_map:
                rec = existing_map[item.student_id]
                rec.status = item.status
                rec.remarks = item.remarks
            else:
                self.session.add(
                    AttendanceRecord(
                        session_id=att_session.id,
                        student_id=item.student_id,
                        status=item.status,
                        remarks=item.remarks,
                    )
                )

        att_session.status = "SUBMITTED"
        await self.session.flush()

        # Check attendance compliance for marked students and alert if below 75%
        for item in data.records:
            summary = await self.get_student_summary(
                item.student_id, course_offering_id=att_session.course_offering_id
            )
            if not summary.is_eligible_75:
                student = (
                    await self.session.execute(select(Student).where(Student.id == item.student_id))
                ).scalars().first()
                if student and student.user_id:
                    await self.notifications.dispatch_notification(
                        NotificationDispatchRequest(
                            recipient_id=student.user_id,
                            channel="IN_APP",
                            category="ACADEMIC",
                            title="Attendance Shortage Alert (<75%)",
                            message=f"Your attendance is currently {summary.attendance_percentage:.1f}% ({summary.attended_sessions}/{summary.total_sessions} sessions).",
                            entity_type="ATTENDANCE_SESSION",
                            entity_id=att_session.id,
                            idempotency_key=f"att_shortage:{att_session.id}:{student.id}",
                        )
                    )

        await self.audit.record(
            AuditLogCreate(
                module="attendance",
                action="ATTENDANCE_MARKED",
                entity_type="ATTENDANCE_SESSION",
                entity_id=att_session.id,
                actor_id=actor_id,
                org_unit_id=att_session.department_id,
                summary=f"Marked {len(data.records)} student records for session {att_session.session_date}",
            )
        )
        reloaded = await self.repo.get_session_by_id(att_session.id)
        return AttendanceSessionResponse.model_validate(reloaded)

    async def verify_session(
        self, session_id: uuid.UUID, *, actor_id: uuid.UUID
    ) -> AttendanceSessionResponse:
        att_session = await self.repo.get_session_by_id(session_id)
        if not att_session:
            raise NotFoundException(f"Attendance session '{session_id}' not found")
        if att_session.status == "VERIFIED":
            raise ConflictException("Attendance session is already VERIFIED")

        att_session.status = "VERIFIED"
        att_session.verified_by_id = actor_id
        att_session.verified_at = datetime.now(timezone.utc)
        await self.session.flush()

        await self.audit.record(
            AuditLogCreate(
                module="attendance",
                action="ATTENDANCE_VERIFIED",
                entity_type="ATTENDANCE_SESSION",
                entity_id=att_session.id,
                actor_id=actor_id,
                org_unit_id=att_session.department_id,
                summary=f"Verified attendance session {att_session.id}",
            )
        )
        reloaded = await self.repo.get_session_by_id(att_session.id)
        return AttendanceSessionResponse.model_validate(reloaded)

    async def list_offering_sessions(self, offering_id: uuid.UUID) -> List[AttendanceSessionResponse]:
        sessions = await self.repo.list_sessions_for_offering(offering_id)
        return [AttendanceSessionResponse.model_validate(s) for s in sessions]

    async def get_student_summary(
        self,
        student_id: uuid.UUID,
        *,
        course_offering_id: Optional[uuid.UUID] = None,
    ) -> StudentAttendanceSummaryResponse:
        records = await self.repo.list_student_records(student_id, course_offering_id=course_offering_id)
        total = len(records)
        attended = sum(1 for r in records if r.status in ("PRESENT", "LATE", "EXCUSED"))
        pct = round((attended / total) * 100.0, 2) if total > 0 else 100.0
        return StudentAttendanceSummaryResponse(
            student_id=student_id,
            course_offering_id=course_offering_id,
            total_sessions=total,
            attended_sessions=attended,
            attendance_percentage=pct,
            is_eligible_75=(pct >= 75.0),
        )

    async def sync_biometric_punches(
        self, data: BiometricSyncBatchRequest, *, actor_id: uuid.UUID
    ) -> BiometricSyncSummaryResponse:
        ingested = 0
        duplicates = 0
        matched = 0
        unmatched = 0

        for punch in data.punches:
            existing = (
                await self.session.execute(
                    select(BiometricPunchLog).where(BiometricPunchLog.idempotency_key == punch.idempotency_key)
                )
            ).scalars().first()
            if existing:
                duplicates += 1
                continue

            staff = (
                await self.session.execute(
                    select(Staff).where(Staff.biometric_id == punch.biometric_identifier)
                )
            ).scalars().first()
            student = None
            if not staff:
                student = (
                    await self.session.execute(
                        select(Student).where(Student.admission_number == punch.biometric_identifier)
                    )
                ).scalars().first()

            matched_user_id = staff.user_id if staff else (student.user_id if student else None)
            sync_status = "MATCHED" if (staff or student) else "UNMATCHED"
            if sync_status == "MATCHED":
                matched += 1
            else:
                unmatched += 1

            log = BiometricPunchLog(
                device_code=punch.device_code,
                biometric_identifier=punch.biometric_identifier,
                punch_type=punch.punch_type,
                punched_at=punch.punched_at,
                matched_user_id=matched_user_id,
                matched_staff_id=staff.id if staff else None,
                matched_student_id=student.id if student else None,
                sync_status=sync_status,
                idempotency_key=punch.idempotency_key,
            )
            self.session.add(log)
            ingested += 1

        await self.session.flush()
        await self.audit.record(
            AuditLogCreate(
                module="attendance",
                action="BIOMETRIC_SYNC_PROCESSED",
                entity_type="BIOMETRIC_BATCH",
                actor_id=actor_id,
                summary=f"Synced {ingested} biometric punches ({matched} matched, {unmatched} unmatched, {duplicates} skipped)",
            )
        )
        return BiometricSyncSummaryResponse(
            total_received=len(data.punches),
            ingested_count=ingested,
            duplicates_skipped=duplicates,
            matched_count=matched,
            unmatched_count=unmatched,
        )

    async def list_biometric_logs(self, limit: int = 100) -> List[BiometricPunchLogResponse]:
        rows = (
            await self.session.execute(
                select(BiometricPunchLog).order_by(BiometricPunchLog.punched_at.desc()).limit(limit)
            )
        ).scalars().all()
        return [BiometricPunchLogResponse.model_validate(r) for r in rows]
