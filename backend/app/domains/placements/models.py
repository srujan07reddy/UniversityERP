import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import List, Optional
from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import AuditBaseModel


class PlacementCompany(AuditBaseModel):
    __tablename__ = "placement_companies"
    __table_args__ = (UniqueConstraint("company_code", name="uq_placement_companies_code"),)

    company_code: Mapped[str] = mapped_column(String(60), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(180), nullable=False)
    industry: Mapped[str] = mapped_column(String(100), nullable=False)
    website: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    is_verified: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class PlacementDrive(AuditBaseModel):
    __tablename__ = "placement_drives"
    __table_args__ = (UniqueConstraint("drive_code", name="uq_placement_drives_code"),)

    drive_code: Mapped[str] = mapped_column(String(80), unique=True, index=True, nullable=False)
    company_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("placement_companies.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    academic_year_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("academic_years.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    role_title: Mapped[str] = mapped_column(String(150), nullable=False)
    ctc_lpa: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False)
    min_cgpa: Mapped[Decimal] = mapped_column(Numeric(4, 2), default=Decimal("6.00"), nullable=False)
    drive_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="OPEN", nullable=False, index=True)
    # OPEN | IN_PROGRESS | CLOSED

    applications: Mapped[List["PlacementApplication"]] = relationship(
        back_populates="drive", cascade="all, delete-orphan", lazy="selectin"
    )


class PlacementApplication(AuditBaseModel):
    __tablename__ = "placement_applications"
    __table_args__ = (
        UniqueConstraint("drive_id", "student_id", name="uq_placement_drive_student"),
    )

    drive_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("placement_drives.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    student_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("students.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    cgpa_snapshot: Mapped[Decimal] = mapped_column(Numeric(4, 2), nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="APPLIED", nullable=False, index=True)
    # APPLIED | SHORTLISTED | SELECTED | REJECTED
    applied_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    drive: Mapped["PlacementDrive"] = relationship(back_populates="applications")
    offer: Mapped[Optional["PlacementOffer"]] = relationship(back_populates="application", uselist=False, lazy="selectin")


class PlacementOffer(AuditBaseModel):
    __tablename__ = "placement_offers"
    __table_args__ = (UniqueConstraint("offer_code", name="uq_placement_offers_code"),)

    offer_code: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    application_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("placement_applications.id", ondelete="RESTRICT"), unique=True, nullable=False
    )
    student_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("students.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    ctc_lpa: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="ISSUED", nullable=False, index=True)
    # ISSUED | VERIFIED | ACCEPTED | DECLINED
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    verified_by_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=True
    )

    application: Mapped["PlacementApplication"] = relationship(back_populates="offer")
