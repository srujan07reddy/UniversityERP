"""create_sod_delegations_stage44_tables

Revision ID: b2c3d4e5f6a7
Revises: a1b2c3d4e5f6
Create Date: 2026-12-04 00:40:00.000000+00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "b2c3d4e5f6a7"
down_revision: Union[str, Sequence[str], None] = "a1b2c3d4e5f6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema for Stage 4.4 (SoD Conflict Matrix, Two-Person Approvals, Temporary Delegations)."""
    # 1. sod_conflict_rules
    op.create_table(
        "sod_conflict_rules",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("rule_code", sa.String(length=100), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("primary_permission", sa.String(length=100), nullable=False),
        sa.Column("incompatible_permission", sa.String(length=100), nullable=False),
        sa.Column("scope_mode", sa.String(length=30), nullable=False),
        sa.Column("severity", sa.String(length=20), nullable=False),
        sa.Column("rationale", sa.Text(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sod_conflict_rules")),
        sa.UniqueConstraint("rule_code", name="uq_sod_conflict_rules_code"),
    )
    op.create_index("ix_sod_rules_perm_pair", "sod_conflict_rules", ["primary_permission", "incompatible_permission"], unique=False)
    op.create_index(op.f("ix_sod_conflict_rules_id"), "sod_conflict_rules", ["id"], unique=False)
    op.create_index(op.f("ix_sod_conflict_rules_incompatible_permission"), "sod_conflict_rules", ["incompatible_permission"], unique=False)
    op.create_index(op.f("ix_sod_conflict_rules_is_active"), "sod_conflict_rules", ["is_active"], unique=False)
    op.create_index(op.f("ix_sod_conflict_rules_primary_permission"), "sod_conflict_rules", ["primary_permission"], unique=False)
    op.create_index(op.f("ix_sod_conflict_rules_rule_code"), "sod_conflict_rules", ["rule_code"], unique=True)

    # 2. approval_requests
    op.create_table(
        "approval_requests",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("operation_type", sa.String(length=50), nullable=False),
        sa.Column("target_permission", sa.String(length=100), nullable=False),
        sa.Column("target_resource_type", sa.String(length=50), nullable=True),
        sa.Column("target_resource_id", sa.UUID(), nullable=True),
        sa.Column("scope_type", sa.String(length=50), nullable=True),
        sa.Column("scope_unit_id", sa.UUID(), nullable=True),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("requester_id", sa.UUID(), nullable=False),
        sa.Column("recommender_id", sa.UUID(), nullable=True),
        sa.Column("approver_id", sa.UUID(), nullable=True),
        sa.Column("execution_identity_id", sa.UUID(), nullable=True),
        sa.Column("approval_status", sa.String(length=30), nullable=False),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("enacted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("justification", sa.Text(), nullable=False),
        sa.Column("rejection_reason", sa.Text(), nullable=True),
        sa.Column("sod_validation_passed", sa.Boolean(), nullable=False),
        sa.Column("sod_conflict_notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["approver_id"], ["users.id"], name=op.f("fk_approval_requests_approver_id_users"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["execution_identity_id"], ["users.id"], name=op.f("fk_approval_requests_execution_identity_id_users"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["recommender_id"], ["users.id"], name=op.f("fk_approval_requests_recommender_id_users"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["requester_id"], ["users.id"], name=op.f("fk_approval_requests_requester_id_users"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["scope_unit_id"], ["organizational_units.id"], name=op.f("fk_approval_requests_scope_unit_id_organizational_units"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_approval_requests")),
    )
    op.create_index("ix_approval_requests_status_req", "approval_requests", ["approval_status", "requester_id"], unique=False)
    op.create_index(op.f("ix_approval_requests_approval_status"), "approval_requests", ["approval_status"], unique=False)
    op.create_index(op.f("ix_approval_requests_id"), "approval_requests", ["id"], unique=False)
    op.create_index(op.f("ix_approval_requests_operation_type"), "approval_requests", ["operation_type"], unique=False)
    op.create_index(op.f("ix_approval_requests_requester_id"), "approval_requests", ["requester_id"], unique=False)
    op.create_index(op.f("ix_approval_requests_target_permission"), "approval_requests", ["target_permission"], unique=False)

    # 3. delegations
    op.create_table(
        "delegations",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("delegator_id", sa.UUID(), nullable=False),
        sa.Column("delegatee_id", sa.UUID(), nullable=False),
        sa.Column("source_assignment_id", sa.UUID(), nullable=False),
        sa.Column("role_id", sa.UUID(), nullable=False),
        sa.Column("delegated_permissions", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("scope_type", sa.String(length=50), nullable=False),
        sa.Column("scope_unit_id", sa.UUID(), nullable=True),
        sa.Column("valid_from", sa.DateTime(timezone=True), nullable=False),
        sa.Column("valid_to", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("revoked_by_id", sa.UUID(), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revocation_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["delegatee_id"], ["users.id"], name=op.f("fk_delegations_delegatee_id_users"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["delegator_id"], ["users.id"], name=op.f("fk_delegations_delegator_id_users"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["revoked_by_id"], ["users.id"], name=op.f("fk_delegations_revoked_by_id_users"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["role_id"], ["roles.id"], name=op.f("fk_delegations_role_id_roles"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["scope_unit_id"], ["organizational_units.id"], name=op.f("fk_delegations_scope_unit_id_organizational_units"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["source_assignment_id"], ["user_role_assignments.id"], name=op.f("fk_delegations_source_assignment_id_user_role_assignments"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_delegations")),
    )
    op.create_index("ix_delegations_delegatee_active", "delegations", ["delegatee_id", "status", "valid_from", "valid_to"], unique=False)
    op.create_index(op.f("ix_delegations_delegatee_id"), "delegations", ["delegatee_id"], unique=False)
    op.create_index(op.f("ix_delegations_delegator_id"), "delegations", ["delegator_id"], unique=False)
    op.create_index(op.f("ix_delegations_id"), "delegations", ["id"], unique=False)
    op.create_index(op.f("ix_delegations_role_id"), "delegations", ["role_id"], unique=False)
    op.create_index(op.f("ix_delegations_scope_type"), "delegations", ["scope_type"], unique=False)
    op.create_index(op.f("ix_delegations_scope_unit_id"), "delegations", ["scope_unit_id"], unique=False)
    op.create_index(op.f("ix_delegations_source_assignment_id"), "delegations", ["source_assignment_id"], unique=False)
    op.create_index(op.f("ix_delegations_status"), "delegations", ["status"], unique=False)


def downgrade() -> None:
    """Downgrade schema for Stage 4.4."""
    op.drop_index(op.f("ix_delegations_status"), table_name="delegations")
    op.drop_index(op.f("ix_delegations_source_assignment_id"), table_name="delegations")
    op.drop_index(op.f("ix_delegations_scope_unit_id"), table_name="delegations")
    op.drop_index(op.f("ix_delegations_scope_type"), table_name="delegations")
    op.drop_index(op.f("ix_delegations_role_id"), table_name="delegations")
    op.drop_index(op.f("ix_delegations_id"), table_name="delegations")
    op.drop_index(op.f("ix_delegations_delegator_id"), table_name="delegations")
    op.drop_index(op.f("ix_delegations_delegatee_id"), table_name="delegations")
    op.drop_index("ix_delegations_delegatee_active", table_name="delegations")
    op.drop_table("delegations")

    op.drop_index(op.f("ix_approval_requests_target_permission"), table_name="approval_requests")
    op.drop_index(op.f("ix_approval_requests_requester_id"), table_name="approval_requests")
    op.drop_index(op.f("ix_approval_requests_operation_type"), table_name="approval_requests")
    op.drop_index(op.f("ix_approval_requests_id"), table_name="approval_requests")
    op.drop_index(op.f("ix_approval_requests_approval_status"), table_name="approval_requests")
    op.drop_index("ix_approval_requests_status_req", table_name="approval_requests")
    op.drop_table("approval_requests")

    op.drop_index(op.f("ix_sod_conflict_rules_rule_code"), table_name="sod_conflict_rules")
    op.drop_index(op.f("ix_sod_conflict_rules_primary_permission"), table_name="sod_conflict_rules")
    op.drop_index(op.f("ix_sod_conflict_rules_is_active"), table_name="sod_conflict_rules")
    op.drop_index(op.f("ix_sod_conflict_rules_incompatible_permission"), table_name="sod_conflict_rules")
    op.drop_index(op.f("ix_sod_conflict_rules_id"), table_name="sod_conflict_rules")
    op.drop_index("ix_sod_rules_perm_pair", table_name="sod_conflict_rules")
    op.drop_table("sod_conflict_rules")
