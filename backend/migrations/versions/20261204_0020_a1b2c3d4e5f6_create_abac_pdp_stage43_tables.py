"""create_abac_pdp_stage43_tables

Revision ID: a1b2c3d4e5f6
Revises: 8ce774b7a69e
Create Date: 2026-12-04 00:20:00.000000+00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "a1b2c3d4e5f6"
down_revision: Union[str, Sequence[str], None] = "8ce774b7a69e"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema for Stage 4.3 (ABAC, PDP, PAP, Outbox, Network Zones, Write-Once Audit)."""
    # 1. Add authoritative authz_version column to users
    op.add_column(
        "users",
        sa.Column("authz_version", sa.Integer(), server_default="1", nullable=False),
    )

    # 2. Create policies table
    op.create_table(
        "policies",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("code", sa.String(length=100), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("target_action", sa.String(length=100), nullable=False),
        sa.Column("target_resource_type", sa.String(length=50), nullable=False),
        sa.Column("effect", sa.String(length=20), nullable=False),
        sa.Column("dsl_version", sa.String(length=10), nullable=False),
        sa.Column("conditions", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=50), nullable=False),
        sa.Column("is_critical", sa.Boolean(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_by_id", sa.UUID(), nullable=False),
        sa.Column("updated_by_id", sa.UUID(), nullable=False),
        sa.Column("approved_by_id", sa.UUID(), nullable=True),
        sa.Column("approved_version", sa.Integer(), nullable=True),
        sa.Column("approved_content_hash", sa.String(length=64), nullable=True),
        sa.Column("approval_evidence", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("activated_by_id", sa.UUID(), nullable=True),
        sa.Column("activated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["activated_by_id"], ["users.id"], name=op.f("fk_policies_activated_by_id_users"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["approved_by_id"], ["users.id"], name=op.f("fk_policies_approved_by_id_users"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], name=op.f("fk_policies_created_by_id_users"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_id"], ["users.id"], name=op.f("fk_policies_updated_by_id_users"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_policies")),
        sa.UniqueConstraint("code", name="uq_policies_code"),
    )
    op.create_index("ix_policies_action_resource_status", "policies", ["target_action", "target_resource_type", "status"], unique=False)
    op.create_index(op.f("ix_policies_code"), "policies", ["code"], unique=True)
    op.create_index(op.f("ix_policies_id"), "policies", ["id"], unique=False)
    op.create_index(op.f("ix_policies_status"), "policies", ["status"], unique=False)
    op.create_index(op.f("ix_policies_target_action"), "policies", ["target_action"], unique=False)
    op.create_index(op.f("ix_policies_target_resource_type"), "policies", ["target_resource_type"], unique=False)

    # 3. Create policy_version_history table
    op.create_table(
        "policy_version_history",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("policy_id", sa.UUID(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(length=100), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("target_action", sa.String(length=100), nullable=False),
        sa.Column("target_resource_type", sa.String(length=50), nullable=False),
        sa.Column("effect", sa.String(length=20), nullable=False),
        sa.Column("dsl_version", sa.String(length=10), nullable=False),
        sa.Column("conditions", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=50), nullable=False),
        sa.Column("is_critical", sa.Boolean(), nullable=False),
        sa.Column("change_type", sa.String(length=50), nullable=False),
        sa.Column("changed_by_id", sa.UUID(), nullable=False),
        sa.Column("changed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("change_reason", sa.Text(), nullable=True),
        sa.Column("approval_evidence", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["changed_by_id"], ["users.id"], name=op.f("fk_policy_version_history_changed_by_id_users"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["policy_id"], ["policies.id"], name=op.f("fk_policy_version_history_policy_id_policies"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_policy_version_history")),
    )
    op.create_index("ix_policy_version_history_policy_version", "policy_version_history", ["policy_id", "version"], unique=False)
    op.create_index(op.f("ix_policy_version_history_change_type"), "policy_version_history", ["change_type"], unique=False)
    op.create_index(op.f("ix_policy_version_history_id"), "policy_version_history", ["id"], unique=False)
    op.create_index(op.f("ix_policy_version_history_policy_id"), "policy_version_history", ["policy_id"], unique=False)

    # 4. Create network_zones table
    op.create_table(
        "network_zones",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("zone_code", sa.String(length=100), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("cidr_blocks", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("is_campus", sa.Boolean(), nullable=False),
        sa.Column("verification_status", sa.String(length=30), nullable=False),
        sa.Column("approved_by_id", sa.UUID(), nullable=True),
        sa.Column("effective_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["approved_by_id"], ["users.id"], name=op.f("fk_network_zones_approved_by_id_users"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_network_zones")),
        sa.UniqueConstraint("zone_code", name="uq_network_zones_zone_code"),
    )
    op.create_index(op.f("ix_network_zones_id"), "network_zones", ["id"], unique=False)
    op.create_index(op.f("ix_network_zones_verification_status"), "network_zones", ["verification_status"], unique=False)
    op.create_index(op.f("ix_network_zones_zone_code"), "network_zones", ["zone_code"], unique=True)

    # 5. Create access_control_outbox table
    op.create_table(
        "access_control_outbox",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("event_type", sa.String(length=50), nullable=False),
        sa.Column("aggregate_type", sa.String(length=50), nullable=False),
        sa.Column("aggregate_id", sa.UUID(), nullable=False),
        sa.Column("authoritative_version", sa.Integer(), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("processed", sa.Boolean(), nullable=False),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_access_control_outbox")),
    )
    op.create_index("ix_ac_outbox_aggregate", "access_control_outbox", ["aggregate_type", "aggregate_id", "processed"], unique=False)
    op.create_index("ix_ac_outbox_unprocessed", "access_control_outbox", ["processed", "created_at"], unique=False)
    op.create_index(op.f("ix_access_control_outbox_aggregate_id"), "access_control_outbox", ["aggregate_id"], unique=False)
    op.create_index(op.f("ix_access_control_outbox_aggregate_type"), "access_control_outbox", ["aggregate_type"], unique=False)
    op.create_index(op.f("ix_access_control_outbox_event_type"), "access_control_outbox", ["event_type"], unique=False)
    op.create_index(op.f("ix_access_control_outbox_id"), "access_control_outbox", ["id"], unique=False)
    op.create_index(op.f("ix_access_control_outbox_processed"), "access_control_outbox", ["processed"], unique=False)

    # 6. Create authz_system_state table
    op.create_table(
        "authz_system_state",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("state_key", sa.String(length=100), nullable=False),
        sa.Column("version_value", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_authz_system_state")),
        sa.UniqueConstraint("state_key", name="uq_authz_system_state_key"),
    )
    op.create_index(op.f("ix_authz_system_state_id"), "authz_system_state", ["id"], unique=False)
    op.create_index(op.f("ix_authz_system_state_state_key"), "authz_system_state", ["state_key"], unique=True)

    # 7. Create access_control_audit_events table
    op.create_table(
        "access_control_audit_events",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("decision_id", sa.UUID(), nullable=False),
        sa.Column("subject_id", sa.UUID(), nullable=True),
        sa.Column("action", sa.String(length=100), nullable=False),
        sa.Column("resource_type", sa.String(length=50), nullable=False),
        sa.Column("resource_id", sa.UUID(), nullable=True),
        sa.Column("matched_policy_ids", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("decision", sa.String(length=20), nullable=False),
        sa.Column("decision_code", sa.String(length=60), nullable=False),
        sa.Column("correlation_id", sa.String(length=100), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("redacted_evidence", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_access_control_audit_events")),
        sa.UniqueConstraint("decision_id", name="uq_ac_audit_decision_id"),
    )
    op.create_index("ix_ac_audit_decision_code", "access_control_audit_events", ["decision", "decision_code"], unique=False)
    op.create_index("ix_ac_audit_subject_time", "access_control_audit_events", ["subject_id", "occurred_at"], unique=False)
    op.create_index(op.f("ix_access_control_audit_events_action"), "access_control_audit_events", ["action"], unique=False)
    op.create_index(op.f("ix_access_control_audit_events_correlation_id"), "access_control_audit_events", ["correlation_id"], unique=False)
    op.create_index(op.f("ix_access_control_audit_events_decision_code"), "access_control_audit_events", ["decision_code"], unique=False)
    op.create_index(op.f("ix_access_control_audit_events_id"), "access_control_audit_events", ["id"], unique=False)
    op.create_index(op.f("ix_access_control_audit_events_occurred_at"), "access_control_audit_events", ["occurred_at"], unique=False)
    op.create_index(op.f("ix_access_control_audit_events_resource_id"), "access_control_audit_events", ["resource_id"], unique=False)
    op.create_index(op.f("ix_access_control_audit_events_resource_type"), "access_control_audit_events", ["resource_type"], unique=False)
    op.create_index(op.f("ix_access_control_audit_events_subject_id"), "access_control_audit_events", ["subject_id"], unique=False)

    # 8. Write-Once Database Immutability Triggers (Section 11.11.3)
    op.execute(
        """
        CREATE OR REPLACE FUNCTION prevent_audit_and_history_tampering()
        RETURNS TRIGGER AS $$
        BEGIN
            RAISE EXCEPTION 'Audit records and policy version history are immutable and cannot be updated or deleted.';
        END;
        $$ LANGUAGE plpgsql;
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_immutable_audit
        BEFORE UPDATE OR DELETE ON access_control_audit_events
        FOR EACH ROW EXECUTE FUNCTION prevent_audit_and_history_tampering();
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_immutable_policy_history
        BEFORE UPDATE OR DELETE ON policy_version_history
        FOR EACH ROW EXECUTE FUNCTION prevent_audit_and_history_tampering();
        """
    )


def downgrade() -> None:
    """Downgrade schema for Stage 4.3."""
    op.execute("DROP TRIGGER IF EXISTS trg_immutable_policy_history ON policy_version_history;")
    op.execute("DROP TRIGGER IF EXISTS trg_immutable_audit ON access_control_audit_events;")
    op.execute("DROP FUNCTION IF EXISTS prevent_audit_and_history_tampering();")

    op.drop_index(op.f("ix_access_control_audit_events_subject_id"), table_name="access_control_audit_events")
    op.drop_index(op.f("ix_access_control_audit_events_resource_type"), table_name="access_control_audit_events")
    op.drop_index(op.f("ix_access_control_audit_events_resource_id"), table_name="access_control_audit_events")
    op.drop_index(op.f("ix_access_control_audit_events_occurred_at"), table_name="access_control_audit_events")
    op.drop_index(op.f("ix_access_control_audit_events_id"), table_name="access_control_audit_events")
    op.drop_index(op.f("ix_access_control_audit_events_decision_code"), table_name="access_control_audit_events")
    op.drop_index(op.f("ix_access_control_audit_events_correlation_id"), table_name="access_control_audit_events")
    op.drop_index(op.f("ix_access_control_audit_events_action"), table_name="access_control_audit_events")
    op.drop_index("ix_ac_audit_subject_time", table_name="access_control_audit_events")
    op.drop_index("ix_ac_audit_decision_code", table_name="access_control_audit_events")
    op.drop_table("access_control_audit_events")

    op.drop_index(op.f("ix_authz_system_state_state_key"), table_name="authz_system_state")
    op.drop_index(op.f("ix_authz_system_state_id"), table_name="authz_system_state")
    op.drop_table("authz_system_state")

    op.drop_index(op.f("ix_access_control_outbox_processed"), table_name="access_control_outbox")
    op.drop_index(op.f("ix_access_control_outbox_id"), table_name="access_control_outbox")
    op.drop_index(op.f("ix_access_control_outbox_event_type"), table_name="access_control_outbox")
    op.drop_index(op.f("ix_access_control_outbox_aggregate_type"), table_name="access_control_outbox")
    op.drop_index(op.f("ix_access_control_outbox_aggregate_id"), table_name="access_control_outbox")
    op.drop_index("ix_ac_outbox_unprocessed", table_name="access_control_outbox")
    op.drop_index("ix_ac_outbox_aggregate", table_name="access_control_outbox")
    op.drop_table("access_control_outbox")

    op.drop_index(op.f("ix_network_zones_zone_code"), table_name="network_zones")
    op.drop_index(op.f("ix_network_zones_verification_status"), table_name="network_zones")
    op.drop_index(op.f("ix_network_zones_id"), table_name="network_zones")
    op.drop_table("network_zones")

    op.drop_index(op.f("ix_policy_version_history_policy_id"), table_name="policy_version_history")
    op.drop_index(op.f("ix_policy_version_history_id"), table_name="policy_version_history")
    op.drop_index(op.f("ix_policy_version_history_change_type"), table_name="policy_version_history")
    op.drop_index("ix_policy_version_history_policy_version", table_name="policy_version_history")
    op.drop_table("policy_version_history")

    op.drop_index(op.f("ix_policies_target_resource_type"), table_name="policies")
    op.drop_index(op.f("ix_policies_target_action"), table_name="policies")
    op.drop_index(op.f("ix_policies_status"), table_name="policies")
    op.drop_index(op.f("ix_policies_id"), table_name="policies")
    op.drop_index(op.f("ix_policies_code"), table_name="policies")
    op.drop_index("ix_policies_action_resource_status", table_name="policies")
    op.drop_table("policies")

    op.drop_column("users", "authz_version")
