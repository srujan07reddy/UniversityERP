"""create_phase9_intelligence_and_biometric

Revision ID: a7b8c9d0e1f2
Revises: f6a7b8c9d0e1
Create Date: 2026-12-04 04:00:00.000000+00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "a7b8c9d0e1f2"
down_revision: Union[str, Sequence[str], None] = "f6a7b8c9d0e1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema for Phase 9: Biometric Attendance Sync, Broadcast Campaigns, and Scheduled Reports."""
    op.create_table(
        "biometric_punch_logs",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("device_code", sa.String(length=60), nullable=False),
        sa.Column("biometric_identifier", sa.String(length=80), nullable=False),
        sa.Column("punch_type", sa.String(length=10), nullable=False),
        sa.Column("punched_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("matched_user_id", sa.UUID(), nullable=True),
        sa.Column("matched_staff_id", sa.UUID(), nullable=True),
        sa.Column("matched_student_id", sa.UUID(), nullable=True),
        sa.Column("sync_status", sa.String(length=20), nullable=False),
        sa.Column("idempotency_key", sa.String(length=150), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["matched_staff_id"], ["staff.id"], name=op.f("fk_biometric_punch_logs_matched_staff_id_staff"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["matched_student_id"], ["students.id"], name=op.f("fk_biometric_punch_logs_matched_student_id_students"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["matched_user_id"], ["users.id"], name=op.f("fk_biometric_punch_logs_matched_user_id_users"), ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_biometric_punch_logs")),
        sa.UniqueConstraint("idempotency_key", name="uq_biometric_punch_idem"),
    )
    op.create_index(op.f("ix_biometric_punch_logs_id"), "biometric_punch_logs", ["id"], unique=False)
    op.create_index(op.f("ix_biometric_punch_logs_device_code"), "biometric_punch_logs", ["device_code"], unique=False)
    op.create_index("ix_biometric_device_time", "biometric_punch_logs", ["device_code", "punched_at"], unique=False)

    op.create_table(
        "communication_campaigns",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("campaign_code", sa.String(length=80), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("channel", sa.String(length=20), nullable=False),
        sa.Column("target_audience", sa.String(length=30), nullable=False),
        sa.Column("target_unit_id", sa.UUID(), nullable=True),
        sa.Column("message_body", sa.Text(), nullable=False),
        sa.Column("is_sensitive", sa.Boolean(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("dispatched_count", sa.Integer(), nullable=False),
        sa.Column("dispatched_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by_id", sa.UUID(), nullable=False),
        sa.Column("idempotency_key", sa.String(length=150), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], name=op.f("fk_communication_campaigns_created_by_id_users"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["target_unit_id"], ["organizational_units.id"], name=op.f("fk_communication_campaigns_target_unit_id_organizational_units"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_communication_campaigns")),
        sa.UniqueConstraint("campaign_code", name="uq_communication_campaigns_code"),
        sa.UniqueConstraint("idempotency_key", name="uq_communication_campaigns_idem"),
    )
    op.create_index(op.f("ix_communication_campaigns_id"), "communication_campaigns", ["id"], unique=False)
    op.create_index(op.f("ix_communication_campaigns_campaign_code"), "communication_campaigns", ["campaign_code"], unique=True)

    op.create_table(
        "scheduled_reports",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("report_code", sa.String(length=80), nullable=False),
        sa.Column("title", sa.String(length=180), nullable=False),
        sa.Column("report_type", sa.String(length=40), nullable=False),
        sa.Column("cron_expression", sa.String(length=60), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("last_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_scheduled_reports")),
        sa.UniqueConstraint("report_code", name="uq_scheduled_reports_code"),
    )
    op.create_index(op.f("ix_scheduled_reports_id"), "scheduled_reports", ["id"], unique=False)
    op.create_index(op.f("ix_scheduled_reports_report_code"), "scheduled_reports", ["report_code"], unique=True)

    op.create_table(
        "report_snapshots",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("report_id", sa.UUID(), nullable=False),
        sa.Column("report_type", sa.String(length=40), nullable=False),
        sa.Column("generated_by_id", sa.UUID(), nullable=True),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("metrics_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["generated_by_id"], ["users.id"], name=op.f("fk_report_snapshots_generated_by_id_users"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["report_id"], ["scheduled_reports.id"], name=op.f("fk_report_snapshots_report_id_scheduled_reports"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_report_snapshots")),
    )
    op.create_index(op.f("ix_report_snapshots_id"), "report_snapshots", ["id"], unique=False)
    op.create_index(op.f("ix_report_snapshots_report_id"), "report_snapshots", ["report_id"], unique=False)


def downgrade() -> None:
    """Downgrade schema for Phase 9."""
    op.drop_table("report_snapshots")
    op.drop_table("scheduled_reports")
    op.drop_table("communication_campaigns")
    op.drop_table("biometric_punch_logs")
