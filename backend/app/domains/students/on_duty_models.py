import uuid
from datetime import date
from typing import List, Optional

from sqlalchemy import Boolean, Date, ForeignKey, Integer, LargeBinary, String, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import AuditBaseModel
from app.domains.staff.models import Staff
from app.domains.students.models import Student
from app.platform.organization.models import Section


class OnDutyReason(AuditBaseModel):
    __tablename__ = "on_duty_reasons"
    __table_args__ = (UniqueConstraint("school_id", "label", name="uq_on_duty_reason_school_label"),)

    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizational_units.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    label: Mapped[str] = mapped_column(String(120), nullable=False)
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        server_default=text("true"),
        nullable=False,
        index=True,
    )
    created_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )


class ClassCoordinatorAssignment(AuditBaseModel):
    __tablename__ = "class_coordinator_assignments"
    __table_args__ = (
        UniqueConstraint("section_id", name="uq_class_coordinator_section"),
        UniqueConstraint("staff_id", name="uq_class_coordinator_staff"),
    )

    section_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("sections.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    staff_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("staff.id", ondelete="RESTRICT"),
        nullable=False,
    )
    assigned_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )

    section: Mapped[Section] = relationship()
    staff: Mapped[Staff] = relationship()


class StudentOnDutyRequest(AuditBaseModel):
    __tablename__ = "student_on_duty_requests"

    student_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("students.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    section_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("sections.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    department_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizational_units.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    school_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizational_units.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    start_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    end_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    od_reason_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("on_duty_reasons.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    od_reason_other: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        server_default=text("false"),
        nullable=False,
    )
    proof_file_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    proof_content_type: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    proof_size_bytes: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    proof_data: Mapped[Optional[bytes]] = mapped_column(LargeBinary, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="PENDING", nullable=False, index=True)
    current_stage: Mapped[Optional[str]] = mapped_column(
        String(50),
        default="CLASS_COORDINATOR",
        nullable=True,
        index=True,
    )

    student: Mapped[Student] = relationship()
    section: Mapped[Section] = relationship()
    od_reason: Mapped[Optional[OnDutyReason]] = relationship(lazy="selectin")
    actions: Mapped[List["StudentOnDutyAction"]] = relationship(
        back_populates="request",
        cascade="all, delete-orphan",
        order_by="StudentOnDutyAction.created_at.asc()",
    )


class StudentOnDutyAction(AuditBaseModel):
    __tablename__ = "student_on_duty_actions"

    request_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("student_on_duty_requests.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    stage: Mapped[str] = mapped_column(String(50), nullable=False)
    actor_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    decision: Mapped[str] = mapped_column(String(30), nullable=False)
    remarks: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    request: Mapped[StudentOnDutyRequest] = relationship(back_populates="actions")
