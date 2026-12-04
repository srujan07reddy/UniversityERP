import uuid
from datetime import date
from typing import Optional
from sqlalchemy import Date, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import AuditBaseModel


class MentorAssignment(AuditBaseModel):
    """
    General academic faculty-student mentorship assignment (non-clinical).
    """
    __tablename__ = "mentor_assignments"
    __table_args__ = (
        UniqueConstraint("mentor_staff_id", "student_id", "academic_year_id", name="uq_mentor_student_ay"),
    )

    mentor_staff_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("staff.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    student_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("students.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    academic_year_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("academic_years.id", ondelete="RESTRICT"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(30), default="ACTIVE", nullable=False)


class MentorshipSession(AuditBaseModel):
    """
    Academic advisory check-in log (strictly isolated from clinical counselling notes).
    """
    __tablename__ = "mentorship_sessions"

    assignment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("mentor_assignments.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    meeting_date: Mapped[date] = mapped_column(Date, nullable=False)
    topic: Mapped[str] = mapped_column(String(180), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    action_items: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
