import uuid
from datetime import date, datetime
from typing import List, Optional
from sqlalchemy import Date, DateTime, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import AuditBaseModel


class AttendanceSession(AuditBaseModel):
    """
    A concrete instructional meeting for a CourseOffering where student attendance is recorded.
    """
    __tablename__ = "attendance_sessions"
    __table_args__ = (
        Index("ix_att_session_offering_date", "course_offering_id", "session_date"),
    )

    course_offering_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("course_offerings.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    department_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizational_units.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    conducted_by_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    session_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    topic: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="OPEN", nullable=False, index=True)
    # OPEN | SUBMITTED | VERIFIED | LOCKED
    verified_by_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
    )
    verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    records: Mapped[List["AttendanceRecord"]] = relationship(
        back_populates="session",
        cascade="all, delete-orphan",
        lazy="selectin",
    )


class AttendanceRecord(AuditBaseModel):
    """
    Individual student attendance mark for a specific AttendanceSession.
    """
    __tablename__ = "attendance_records"
    __table_args__ = (
        UniqueConstraint("session_id", "student_id", name="uq_attendance_session_student"),
    )

    session_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("attendance_sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    student_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("students.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    # PRESENT | ABSENT | LATE | EXCUSED
    remarks: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    session: Mapped["AttendanceSession"] = relationship(back_populates="records")


class BiometricPunchLog(AuditBaseModel):
    """
    Idempotent hardware biometric terminal punch ingestion ledger (Phase 9).
    Correlates Staff.biometric_id or Student.admission_number cleanly without duplicating records.
    """
    __tablename__ = "biometric_punch_logs"
    __table_args__ = (
        UniqueConstraint("idempotency_key", name="uq_biometric_punch_idem"),
        Index("ix_biometric_device_time", "device_code", "punched_at"),
    )

    device_code: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    biometric_identifier: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    punch_type: Mapped[str] = mapped_column(String(10), default="IN", nullable=False)  # IN | OUT
    punched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    matched_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    matched_staff_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("staff.id", ondelete="SET NULL"), nullable=True
    )
    matched_student_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("students.id", ondelete="SET NULL"), nullable=True
    )
    sync_status: Mapped[str] = mapped_column(String(20), default="UNMATCHED", nullable=False, index=True)
    # MATCHED | UNMATCHED
    idempotency_key: Mapped[str] = mapped_column(String(150), unique=True, nullable=False)
