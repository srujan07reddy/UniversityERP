import uuid
from datetime import datetime, timezone
from typing import List, Optional
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AuthorizationException, ConflictException, NotFoundException
from app.domains.academics.models import CourseEnrollment, CourseOffering, TimetableSlot
from app.domains.academics.repositories import AcademicsRepository
from app.domains.academics.schemas import (
    CourseEnrollmentCreate,
    CourseEnrollmentResponse,
    CourseOfferingCreate,
    CourseOfferingResponse,
    TimetableSlotCreate,
    TimetableSlotResponse,
    TimetableSlotUpdate,
)
from app.domains.students.models import Student
from app.platform.access_control.scope_filter import ScopeQueryFilter
from app.platform.audit.schemas import AuditLogCreate
from app.platform.audit.services import AuditService
from app.platform.organization.models import Course


class AcademicsService:
    """
    Domain service managing course offerings, student enrollments, and conflict-checked timetables.
    """

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = AcademicsRepository(session)
        self.audit = AuditService(session)

    async def create_offering(
        self, data: CourseOfferingCreate, *, actor_id: uuid.UUID
    ) -> CourseOfferingResponse:
        if await self.repo.get_offering_by_code(data.offering_code):
            raise ConflictException(f"Course offering '{data.offering_code}' already exists")

        course = (await self.session.execute(select(Course).where(Course.id == data.course_id))).scalars().first()
        if not course:
            raise NotFoundException(f"Course '{data.course_id}' not found")

        offering = CourseOffering(
            offering_code=data.offering_code,
            academic_year_id=data.academic_year_id,
            semester_id=data.semester_id,
            course_id=data.course_id,
            department_id=data.department_id,
            section_id=data.section_id,
            faculty_id=data.faculty_id,
            max_capacity=data.max_capacity,
            status="ACTIVE",
        )
        self.session.add(offering)
        await self.session.flush()

        await self.audit.record(
            AuditLogCreate(
                module="academics",
                action="OFFERING_CREATED",
                entity_type="COURSE_OFFERING",
                entity_id=offering.id,
                actor_id=actor_id,
                org_unit_id=offering.department_id,
                summary=f"Created course offering {offering.offering_code}",
            )
        )
        reloaded = await self.repo.get_offering_by_id(offering.id)
        return CourseOfferingResponse.model_validate(reloaded)

    async def list_offerings(
        self,
        *,
        department_id: Optional[uuid.UUID] = None,
        semester_id: Optional[uuid.UUID] = None,
        scope_filter: Optional[ScopeQueryFilter] = None,
        skip: int = 0,
        limit: int = 100,
    ) -> List[CourseOfferingResponse]:
        def _apply_scope(stmt):
            if scope_filter is None:
                return stmt
            return scope_filter.apply_to_select(stmt, org_unit_column=CourseOffering.department_id)

        rows = await self.repo.list_offerings(
            department_id=department_id,
            semester_id=semester_id,
            skip=skip,
            limit=limit,
            stmt_modifier=_apply_scope,
        )
        return [CourseOfferingResponse.model_validate(r) for r in rows]

    async def enroll_student(
        self, data: CourseEnrollmentCreate, *, actor_id: uuid.UUID
    ) -> CourseEnrollmentResponse:
        offering = await self.repo.get_offering_by_id(data.course_offering_id)
        if not offering:
            raise NotFoundException(f"Course offering '{data.course_offering_id}' not found")
        if offering.status != "ACTIVE":
            raise ConflictException(f"Cannot enroll in offering with status '{offering.status}'")

        student = (await self.session.execute(select(Student).where(Student.id == data.student_id))).scalars().first()
        if not student:
            raise NotFoundException(f"Student '{data.student_id}' not found")

        if await self.repo.get_enrollment(data.student_id, data.course_offering_id):
            raise ConflictException("Student is already enrolled in this course offering")

        active_count = sum(1 for e in offering.enrollments if e.enrollment_status == "ENROLLED")
        if active_count >= offering.max_capacity:
            raise ConflictException("Course offering has reached maximum enrollment capacity")

        course = (await self.session.execute(select(Course).where(Course.id == offering.course_id))).scalars().first()
        credits = course.credits if course else 3

        enrollment = CourseEnrollment(
            student_id=data.student_id,
            course_offering_id=data.course_offering_id,
            enrollment_status="ENROLLED",
            credits=credits,
            enrolled_at=datetime.now(timezone.utc),
        )
        self.session.add(enrollment)
        await self.session.flush()

        await self.audit.record(
            AuditLogCreate(
                module="academics",
                action="STUDENT_ENROLLED",
                entity_type="COURSE_ENROLLMENT",
                entity_id=enrollment.id,
                actor_id=actor_id,
                org_unit_id=offering.department_id,
                summary=f"Enrolled student {student.admission_number} in {offering.offering_code}",
            )
        )
        await self.session.refresh(enrollment)
        return CourseEnrollmentResponse.model_validate(enrollment)

    async def list_my_enrollments(self, user_id: uuid.UUID) -> List[CourseEnrollmentResponse]:
        student = (await self.session.execute(select(Student).where(Student.user_id == user_id))).scalars().first()
        if not student:
            return []
        rows = await self.repo.list_student_enrollments(student.id)
        return [CourseEnrollmentResponse.model_validate(r) for r in rows]

    async def add_timetable_slot(
        self,
        data: TimetableSlotCreate,
        *,
        actor_id: uuid.UUID,
        scope_filter: Optional[ScopeQueryFilter] = None,
    ) -> TimetableSlotResponse:
        offering = await self.repo.get_offering_by_id(data.course_offering_id)
        if not offering:
            raise NotFoundException(f"Course offering '{data.course_offering_id}' not found")
        self._assert_timetable_scope(offering, scope_filter)
        await self._validate_timetable_conflicts(data, offering)

        new_slot = TimetableSlot(
            course_offering_id=data.course_offering_id,
            day_of_week=data.day_of_week,
            start_time=data.start_time,
            end_time=data.end_time,
            room_code=data.room_code,
            slot_type=data.slot_type,
        )
        self.session.add(new_slot)
        await self.session.flush()
        await self.session.refresh(new_slot)
        await self.audit.record(
            AuditLogCreate(
                module="academics",
                action="TIMETABLE_SLOT_CREATED",
                entity_type="TIMETABLE_SLOT",
                entity_id=new_slot.id,
                actor_id=actor_id,
                org_unit_id=offering.department_id,
                summary=f"Created timetable slot for {offering.offering_code} on {data.day_of_week}",
            )
        )
        return TimetableSlotResponse.model_validate(new_slot)

    def _assert_timetable_scope(
        self,
        offering: CourseOffering,
        scope_filter: Optional[ScopeQueryFilter],
    ) -> None:
        if (
            scope_filter is not None
            and not scope_filter.is_unrestricted
            and offering.department_id not in scope_filter.allowed_unit_ids
        ):
            raise AuthorizationException("You cannot manage timetable slots outside your authorized school scope.")

    async def _validate_timetable_conflicts(
        self,
        data: TimetableSlotCreate | TimetableSlotUpdate,
        offering: CourseOffering,
        *,
        exclude_slot_id: Optional[uuid.UUID] = None,
    ) -> None:
        existing_slots = await self.repo.list_slots_for_day(
            semester_id=offering.semester_id,
            day_of_week=data.day_of_week,
        )
        for slot in existing_slots:
            if slot.id == exclude_slot_id:
                continue
            overlaps = data.start_time < slot.end_time and data.end_time > slot.start_time
            if not overlaps:
                continue
            if slot.room_code.upper() == data.room_code.upper():
                raise ConflictException(
                    f"Room conflict: {data.room_code} is already booked on {data.day_of_week} ({slot.start_time}-{slot.end_time})"
                )
            if offering.faculty_id and slot.offering and slot.offering.faculty_id == offering.faculty_id:
                raise ConflictException(
                    f"Faculty timetable conflict on {data.day_of_week} ({slot.start_time}-{slot.end_time})"
                )
            if offering.section_id and slot.offering and slot.offering.section_id == offering.section_id:
                raise ConflictException(
                    f"Section timetable conflict on {data.day_of_week} ({slot.start_time}-{slot.end_time})"
                )

    async def update_timetable_slot(
        self,
        slot_id: uuid.UUID,
        data: TimetableSlotUpdate,
        *,
        actor_id: uuid.UUID,
        scope_filter: Optional[ScopeQueryFilter] = None,
    ) -> TimetableSlotResponse:
        slot = await self.repo.get_timetable_slot_by_id(slot_id)
        if not slot:
            raise NotFoundException(f"Timetable slot '{slot_id}' not found")
        if not slot.offering:
            raise NotFoundException(f"Course offering for timetable slot '{slot_id}' not found")
        self._assert_timetable_scope(slot.offering, scope_filter)
        offering = await self.repo.get_offering_by_id(data.course_offering_id)
        if not offering:
            raise NotFoundException(f"Course offering '{data.course_offering_id}' not found")
        self._assert_timetable_scope(offering, scope_filter)
        await self._validate_timetable_conflicts(data, offering, exclude_slot_id=slot.id)

        slot.course_offering_id = data.course_offering_id
        slot.day_of_week = data.day_of_week
        slot.start_time = data.start_time
        slot.end_time = data.end_time
        slot.room_code = data.room_code
        slot.slot_type = data.slot_type
        await self.session.flush()
        await self.session.refresh(slot)
        await self.audit.record(
            AuditLogCreate(
                module="academics",
                action="TIMETABLE_SLOT_UPDATED",
                entity_type="TIMETABLE_SLOT",
                entity_id=slot.id,
                actor_id=actor_id,
                org_unit_id=offering.department_id,
                summary=f"Updated timetable slot for {offering.offering_code} on {data.day_of_week}",
            )
        )
        return TimetableSlotResponse.model_validate(slot)

    async def delete_timetable_slot(
        self,
        slot_id: uuid.UUID,
        *,
        actor_id: uuid.UUID,
        scope_filter: Optional[ScopeQueryFilter] = None,
    ) -> TimetableSlotResponse:
        slot = await self.repo.get_timetable_slot_by_id(slot_id)
        if not slot:
            raise NotFoundException(f"Timetable slot '{slot_id}' not found")
        offering = slot.offering
        if not offering:
            raise NotFoundException(f"Course offering for timetable slot '{slot_id}' not found")
        self._assert_timetable_scope(offering, scope_filter)
        response = TimetableSlotResponse.model_validate(slot)
        await self.audit.record(
            AuditLogCreate(
                module="academics",
                action="TIMETABLE_SLOT_DELETED",
                entity_type="TIMETABLE_SLOT",
                entity_id=slot.id,
                actor_id=actor_id,
                org_unit_id=offering.department_id,
                summary=f"Deleted timetable slot for {offering.offering_code} on {slot.day_of_week}",
            )
        )
        await self.session.delete(slot)
        await self.session.flush()
        return response

    async def list_timetable_slots(
        self,
        *,
        course_offering_id: Optional[uuid.UUID] = None,
        semester_id: Optional[uuid.UUID] = None,
        scope_filter: Optional[ScopeQueryFilter] = None,
    ) -> List[TimetableSlotResponse]:
        def _apply_scope(stmt):
            if scope_filter is None:
                return stmt
            return scope_filter.apply_to_select(stmt, org_unit_column=CourseOffering.department_id)

        slots = await self.repo.list_timetable_slots(
            course_offering_id=course_offering_id,
            semester_id=semester_id,
            stmt_modifier=_apply_scope,
        )
        return [TimetableSlotResponse.model_validate(s) for s in slots]
