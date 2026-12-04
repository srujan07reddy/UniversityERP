"""create_phase5_audit_notifications_workflows

Revision ID: d4e5f6a7b8c9
Revises: c3d4e5f6a7b8
Create Date: 2026-12-04 01:05:00.000000+00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "d4e5f6a7b8c9"
down_revision: Union[str, Sequence[str], None] = "c3d4e5f6a7b8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema for Phase 5: Institutional Audit, Notifications, and Workflow Engine."""
    # 1. institutional_audit_logs
    op.create_table(
        "institutional_audit_logs",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("event_id", sa.UUID(), nullable=False),
        sa.Column("module", sa.String(length=50), nullable=False),
        sa.Column("action", sa.String(length=100), nullable=False),
        sa.Column("entity_type", sa.String(length=80), nullable=False),
        sa.Column("entity_id", sa.UUID(), nullable=True),
        sa.Column("actor_id", sa.UUID(), nullable=True),
        sa.Column("org_unit_id", sa.UUID(), nullable=True),
        sa.Column("correlation_id", sa.String(length=100), nullable=False),
        sa.Column("severity", sa.String(length=20), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("metadata_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("prev_event_hash", sa.String(length=64), nullable=False),
        sa.Column("event_hash", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_institutional_audit_logs")),
        sa.UniqueConstraint("event_id", name="uq_inst_audit_event_id"),
    )
    op.create_index(op.f("ix_institutional_audit_logs_id"), "institutional_audit_logs", ["id"], unique=False)
    op.create_index(op.f("ix_institutional_audit_logs_module"), "institutional_audit_logs", ["module"], unique=False)
    op.create_index(op.f("ix_institutional_audit_logs_action"), "institutional_audit_logs", ["action"], unique=False)
    op.create_index(op.f("ix_institutional_audit_logs_entity_type"), "institutional_audit_logs", ["entity_type"], unique=False)
    op.create_index(op.f("ix_institutional_audit_logs_entity_id"), "institutional_audit_logs", ["entity_id"], unique=False)
    op.create_index(op.f("ix_institutional_audit_logs_actor_id"), "institutional_audit_logs", ["actor_id"], unique=False)
    op.create_index(op.f("ix_institutional_audit_logs_org_unit_id"), "institutional_audit_logs", ["org_unit_id"], unique=False)
    op.create_index(op.f("ix_institutional_audit_logs_correlation_id"), "institutional_audit_logs", ["correlation_id"], unique=False)
    op.create_index(op.f("ix_institutional_audit_logs_occurred_at"), "institutional_audit_logs", ["occurred_at"], unique=False)
    op.create_index(op.f("ix_institutional_audit_logs_event_hash"), "institutional_audit_logs", ["event_hash"], unique=False)
    op.create_index("ix_inst_audit_module_action", "institutional_audit_logs", ["module", "action"], unique=False)
    op.create_index("ix_inst_audit_entity", "institutional_audit_logs", ["entity_type", "entity_id"], unique=False)
    op.create_index("ix_inst_audit_actor_time", "institutional_audit_logs", ["actor_id", "occurred_at"], unique=False)

    # Enforce write-once immutability on institutional_audit_logs using existing DB function
    op.execute(
        """
        CREATE TRIGGER trg_immutable_institutional_audit
        BEFORE UPDATE OR DELETE ON institutional_audit_logs
        FOR EACH ROW
        EXECUTE FUNCTION prevent_audit_and_history_tampering();
        """
    )

    # 2. notification_templates
    op.create_table(
        "notification_templates",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("code", sa.String(length=100), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("channel", sa.String(length=20), nullable=False),
        sa.Column("subject_template", sa.String(length=200), nullable=False),
        sa.Column("body_template", sa.Text(), nullable=False),
        sa.Column("is_sensitive", sa.Boolean(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_notification_templates")),
        sa.UniqueConstraint("code", name="uq_notification_templates_code"),
    )
    op.create_index(op.f("ix_notification_templates_id"), "notification_templates", ["id"], unique=False)
    op.create_index(op.f("ix_notification_templates_code"), "notification_templates", ["code"], unique=True)
    op.create_index(op.f("ix_notification_templates_channel"), "notification_templates", ["channel"], unique=False)
    op.create_index(op.f("ix_notification_templates_is_active"), "notification_templates", ["is_active"], unique=False)

    # 3. notifications
    op.create_table(
        "notifications",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("recipient_id", sa.UUID(), nullable=False),
        sa.Column("channel", sa.String(length=20), nullable=False),
        sa.Column("category", sa.String(length=50), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("entity_type", sa.String(length=80), nullable=True),
        sa.Column("entity_id", sa.UUID(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("is_read", sa.Boolean(), nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("idempotency_key", sa.String(length=150), nullable=True),
        sa.Column("retry_count", sa.Integer(), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("metadata_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["recipient_id"], ["users.id"], name=op.f("fk_notifications_recipient_id_users"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_notifications")),
        sa.UniqueConstraint("idempotency_key", name="uq_notifications_idempotency_key"),
    )
    op.create_index(op.f("ix_notifications_id"), "notifications", ["id"], unique=False)
    op.create_index(op.f("ix_notifications_recipient_id"), "notifications", ["recipient_id"], unique=False)
    op.create_index(op.f("ix_notifications_channel"), "notifications", ["channel"], unique=False)
    op.create_index(op.f("ix_notifications_category"), "notifications", ["category"], unique=False)
    op.create_index(op.f("ix_notifications_status"), "notifications", ["status"], unique=False)
    op.create_index(op.f("ix_notifications_is_read"), "notifications", ["is_read"], unique=False)
    op.create_index(op.f("ix_notifications_idempotency_key"), "notifications", ["idempotency_key"], unique=True)
    op.create_index("ix_notifications_recipient_read", "notifications", ["recipient_id", "is_read", "created_at"], unique=False)

    # 4. notification_delivery_logs
    op.create_table(
        "notification_delivery_logs",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("notification_id", sa.UUID(), nullable=False),
        sa.Column("channel", sa.String(length=20), nullable=False),
        sa.Column("attempt_number", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("provider_response", sa.Text(), nullable=True),
        sa.Column("attempted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["notification_id"], ["notifications.id"], name=op.f("fk_notification_delivery_logs_notification_id_notifications"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_notification_delivery_logs")),
    )
    op.create_index(op.f("ix_notification_delivery_logs_id"), "notification_delivery_logs", ["id"], unique=False)
    op.create_index(op.f("ix_notification_delivery_logs_notification_id"), "notification_delivery_logs", ["notification_id"], unique=False)

    # 5. workflow_definitions
    op.create_table(
        "workflow_definitions",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("code", sa.String(length=100), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("module", sa.String(length=50), nullable=False),
        sa.Column("operation_type", sa.String(length=80), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("trigger_type", sa.String(length=30), nullable=False),
        sa.Column("is_sensitive", sa.Boolean(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_workflow_definitions")),
        sa.UniqueConstraint("code", name="uq_workflow_definitions_code"),
    )
    op.create_index(op.f("ix_workflow_definitions_id"), "workflow_definitions", ["id"], unique=False)
    op.create_index(op.f("ix_workflow_definitions_code"), "workflow_definitions", ["code"], unique=True)
    op.create_index(op.f("ix_workflow_definitions_module"), "workflow_definitions", ["module"], unique=False)
    op.create_index(op.f("ix_workflow_definitions_operation_type"), "workflow_definitions", ["operation_type"], unique=False)
    op.create_index(op.f("ix_workflow_definitions_is_active"), "workflow_definitions", ["is_active"], unique=False)

    # 6. workflow_versions
    op.create_table(
        "workflow_versions",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("definition_id", sa.UUID(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("is_immutable", sa.Boolean(), nullable=False),
        sa.Column("allow_cancellation", sa.Boolean(), nullable=False),
        sa.Column("allow_reopening", sa.Boolean(), nullable=False),
        sa.Column("prevent_self_approval", sa.Boolean(), nullable=False),
        sa.Column("published_by_id", sa.UUID(), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("activated_by_id", sa.UUID(), nullable=True),
        sa.Column("activated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["activated_by_id"], ["users.id"], name=op.f("fk_workflow_versions_activated_by_id_users"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["definition_id"], ["workflow_definitions.id"], name=op.f("fk_workflow_versions_definition_id_workflow_definitions"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["published_by_id"], ["users.id"], name=op.f("fk_workflow_versions_published_by_id_users"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_workflow_versions")),
        sa.UniqueConstraint("definition_id", "version", name="uq_workflow_definition_version"),
    )
    op.create_index(op.f("ix_workflow_versions_id"), "workflow_versions", ["id"], unique=False)
    op.create_index(op.f("ix_workflow_versions_definition_id"), "workflow_versions", ["definition_id"], unique=False)
    op.create_index(op.f("ix_workflow_versions_status"), "workflow_versions", ["status"], unique=False)
    op.create_index("ix_workflow_versions_def_status", "workflow_versions", ["definition_id", "status"], unique=False)

    # 7. workflow_stages
    op.create_table(
        "workflow_stages",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("version_id", sa.UUID(), nullable=False),
        sa.Column("stage_code", sa.String(length=80), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("stage_order", sa.Integer(), nullable=False),
        sa.Column("stage_type", sa.String(length=30), nullable=False),
        sa.Column("approval_policy", sa.String(length=20), nullable=False),
        sa.Column("quorum_count", sa.Integer(), nullable=True),
        sa.Column("required_role_code", sa.String(length=100), nullable=True),
        sa.Column("required_permission", sa.String(length=100), nullable=True),
        sa.Column("parallel_branches", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("routing_condition", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("sla_hours", sa.Integer(), nullable=True),
        sa.Column("warning_hours", sa.Integer(), nullable=True),
        sa.Column("escalation_role_code", sa.String(length=100), nullable=True),
        sa.Column("is_mandatory", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["version_id"], ["workflow_versions.id"], name=op.f("fk_workflow_stages_version_id_workflow_versions"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_workflow_stages")),
        sa.UniqueConstraint("version_id", "stage_code", name="uq_workflow_version_stage_code"),
    )
    op.create_index(op.f("ix_workflow_stages_id"), "workflow_stages", ["id"], unique=False)
    op.create_index(op.f("ix_workflow_stages_version_id"), "workflow_stages", ["version_id"], unique=False)

    # 8. workflow_instances
    op.create_table(
        "workflow_instances",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("instance_code", sa.String(length=100), nullable=False),
        sa.Column("definition_id", sa.UUID(), nullable=False),
        sa.Column("version_id", sa.UUID(), nullable=False),
        sa.Column("module", sa.String(length=50), nullable=False),
        sa.Column("operation_type", sa.String(length=80), nullable=False),
        sa.Column("entity_type", sa.String(length=80), nullable=False),
        sa.Column("entity_id", sa.UUID(), nullable=False),
        sa.Column("org_unit_id", sa.UUID(), nullable=True),
        sa.Column("initiator_id", sa.UUID(), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("current_stage_code", sa.String(length=80), nullable=True),
        sa.Column("context_data", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("idempotency_key", sa.String(length=150), nullable=True),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("suspended_reason", sa.Text(), nullable=True),
        sa.Column("cancellation_reason", sa.Text(), nullable=True),
        sa.Column("reopened_count", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["definition_id"], ["workflow_definitions.id"], name=op.f("fk_workflow_instances_definition_id_workflow_definitions"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["initiator_id"], ["users.id"], name=op.f("fk_workflow_instances_initiator_id_users"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["org_unit_id"], ["organizational_units.id"], name=op.f("fk_workflow_instances_org_unit_id_organizational_units"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["version_id"], ["workflow_versions.id"], name=op.f("fk_workflow_instances_version_id_workflow_versions"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_workflow_instances")),
        sa.UniqueConstraint("instance_code", name="uq_workflow_instances_code"),
        sa.UniqueConstraint("idempotency_key", name="uq_workflow_instances_idempotency"),
    )
    op.create_index(op.f("ix_workflow_instances_id"), "workflow_instances", ["id"], unique=False)
    op.create_index(op.f("ix_workflow_instances_instance_code"), "workflow_instances", ["instance_code"], unique=True)
    op.create_index(op.f("ix_workflow_instances_definition_id"), "workflow_instances", ["definition_id"], unique=False)
    op.create_index(op.f("ix_workflow_instances_version_id"), "workflow_instances", ["version_id"], unique=False)
    op.create_index(op.f("ix_workflow_instances_module"), "workflow_instances", ["module"], unique=False)
    op.create_index(op.f("ix_workflow_instances_operation_type"), "workflow_instances", ["operation_type"], unique=False)
    op.create_index(op.f("ix_workflow_instances_entity_id"), "workflow_instances", ["entity_id"], unique=False)
    op.create_index(op.f("ix_workflow_instances_org_unit_id"), "workflow_instances", ["org_unit_id"], unique=False)
    op.create_index(op.f("ix_workflow_instances_initiator_id"), "workflow_instances", ["initiator_id"], unique=False)
    op.create_index(op.f("ix_workflow_instances_status"), "workflow_instances", ["status"], unique=False)
    op.create_index("ix_wf_instances_status_unit", "workflow_instances", ["status", "org_unit_id"], unique=False)
    op.create_index("ix_wf_instances_entity", "workflow_instances", ["entity_type", "entity_id"], unique=False)

    # 9. workflow_tasks
    op.create_table(
        "workflow_tasks",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("instance_id", sa.UUID(), nullable=False),
        sa.Column("stage_code", sa.String(length=80), nullable=False),
        sa.Column("stage_name", sa.String(length=150), nullable=False),
        sa.Column("branch_code", sa.String(length=80), nullable=True),
        sa.Column("parallel_group_id", sa.UUID(), nullable=True),
        sa.Column("is_mandatory", sa.Boolean(), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("assigned_user_id", sa.UUID(), nullable=True),
        sa.Column("assigned_role_code", sa.String(length=100), nullable=True),
        sa.Column("required_permission", sa.String(length=100), nullable=True),
        sa.Column("scope_unit_id", sa.UUID(), nullable=True),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("warning_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("sla_paused", sa.Boolean(), nullable=False),
        sa.Column("escalation_level", sa.Integer(), nullable=False),
        sa.Column("escalated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("delegation_id", sa.UUID(), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["assigned_user_id"], ["users.id"], name=op.f("fk_workflow_tasks_assigned_user_id_users"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["delegation_id"], ["delegations.id"], name=op.f("fk_workflow_tasks_delegation_id_delegations"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["instance_id"], ["workflow_instances.id"], name=op.f("fk_workflow_tasks_instance_id_workflow_instances"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["scope_unit_id"], ["organizational_units.id"], name=op.f("fk_workflow_tasks_scope_unit_id_organizational_units"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_workflow_tasks")),
    )
    op.create_index(op.f("ix_workflow_tasks_id"), "workflow_tasks", ["id"], unique=False)
    op.create_index(op.f("ix_workflow_tasks_instance_id"), "workflow_tasks", ["instance_id"], unique=False)
    op.create_index(op.f("ix_workflow_tasks_parallel_group_id"), "workflow_tasks", ["parallel_group_id"], unique=False)
    op.create_index(op.f("ix_workflow_tasks_status"), "workflow_tasks", ["status"], unique=False)
    op.create_index(op.f("ix_workflow_tasks_assigned_user_id"), "workflow_tasks", ["assigned_user_id"], unique=False)
    op.create_index(op.f("ix_workflow_tasks_assigned_role_code"), "workflow_tasks", ["assigned_role_code"], unique=False)
    op.create_index("ix_wf_tasks_status_due", "workflow_tasks", ["status", "due_at"], unique=False)
    op.create_index("ix_wf_tasks_assigned_user", "workflow_tasks", ["assigned_user_id", "status"], unique=False)

    # 10. workflow_actions
    op.create_table(
        "workflow_actions",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("instance_id", sa.UUID(), nullable=False),
        sa.Column("task_id", sa.UUID(), nullable=True),
        sa.Column("actor_id", sa.UUID(), nullable=False),
        sa.Column("acting_role_code", sa.String(length=100), nullable=True),
        sa.Column("delegation_id", sa.UUID(), nullable=True),
        sa.Column("action", sa.String(length=30), nullable=False),
        sa.Column("decision", sa.String(length=30), nullable=True),
        sa.Column("remarks", sa.Text(), nullable=True),
        sa.Column("idempotency_key", sa.String(length=150), nullable=True),
        sa.Column("acted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["actor_id"], ["users.id"], name=op.f("fk_workflow_actions_actor_id_users"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["delegation_id"], ["delegations.id"], name=op.f("fk_workflow_actions_delegation_id_delegations"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["instance_id"], ["workflow_instances.id"], name=op.f("fk_workflow_actions_instance_id_workflow_instances"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["task_id"], ["workflow_tasks.id"], name=op.f("fk_workflow_actions_task_id_workflow_tasks"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_workflow_actions")),
        sa.UniqueConstraint("idempotency_key", name="uq_workflow_actions_idempotency"),
    )
    op.create_index(op.f("ix_workflow_actions_id"), "workflow_actions", ["id"], unique=False)
    op.create_index(op.f("ix_workflow_actions_instance_id"), "workflow_actions", ["instance_id"], unique=False)
    op.create_index(op.f("ix_workflow_actions_task_id"), "workflow_actions", ["task_id"], unique=False)
    op.create_index(op.f("ix_workflow_actions_actor_id"), "workflow_actions", ["actor_id"], unique=False)
    op.create_index(op.f("ix_workflow_actions_action"), "workflow_actions", ["action"], unique=False)

    # 11. workflow_outbox
    op.create_table(
        "workflow_outbox",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("event_type", sa.String(length=60), nullable=False),
        sa.Column("instance_id", sa.UUID(), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("processed", sa.Boolean(), nullable=False),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_workflow_outbox")),
    )
    op.create_index(op.f("ix_workflow_outbox_id"), "workflow_outbox", ["id"], unique=False)
    op.create_index(op.f("ix_workflow_outbox_event_type"), "workflow_outbox", ["event_type"], unique=False)
    op.create_index(op.f("ix_workflow_outbox_instance_id"), "workflow_outbox", ["instance_id"], unique=False)
    op.create_index(op.f("ix_workflow_outbox_processed"), "workflow_outbox", ["processed"], unique=False)
    op.create_index("ix_wf_outbox_unprocessed", "workflow_outbox", ["processed", "created_at"], unique=False)


def downgrade() -> None:
    """Downgrade schema for Phase 5."""
    op.drop_table("workflow_outbox")
    op.drop_table("workflow_actions")
    op.drop_table("workflow_tasks")
    op.drop_table("workflow_instances")
    op.drop_table("workflow_stages")
    op.drop_table("workflow_versions")
    op.drop_table("workflow_definitions")
    op.drop_table("notification_delivery_logs")
    op.drop_table("notifications")
    op.drop_table("notification_templates")
    op.execute("DROP TRIGGER IF EXISTS trg_immutable_institutional_audit ON institutional_audit_logs;")
    op.drop_table("institutional_audit_logs")
