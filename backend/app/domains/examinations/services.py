import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import List, Optional, Tuple
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AuthorizationException, BadRequestException, ConflictException, NotFoundException
from app.domains.academics.models import CourseOffering
from app.domains.attendance.services import AttendanceService
from app.domains.examinations.models import ExamMark, ExamRegistration, ExamSchedule
from app.domains.examinations.repositories import ExaminationsRepository
from app.domains.examinations.schemas import (
    ExamMarkEnterRequest,
    ExamMarkResponse,
    ExamRegistrationCreate,
    ExamRegistrationResponse,
    ExamScheduleCreate,
    ExamScheduleResponse,
)
from app.domains.finance.models import StudentFeeInvoice
from app.domains.students.models import Student
from app.platform.access_control.scope_filter import ScopeQueryFilter
from app.platform.audit.schemas import AuditLogCreate
from app.platform.audit.services import AuditService
from app.platform.notifications.schemas import NotificationDispatchRequest
from app.platform.notifications.services import NotificationService


def _compute_grade(marks: float, max_marks: int, passing_marks: int, is_absent: bool) -> Tuple[str, float]:
    if is_absent or marks < passing_marks:
        return "F", 0.0
    pct = (marks / max_marks) * 100.0 if max_marks > 0 else 0.0
    if pct >= 90:
        return "O", 10.0
    if pct >= 80:
        return "A+", 9.0
    if pct >= 70:
        return "A", 8.0
    if pct >= 60:
        return "B+", 7.0
    if pct >= 50:
        return "B", 6.0
    return "C", 5.0


