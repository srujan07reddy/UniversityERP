import uuid
from typing import List, Optional
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.domains.examinations.models import ExamMark, ExamRegistration, ExamSchedule


class ExaminationsRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_schedule_by_id(self, schedule_id: uuid.UUID) -> Optional[ExamSchedule]:
        stmt = (
            select(ExamSchedule)
            .options(selectinload(ExamSchedule.registrations))
            .where(ExamSchedule.id == schedule_id)
            .execution_options(populate_existing=True)
        )
        return (await self.session.execute(stmt)).scalars().first()

    async def get_schedule_by_code(self, code: str) -> Optional[ExamSchedule]:
        stmt = select(ExamSchedule).where(ExamSchedule.exam_code == code)
        return (await self.session.execute(stmt)).scalars().first()

    async def list_schedules(
        self,
        *,
        semester_id: Optional[uuid.UUID] = None,
        department_id: Optional[uuid.UUID] = None,
        stmt_modifier=None,
    ) -> List[ExamSchedule]:
        stmt = select(ExamSchedule)
        if semester_id:
            stmt = stmt.where(ExamSchedule.semester_id == semester_id)
        if department_id:
            stmt = stmt.where(ExamSchedule.department_id == department_id)
        if stmt_modifier is not None:
            stmt = stmt_modifier(stmt)
        stmt = stmt.order_by(ExamSchedule.exam_date.asc(), ExamSchedule.start_time.asc())
        return list((await self.session.execute(stmt)).scalars().all())

    async def get_registration_by_id(self, reg_id: uuid.UUID) -> Optional[ExamRegistration]:
        stmt = (
            select(ExamRegistration)
            .options(selectinload(ExamRegistration.mark))
            .where(ExamRegistration.id == reg_id)
            .execution_options(populate_existing=True)
        )
        return (await self.session.execute(stmt)).scalars().first()

    async def get_registration(
        self, schedule_id: uuid.UUID, student_id: uuid.UUID
    ) -> Optional[ExamRegistration]:
        stmt = select(ExamRegistration).where(
            ExamRegistration.exam_schedule_id == schedule_id,
            ExamRegistration.student_id == student_id,
        )
        return (await self.session.execute(stmt)).scalars().first()

    async def get_mark_by_id(self, mark_id: uuid.UUID) -> Optional[ExamMark]:
        stmt = select(ExamMark).where(ExamMark.id == mark_id)
        return (await self.session.execute(stmt)).scalars().first()

    async def list_marks_for_schedule(self, schedule_id: uuid.UUID) -> List[ExamMark]:
        stmt = select(ExamMark).where(ExamMark.exam_schedule_id == schedule_id)
        return list((await self.session.execute(stmt)).scalars().all())

    async def list_student_marks(self, student_id: uuid.UUID, *, published_only: bool = True) -> List[ExamMark]:
        stmt = select(ExamMark).where(ExamMark.student_id == student_id)
        if published_only:
            stmt = stmt.where(ExamMark.status == "PUBLISHED")
        return list((await self.session.execute(stmt)).scalars().all())
