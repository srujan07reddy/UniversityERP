"""create_certification_and_audit_chain_stage46

Revision ID: c3d4e5f6a7b8
Revises: b2c3d4e5f6a7
Create Date: 2026-12-04 00:50:00.000000+00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "c3d4e5f6a7b8"
down_revision: Union[str, Sequence[str], None] = "b2c3d4e5f6a7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema for Stage 4.6 (Tamper-Evident Audit Hash Chain & Access Certification)."""
    op.add_column(
        "access_control_audit_events",
        sa.Column("prev_event_hash", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "access_control_audit_events",
        sa.Column("event_hash", sa.String(length=64), nullable=True),
    )
    op.create_index(
        op.f("ix_access_control_audit_events_event_hash"),
        "access_control_audit_events",
        ["event_hash"],
        unique=False,
    )

    op.create_table(
        "access_certification_campaigns",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("campaign_code", sa.String(length=100), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("scope_type", sa.String(length=50), nullable=False),
        sa.Column("scope_unit_id", sa.UUID(), nullable=True),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by_id", sa.UUID(), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], name=op.f("fk_access_certification_campaigns_created_by_id_users"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["scope_unit_id"], ["organizational_units.id"], name=op.f("fk_access_certification_campaigns_scope_unit_id_organizational_units"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_access_certification_campaigns")),
        sa.UniqueConstraint("campaign_code", name="uq_ac_cert_campaign_code"),
    )
    op.create_index(op.f("ix_access_certification_campaigns_campaign_code"), "access_certification_campaigns", ["campaign_code"], unique=True)
    op.create_index(op.f("ix_access_certification_campaigns_id"), "access_certification_campaigns", ["id"], unique=False)
    op.create_index(op.f("ix_access_certification_campaigns_status"), "access_certification_campaigns", ["status"], unique=False)

    op.create_table(
        "access_certification_items",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("campaign_id", sa.UUID(), nullable=False),
        sa.Column("assignment_id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("role_id", sa.UUID(), nullable=False),
        sa.Column("reviewer_id", sa.UUID(), nullable=True),
        sa.Column("decision", sa.String(length=20), nullable=False),
        sa.Column("decision_notes", sa.Text(), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["assignment_id"], ["user_role_assignments.id"], name=op.f("fk_access_certification_items_assignment_id_user_role_assignments"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["campaign_id"], ["access_certification_campaigns.id"], name=op.f("fk_access_certification_items_campaign_id_access_certification_campaigns"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["reviewer_id"], ["users.id"], name=op.f("fk_access_certification_items_reviewer_id_users"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["role_id"], ["roles.id"], name=op.f("fk_access_certification_items_role_id_roles"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name=op.f("fk_access_certification_items_user_id_users"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_access_certification_items")),
        sa.UniqueConstraint("campaign_id", "assignment_id", name="uq_cert_campaign_assignment"),
    )
    op.create_index("ix_cert_items_campaign_decision", "access_certification_items", ["campaign_id", "decision"], unique=False)
    op.create_index(op.f("ix_access_certification_items_assignment_id"), "access_certification_items", ["assignment_id"], unique=False)
    op.create_index(op.f("ix_access_certification_items_campaign_id"), "access_certification_items", ["campaign_id"], unique=False)
    op.create_index(op.f("ix_access_certification_items_decision"), "access_certification_items", ["decision"], unique=False)
    op.create_index(op.f("ix_access_certification_items_id"), "access_certification_items", ["id"], unique=False)
    op.create_index(op.f("ix_access_certification_items_role_id"), "access_certification_items", ["role_id"], unique=False)
    op.create_index(op.f("ix_access_certification_items_user_id"), "access_certification_items", ["user_id"], unique=False)


def downgrade() -> None:
    """Downgrade schema for Stage 4.6."""
    op.drop_index(op.f("ix_access_certification_items_user_id"), table_name="access_certification_items")
    op.drop_index(op.f("ix_access_certification_items_role_id"), table_name="access_certification_items")
    op.drop_index(op.f("ix_access_certification_items_id"), table_name="access_certification_items")
    op.drop_index(op.f("ix_access_certification_items_decision"), table_name="access_certification_items")
    op.drop_index(op.f("ix_access_certification_items_campaign_id"), table_name="access_certification_items")
    op.drop_index(op.f("ix_access_certification_items_assignment_id"), table_name="access_certification_items")
    op.drop_index("ix_cert_items_campaign_decision", table_name="access_certification_items")
    op.drop_table("access_certification_items")

    op.drop_index(op.f("ix_access_certification_campaigns_status"), table_name="access_certification_campaigns")
    op.drop_index(op.f("ix_access_certification_campaigns_id"), table_name="access_certification_campaigns")
    op.drop_index(op.f("ix_access_certification_campaigns_campaign_code"), table_name="access_certification_campaigns")
    op.drop_table("access_certification_campaigns")

    op.drop_index(op.f("ix_access_control_audit_events_event_hash"), table_name="access_control_audit_events")
    op.drop_column("access_control_audit_events", "event_hash")
    op.drop_column("access_control_audit_events", "prev_event_hash")