class ExaminationsService:
    """
    Examination lifecycle service enforcing eligibility validation (attendance + fees),
    hall ticket generation, Maker-Checker-Publisher SoD for grading, and result publication.
    """

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = ExaminationsRepository(session)
        self.attendance = AttendanceService(session)
        self.audit = AuditService(session)
        self.notifications = NotificationService(session)

    async def create_schedule(
        self, data: ExamScheduleCreate, *, actor_id: uuid.UUID
    ) -> ExamScheduleResponse:
        if await self.repo.get_schedule_by_code(data.exam_code):
            raise ConflictException(f"Exam schedule '{data.exam_code}' already exists")

        offering = (
            await self.session.execute(
                select(CourseOffering).where(CourseOffering.id == data.course_offering_id)
            )
        ).scalars().first()
        if not offering:
            raise NotFoundException(f"Course offering '{data.course_offering_id}' not found")

        schedule = ExamSchedule(
            exam_code=data.exam_code,
            semester_id=data.semester_id,
            course_offering_id=offering.id,
            department_id=offering.department_id,
            exam_type=data.exam_type,
            exam_date=data.exam_date,
            start_time=data.start_time,
            end_time=data.end_time,
            hall_code=data.hall_code,
            max_marks=data.max_marks,
            passing_marks=data.passing_marks,
            status="SCHEDULED",
        )
        self.session.add(schedule)
        await self.session.flush()

        await self.audit.record(
            AuditLogCreate(
                module="examinations",
                action="EXAM_SCHEDULE_CREATED",
                entity_type="EXAM_SCHEDULE",
                entity_id=schedule.id,
                actor_id=actor_id,
                org_unit_id=schedule.department_id,
                summary=f"Scheduled exam {schedule.exam_code} on {schedule.exam_date} in {schedule.hall_code}",
            )
        )
        await self.session.refresh(schedule)
        return ExamScheduleResponse.model_validate(schedule)

    async def list_schedules(
        self,
        *,
        semester_id: Optional[uuid.UUID] = None,
        department_id: Optional[uuid.UUID] = None,
        scope_filter: Optional[ScopeQueryFilter] = None,
    ) -> List[ExamScheduleResponse]:
        def _apply_scope(stmt):
            if scope_filter is None:
                return stmt
            return scope_filter.apply_to_select(stmt, org_unit_column=ExamSchedule.department_id)

        rows = await self.repo.list_schedules(
            semester_id=semester_id, department_id=department_id, stmt_modifier=_apply_scope
        )
        return [ExamScheduleResponse.model_validate(r) for r in rows]

    async def register_student(
        self,
        schedule_id: uuid.UUID,
        data: ExamRegistrationCreate,
        *,
        actor_id: uuid.UUID,
    ) -> ExamRegistrationResponse:
        schedule = await self.repo.get_schedule_by_id(schedule_id)
        if not schedule:
            raise NotFoundException(f"Exam schedule '{schedule_id}' not found")
        if await self.repo.get_registration(schedule_id, data.student_id):
            raise ConflictException("Student is already registered for this exam")

        student = (
            await self.session.execute(select(Student).where(Student.id == data.student_id))
        ).scalars().first()
        if not student:
            raise NotFoundException(f"Student '{data.student_id}' not found")

        att_summary = await self.attendance.get_student_summary(
            student.id, course_offering_id=schedule.course_offering_id
        )
        open_invoices = list(
            (
                await self.session.execute(
                    select(StudentFeeInvoice).where(
                        StudentFeeInvoice.student_id == student.id,
                        StudentFeeInvoice.balance_amount > Decimal("0.00"),
                        StudentFeeInvoice.status.in_(["ISSUED", "PARTIAL"]),
                    )
                )
            )
            .scalars()
            .all()
        )
        fee_cleared = len(open_invoices) == 0
        attendance_ok = att_summary.is_eligible_75

        if not data.bypass_eligibility_check and (not attendance_ok or not fee_cleared):
            reasons = []
            if not attendance_ok:
                reasons.append(f"attendance {att_summary.attendance_percentage:.1f}% < 75%")
            if not fee_cleared:
                reasons.append("outstanding fee balance")
            raise ConflictException(f"Exam registration blocked due to: {', '.join(reasons)}")

        ticket = f"HT-{schedule.exam_code[:10]}-{uuid.uuid4().hex[:6].upper()}"
        reg = ExamRegistration(
            exam_schedule_id=schedule.id,
            student_id=student.id,
            hall_ticket_number=ticket,
            attendance_eligible=attendance_ok,
            fee_cleared=fee_cleared,
            registration_status="REGISTERED",
        )
        self.session.add(reg)
        await self.session.flush()
        await self.session.refresh(reg)
        return ExamRegistrationResponse.model_validate(reg)

    async def enter_marks(
        self, data: ExamMarkEnterRequest, *, actor_id: uuid.UUID
    ) -> ExamMarkResponse:
        reg = await self.repo.get_registration_by_id(data.registration_id)
        if not reg:
            raise NotFoundException(f"Exam registration '{data.registration_id}' not found")
        schedule = await self.repo.get_schedule_by_id(reg.exam_schedule_id)
        if not schedule:
            raise NotFoundException("Exam schedule not found")
        if schedule.status == "RESULTS_PUBLISHED":
            raise ConflictException("Cannot enter or modify marks after results are PUBLISHED")
        if data.marks_obtained > schedule.max_marks:
            raise BadRequestException(
                f"marks_obtained ({data.marks_obtained}) cannot exceed schedule max_marks ({schedule.max_marks})"
            )

        existing = reg.mark
        if existing:
            if existing.status != "ENTERED":
                raise ConflictException(f"Cannot overwrite marks already in '{existing.status}' status")
            existing.marks_obtained = data.marks_obtained
            existing.is_absent = data.is_absent
            existing.entered_by_id = actor_id
            mark = existing
        else:
            mark = ExamMark(
                registration_id=reg.id,
                exam_schedule_id=schedule.id,
                student_id=reg.student_id,
                marks_obtained=data.marks_obtained,
                is_absent=data.is_absent,
                status="ENTERED",
                entered_by_id=actor_id,
            )
            self.session.add(mark)

        await self.session.flush()
        await self.session.refresh(mark)
        return ExamMarkResponse.model_validate(mark)

    async def verify_mark(self, mark_id: uuid.UUID, *, actor_id: uuid.UUID) -> ExamMarkResponse:
        mark = await self.repo.get_mark_by_id(mark_id)
        if not mark:
            raise NotFoundException(f"Exam mark '{mark_id}' not found")
        if mark.status != "ENTERED":
            raise ConflictException(f"Only ENTERED marks may be verified (current={mark.status})")
        if mark.entered_by_id == actor_id:
            raise AuthorizationException(
                "Maker-Checker SoD violation: faculty who entered marks cannot verify them."
            )

        mark.status = "VERIFIED"
        mark.verified_by_id = actor_id
        mark.verified_at = datetime.now(timezone.utc)
        await self.session.flush()
        await self.session.refresh(mark)
        return ExamMarkResponse.model_validate(mark)

    async def publish_schedule_results(
        self, schedule_id: uuid.UUID, *, actor_id: uuid.UUID
    ) -> ExamScheduleResponse:
        schedule = await self.repo.get_schedule_by_id(schedule_id)
        if not schedule:
            raise NotFoundException(f"Exam schedule '{schedule_id}' not found")

        marks = await self.repo.list_marks_for_schedule(schedule.id)
        if not marks:
            raise ConflictException("Cannot publish schedule with zero entered marks")
        unverified = [m for m in marks if m.status == "ENTERED"]
        if unverified:
            raise ConflictException(
                f"{len(unverified)} marks are still unverified; complete verification before COE publishing."
            )

        now = datetime.now(timezone.utc)
        for m in marks:
            grade, points = _compute_grade(float(m.marks_obtained), schedule.max_marks, schedule.passing_marks, m.is_absent)
            m.grade_letter = grade
            m.grade_points = points
            m.status = "PUBLISHED"
            m.published_by_id = actor_id
            m.published_at = now

            student = (await self.session.execute(select(Student).where(Student.id == m.student_id))).scalars().first()
            if student and student.user_id:
                await self.notifications.dispatch_notification(
                    NotificationDispatchRequest(
                        recipient_id=student.user_id,
                        channel="IN_APP",
                        category="EXAMINATION",
                        title=f"Results Published: {schedule.exam_code}",
                        message=f"Grade {grade} ({float(m.marks_obtained)}/{schedule.max_marks}) published by COE.",
                        entity_type="EXAM_SCHEDULE",
                        entity_id=schedule.id,
                        idempotency_key=f"exam_pub:{schedule.id}:{student.id}",
                    )
                )

        schedule.status = "RESULTS_PUBLISHED"
        await self.audit.record(
            AuditLogCreate(
                module="examinations",
                action="EXAM_RESULTS_PUBLISHED",
                entity_type="EXAM_SCHEDULE",
                entity_id=schedule.id,
                actor_id=actor_id,
                org_unit_id=schedule.department_id,
                severity="CRITICAL",
                summary=f"Published {len(marks)} verified marks for {schedule.exam_code}",
            )
        )
        await self.session.flush()
        reloaded = await self.repo.get_schedule_by_id(schedule.id)
        return ExamScheduleResponse.model_validate(reloaded)

    async def list_student_results(
        self, student_id: uuid.UUID, *, published_only: bool = True
    ) -> List[ExamMarkResponse]:
        marks = await self.repo.list_student_marks(student_id, published_only=published_only)
        return [ExamMarkResponse.model_validate(m) for m in marks]
