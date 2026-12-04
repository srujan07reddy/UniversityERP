import uuid
from datetime import date, datetime, time
from typing import List, Optional
from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Index, Integer, Numeric, String, Time, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import AuditBaseModel


class ExamSchedule(AuditBaseModel):
    """
    Scheduled university examination event managed by COE and scoped academic units.
    """
    __tablename__ = "exam_schedules"
    __table_args__ = (
        UniqueConstraint("exam_code", name="uq_exam_schedules_code"),
        Index("ix_exam_schedules_sem_date", "semester_id", "exam_date"),
    )

    exam_code: Mapped[str] = mapped_column(String(80), unique=True, index=True, nullable=False)
    semester_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("semesters.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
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
    exam_type: Mapped[str] = mapped_column(String(30), default="END_SEMESTER", nullable=False)
    # INTERNAL | END_SEMESTER | PRACTICAL | ARREAR
    exam_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    start_time: Mapped[time] = mapped_column(Time, nullable=False)
    end_time: Mapped[time] = mapped_column(Time, nullable=False)
    hall_code: Mapped[str] = mapped_column(String(60), nullable=False)
    max_marks: Mapped[int] = mapped_column(Integer, default=100, nullable=False)
    passing_marks: Mapped[int] = mapped_column(Integer, default=40, nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="SCHEDULED", nullable=False, index=True)
    # SCHEDULED | COMPLETED | RESULTS_PUBLISHED

    registrations: Mapped[List["ExamRegistration"]] = relationship(
        back_populates="schedule",
        cascade="all, delete-orphan",
        lazy="selectin",
    )


class ExamRegistration(AuditBaseModel):
    """
    Student eligibility verification and hall-ticket registration for an ExamSchedule.
    """
    __tablename__ = "exam_registrations"
    __table_args__ = (
        UniqueConstraint("exam_schedule_id", "student_id", name="uq_exam_reg_schedule_student"),
        UniqueConstraint("hall_ticket_number", name="uq_exam_reg_hall_ticket"),
    )

    exam_schedule_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("exam_schedules.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    student_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("students.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    hall_ticket_number: Mapped[str] = mapped_column(String(60), unique=True, nullable=False, index=True)
    attendance_eligible: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    fee_cleared: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    registration_status: Mapped[str] = mapped_column(String(30), default="REGISTERED", nullable=False, index=True)
    # REGISTERED | BARRED | COMPLETED

    schedule: Mapped["ExamSchedule"] = relationship(back_populates="registrations")
    mark: Mapped[Optional["ExamMark"]] = relationship(back_populates="registration", uselist=False, lazy="selectin")


class ExamMark(AuditBaseModel):
    """
    Student evaluation mark enforcing Maker-Checker-Publisher Separation of Duties.
    """
    __tablename__ = "exam_marks"
    __table_args__ = (
        UniqueConstraint("registration_id", name="uq_exam_marks_registration"),
    )

    registration_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("exam_registrations.id", ondelete="RESTRICT"),
        unique=True,
        nullable=False,
    )
    exam_schedule_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("exam_schedules.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    student_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("students.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    marks_obtained: Mapped[float] = mapped_column(Numeric(6, 2), nullable=False)
    is_absent: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    grade_letter: Mapped[Optional[str]] = mapped_column(String(5), nullable=True)
    grade_points: Mapped[Optional[float]] = mapped_column(Numeric(4, 2), nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="ENTERED", nullable=False, index=True)
    # ENTERED | VERIFIED | PUBLISHED

    entered_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    verified_by_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=True
    )
    verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    published_by_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=True
    )
    published_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    registration: Mapped["ExamRegistration"] = relationship(back_populates="mark")
