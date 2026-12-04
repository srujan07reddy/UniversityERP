import uuid
from datetime import date
from typing import Optional
from sqlalchemy import Date, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import AuditBaseModel


class HostelBlock(AuditBaseModel):
    __tablename__ = "hostel_blocks"
    __table_args__ = (UniqueConstraint("block_code", name="uq_hostel_blocks_code"),)

    block_code: Mapped[str] = mapped_column(String(40), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    gender_policy: Mapped[str] = mapped_column(String(20), nullable=False)  # MALE | FEMALE | CO_ED
    warden_staff_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("staff.id", ondelete="SET NULL"), nullable=True
    )


class HostelRoom(AuditBaseModel):
    __tablename__ = "hostel_rooms"
    __table_args__ = (UniqueConstraint("block_id", "room_number", name="uq_hostel_block_room"),)

    block_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hostel_blocks.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    room_number: Mapped[str] = mapped_column(String(30), nullable=False)
    capacity: Mapped[int] = mapped_column(Integer, default=2, nullable=False)
    occupied_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="AVAILABLE", nullable=False)


class HostelAllocation(AuditBaseModel):
    __tablename__ = "hostel_allocations"

    room_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hostel_rooms.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    student_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("students.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    allocated_from: Mapped[date] = mapped_column(Date, nullable=False)
    vacated_on: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="ACTIVE", nullable=False, index=True)
    # ACTIVE | VACATED
