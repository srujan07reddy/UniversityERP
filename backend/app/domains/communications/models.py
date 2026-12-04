import uuid
from datetime import datetime
from typing import Any, Dict, Optional
from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import AuditBaseModel


class CommunicationCampaign(AuditBaseModel):
    """
    Targeted multi-channel institutional announcement/broadcast campaign (Phase 9).
    """
    __tablename__ = "communication_campaigns"
    __table_args__ = (
        UniqueConstraint("campaign_code", name="uq_communication_campaigns_code"),
        UniqueConstraint("idempotency_key", name="uq_communication_campaigns_idem"),
    )

    campaign_code: Mapped[str] = mapped_column(String(80), unique=True, index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    channel: Mapped[str] = mapped_column(String(20), default="IN_APP", nullable=False)
    # IN_APP | EMAIL | PUSH | SMS
    target_audience: Mapped[str] = mapped_column(String(30), default="ALL", nullable=False)
    # ALL | STUDENTS | FACULTY | STAFF | DEPARTMENT
    target_unit_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizational_units.id", ondelete="RESTRICT"), nullable=True
    )
    message_body: Mapped[str] = mapped_column(Text, nullable=False)
    is_sensitive: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="DRAFT", nullable=False, index=True)
    # DRAFT | DISPATCHED
    dispatched_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    dispatched_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    idempotency_key: Mapped[Optional[str]] = mapped_column(String(150), unique=True, nullable=True)


class ScheduledReport(AuditBaseModel):
    """
    Configurable recurring institutional intelligence & compliance report definition.
    """
    __tablename__ = "scheduled_reports"
    __table_args__ = (UniqueConstraint("report_code", name="uq_scheduled_reports_code"),)

    report_code: Mapped[str] = mapped_column(String(80), unique=True, index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    report_type: Mapped[str] = mapped_column(String(40), nullable=False)
    # EXECUTIVE_KPI | ATTENDANCE_COMPLIANCE | FINANCE_COLLECTION | PLACEMENT_METRICS
    cron_expression: Mapped[str] = mapped_column(String(60), default="0 7 * * *", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    last_run_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class ReportSnapshot(AuditBaseModel):
    """
    Point-in-time materialized KPI snapshot produced by ScheduledReport execution.
    """
    __tablename__ = "report_snapshots"

    report_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("scheduled_reports.id", ondelete="CASCADE"), nullable=False, index=True
    )
    report_type: Mapped[str] = mapped_column(String(40), nullable=False)
    generated_by_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    metrics_json: Mapped[Dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
