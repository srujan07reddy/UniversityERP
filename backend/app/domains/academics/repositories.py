import uuid
from typing import List, Optional
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.domains.academics.models import CourseEnrollment, CourseOffering, TimetableSlot


class AcademicsRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_offering_by_id(self, offering_id: uuid.UUID) -> Optional[CourseOffering]:
        stmt = (
            select(CourseOffering)
            .options(
                selectinload(CourseOffering.enrollments),
                selectinload(CourseOffering.timetable_slots),
            )
            .where(CourseOffering.id == offering_id)
            .execution_options(populate_existing=True)
        )
        return (await self.session.execute(stmt)).scalars().first()

    async def get_offering_by_code(self, code: str) -> Optional[CourseOffering]:
        stmt = select(CourseOffering).where(CourseOffering.offering_code == code)
        return (await self.session.execute(stmt)).scalars().first()

    async def list_offerings(
        self,
        *,
        department_id: Optional[uuid.UUID] = None,
        semester_id: Optional[uuid.UUID] = None,
        skip: int = 0,
        limit: int = 100,
        stmt_modifier=None,
    ) -> List[CourseOffering]:
        stmt = select(CourseOffering).options(selectinload(CourseOffering.timetable_slots))
        if department_id:
            stmt = stmt.where(CourseOffering.department_id == department_id)
        if semester_id:
            stmt = stmt.where(CourseOffering.semester_id == semester_id)
        if stmt_modifier is not None:
            stmt = stmt_modifier(stmt)
        stmt = stmt.order_by(CourseOffering.offering_code.asc()).offset(skip).limit(limit)
        return list((await self.session.execute(stmt)).scalars().all())

    async def get_enrollment(
        self, student_id: uuid.UUID, offering_id: uuid.UUID
    ) -> Optional[CourseEnrollment]:
        stmt = select(CourseEnrollment).where(
            CourseEnrollment.student_id == student_id,
            CourseEnrollment.course_offering_id == offering_id,
        )
        return (await self.session.execute(stmt)).scalars().first()

    async def list_student_enrollments(self, student_id: uuid.UUID) -> List[CourseEnrollment]:
        stmt = (
            select(CourseEnrollment)
            .where(CourseEnrollment.student_id == student_id)
            .order_by(CourseEnrollment.enrolled_at.desc())
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def list_slots_for_day(
        self, *, semester_id: uuid.UUID, day_of_week: str
    ) -> List[TimetableSlot]:
        stmt = (
            select(TimetableSlot)
            .join(CourseOffering, TimetableSlot.course_offering_id == CourseOffering.id)
            .options(selectinload(TimetableSlot.offering))
            .where(
                CourseOffering.semester_id == semester_id,
                TimetableSlot.day_of_week == day_of_week,
            )
            .order_by(TimetableSlot.start_time.asc())
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def get_timetable_slot_by_id(self, slot_id: uuid.UUID) -> Optional[TimetableSlot]:
        stmt = (
            select(TimetableSlot)
            .options(selectinload(TimetableSlot.offering))
            .where(TimetableSlot.id == slot_id)
        )
        return (await self.session.execute(stmt)).scalars().first()

    async def list_timetable_slots(
        self,
        *,
        course_offering_id: Optional[uuid.UUID] = None,
        semester_id: Optional[uuid.UUID] = None,
        stmt_modifier=None,
    ) -> List[TimetableSlot]:
        stmt = (
            select(TimetableSlot)
            .join(CourseOffering, TimetableSlot.course_offering_id == CourseOffering.id)
            .options(selectinload(TimetableSlot.offering))
        )
        if course_offering_id:
            stmt = stmt.where(TimetableSlot.course_offering_id == course_offering_id)
        if semester_id:
            stmt = stmt.where(CourseOffering.semester_id == semester_id)
        if stmt_modifier is not None:
            stmt = stmt_modifier(stmt)
        stmt = stmt.order_by(TimetableSlot.day_of_week.asc(), TimetableSlot.start_time.asc())
        return list((await self.session.execute(stmt)).scalars().all())
