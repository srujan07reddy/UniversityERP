import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Optional
from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Numeric, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import AuditBaseModel


class ResearchProject(AuditBaseModel):
    __tablename__ = "research_projects"
    __table_args__ = (UniqueConstraint("project_code", name="uq_research_projects_code"),)

    project_code: Mapped[str] = mapped_column(String(80), unique=True, index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    department_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizational_units.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    pi_staff_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("staff.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    funding_agency: Mapped[str] = mapped_column(String(150), nullable=False)
    sanctioned_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="PROPOSED", nullable=False, index=True)
    # PROPOSED | ACTIVE | COMPLETED


class ResearchPublication(AuditBaseModel):
    __tablename__ = "research_publications"

    project_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("research_projects.id", ondelete="SET NULL"), nullable=True, index=True
    )
    department_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizational_units.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    author_staff_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("staff.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    journal_name: Mapped[str] = mapped_column(String(200), nullable=False)
    doi: Mapped[Optional[str]] = mapped_column(String(120), unique=True, nullable=True)
    published_year: Mapped[int] = mapped_column(nullable=False)
    indexing: Mapped[str] = mapped_column(String(50), default="SCOPUS", nullable=False)
    iqac_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class IQACQualityRecord(AuditBaseModel):
    """
    IQAC accreditation evidence item (NAAC/NBA criteria C1..C7) with independent verification.
    """
    __tablename__ = "iqac_quality_records"
    __table_args__ = (UniqueConstraint("record_code", name="uq_iqac_quality_records_code"),)

    record_code: Mapped[str] = mapped_column(String(80), unique=True, index=True, nullable=False)
    criterion_code: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    department_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizational_units.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    academic_year_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("academic_years.id", ondelete="RESTRICT"), nullable=False
    )
    score_value: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False)
    evidence_summary: Mapped[str] = mapped_column(Text, nullable=False)
    submitted_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    verified_by_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=True
    )
    verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="SUBMITTED", nullable=False, index=True)
