import uuid
from datetime import date, datetime
from typing import Optional

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, LargeBinary, String, Text, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import AuditBaseModel
from app.domains.staff.models import Staff
from app.domains.students.on_duty_models import OnDutyReason


class StaffLeaveRequest(AuditBaseModel):
    __tablename__ = "staff_leave_requests"

    staff_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("staff.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    leave_type: Mapped[str] = mapped_column(String(30), nullable=False)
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
    requester_role: Mapped[str] = mapped_column(String(50), default="STAFF", nullable=False)
    current_approver_role: Mapped[Optional[str]] = mapped_column(String(50), nullable=True, index=True)
    decision_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    reviewed_by_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    staff: Mapped[Staff] = relationship()
    od_reason: Mapped[Optional[OnDutyReason]] = relationship(lazy="selectin")
    approvals: Mapped[list["StaffLeaveApproval"]] = relationship(
        back_populates="request",
        cascade="all, delete-orphan",
        order_by="StaffLeaveApproval.created_at.asc()",
    )


class StaffLeaveApproval(AuditBaseModel):
    __tablename__ = "staff_leave_approvals"

    request_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("staff_leave_requests.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    stage_role: Mapped[str] = mapped_column(String(50), nullable=False)
    actor_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    decision: Mapped[str] = mapped_column(String(30), nullable=False)
    decision_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    request: Mapped[StaffLeaveRequest] = relationship(back_populates="approvals")
