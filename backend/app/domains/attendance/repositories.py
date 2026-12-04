import uuid
from typing import List, Optional
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.domains.attendance.models import AttendanceRecord, AttendanceSession


class AttendanceRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_session_by_id(self, session_id: uuid.UUID) -> Optional[AttendanceSession]:
        stmt = (
            select(AttendanceSession)
            .options(selectinload(AttendanceSession.records))
            .where(AttendanceSession.id == session_id)
            .execution_options(populate_existing=True)
        )
        return (await self.session.execute(stmt)).scalars().first()

    async def list_sessions_for_offering(self, offering_id: uuid.UUID) -> List[AttendanceSession]:
        stmt = (
            select(AttendanceSession)
            .options(selectinload(AttendanceSession.records))
            .where(AttendanceSession.course_offering_id == offering_id)
            .order_by(AttendanceSession.session_date.desc())
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def list_student_records(
        self,
        student_id: uuid.UUID,
        *,
        course_offering_id: Optional[uuid.UUID] = None,
    ) -> List[AttendanceRecord]:
        stmt = (
            select(AttendanceRecord)
            .join(AttendanceSession, AttendanceRecord.session_id == AttendanceSession.id)
            .where(AttendanceRecord.student_id == student_id)
        )
        if course_offering_id:
            stmt = stmt.where(AttendanceSession.course_offering_id == course_offering_id)
        return list((await self.session.execute(stmt)).scalars().all())
