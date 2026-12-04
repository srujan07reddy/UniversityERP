import uuid
from datetime import datetime
from typing import Optional
from sqlalchemy import DateTime, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import AuditBaseModel


class CounsellingCase(AuditBaseModel):
    """
    Strictly isolated confidential student psychological counselling case.
    Zero hierarchical inheritance: inaccessible to Deans, HODs, or technical admins.
    """
    __tablename__ = "counselling_cases"
    __table_args__ = (UniqueConstraint("case_code", name="uq_counselling_cases_code"),)

    case_code: Mapped[str] = mapped_column(String(60), unique=True, index=True, nullable=False)
    student_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("students.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    counselor_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    risk_level: Mapped[str] = mapped_column(String(20), default="MODERATE", nullable=False)
    # LOW | MODERATE | HIGH
    status: Mapped[str] = mapped_column(String(30), default="OPEN", nullable=False, index=True)
    # OPEN | FOLLOW_UP | CLOSED


class CounsellingSession(AuditBaseModel):
    """
    Confidential session clinical notes readable strictly by the assigned counselor_user_id.
    """
    __tablename__ = "counselling_sessions"

    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("counselling_cases.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    recorded_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    session_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    clinical_notes: Mapped[str] = mapped_column(Text, nullable=False)
    follow_up_plan: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
