import uuid
from datetime import datetime, time
from typing import List, Optional
from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Time, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import AuditBaseModel


class CourseOffering(AuditBaseModel):
    """
    Concrete semester offering of an institutional Course taught by assigned faculty
    within a Department and optional classroom Section.
    """
    __tablename__ = "course_offerings"
    __table_args__ = (
        UniqueConstraint("offering_code", name="uq_course_offerings_code"),
        Index("ix_course_offerings_dept_sem", "department_id", "semester_id"),
    )

    offering_code: Mapped[str] = mapped_column(String(80), unique=True, index=True, nullable=False)
    academic_year_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("academic_years.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    semester_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("semesters.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    course_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("courses.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    department_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizational_units.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    section_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("sections.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    faculty_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("staff.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    max_capacity: Mapped[int] = mapped_column(Integer, default=60, nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="ACTIVE", nullable=False, index=True)
    # ACTIVE | CLOSED | ARCHIVED

    enrollments: Mapped[List["CourseEnrollment"]] = relationship(
        back_populates="offering",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    timetable_slots: Mapped[List["TimetableSlot"]] = relationship(
        back_populates="offering",
        cascade="all, delete-orphan",
        lazy="selectin",
    )


class CourseEnrollment(AuditBaseModel):
    """
    Student registration in a semester CourseOffering.
    """
    __tablename__ = "course_enrollments"
    __table_args__ = (
        UniqueConstraint("student_id", "course_offering_id", name="uq_student_course_offering"),
    )

    student_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("students.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    course_offering_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("course_offerings.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    enrollment_status: Mapped[str] = mapped_column(String(30), default="ENROLLED", nullable=False, index=True)
    # ENROLLED | DROPPED | COMPLETED
    credits: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    enrolled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    offering: Mapped["CourseOffering"] = relationship(back_populates="enrollments")


class TimetableSlot(AuditBaseModel):
    """
    Scheduled weekly teaching slot for a CourseOffering with room and conflict checking.
    """
    __tablename__ = "timetable_slots"
    __table_args__ = (
        Index("ix_timetable_day_room", "day_of_week", "room_code"),
    )

    course_offering_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("course_offerings.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    day_of_week: Mapped[str] = mapped_column(String(12), nullable=False, index=True)
    # MON | TUE | WED | THU | FRI | SAT | SUN
    start_time: Mapped[time] = mapped_column(Time, nullable=False)
    end_time: Mapped[time] = mapped_column(Time, nullable=False)
    room_code: Mapped[str] = mapped_column(String(60), nullable=False)
    slot_type: Mapped[str] = mapped_column(String(20), default="LECTURE", nullable=False)
    # LECTURE | LAB | TUTORIAL

    offering: Mapped["CourseOffering"] = relationship(back_populates="timetable_slots")
