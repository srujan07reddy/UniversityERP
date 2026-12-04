import uuid
from datetime import date
from typing import Optional
from sqlalchemy import Date, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import AuditBaseModel


class TransportRoute(AuditBaseModel):
    __tablename__ = "transport_routes"
    __table_args__ = (UniqueConstraint("route_code", name="uq_transport_routes_code"),)

    route_code: Mapped[str] = mapped_column(String(40), unique=True, index=True, nullable=False)
    route_name: Mapped[str] = mapped_column(String(150), nullable=False)
    vehicle_number: Mapped[str] = mapped_column(String(40), nullable=False)
    seat_capacity: Mapped[int] = mapped_column(Integer, default=45, nullable=False)
    occupied_seats: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class TransportPass(AuditBaseModel):
    __tablename__ = "transport_passes"
    __table_args__ = (UniqueConstraint("pass_code", name="uq_transport_passes_code"),)

    pass_code: Mapped[str] = mapped_column(String(60), unique=True, nullable=False)
    route_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("transport_routes.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    student_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("students.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    boarding_stop: Mapped[str] = mapped_column(String(120), nullable=False)
    valid_until: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="ACTIVE", nullable=False)
