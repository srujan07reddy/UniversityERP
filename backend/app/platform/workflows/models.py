import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional
from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import AuditBaseModel


class WorkflowDefinition(AuditBaseModel):
    """
    Reusable institutional workflow template metadata across ERP modules.
    """
    __tablename__ = "workflow_definitions"
    __table_args__ = (
        UniqueConstraint("code", name="uq_workflow_definitions_code"),
    )

    code: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    module: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    operation_type: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    trigger_type: Mapped[str] = mapped_column(String(30), default="MANUAL", nullable=False)
    # MANUAL | EVENT | SCHEDULED
    is_sensitive: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)

    versions: Mapped[List["WorkflowVersion"]] = relationship(
        back_populates="definition",
        order_by="WorkflowVersion.version.desc()",
        lazy="selectin",
    )


class WorkflowVersion(AuditBaseModel):
    """
    Versioned workflow definition. Published/Active versions are strictly immutable;
    in-flight WorkflowInstances remain bound to their starting version_id.
    """
    __tablename__ = "workflow_versions"
    __table_args__ = (
        UniqueConstraint("definition_id", "version", name="uq_workflow_definition_version"),
        Index("ix_workflow_versions_def_status", "definition_id", "status"),
    )

    definition_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("workflow_definitions.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="DRAFT", nullable=False, index=True)
    # DRAFT | PUBLISHED | ACTIVE | DEPRECATED | ARCHIVED
    is_immutable: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    allow_cancellation: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    allow_reopening: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    prevent_self_approval: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    published_by_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
    )
    published_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    activated_by_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
    )
    activated_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    definition: Mapped["WorkflowDefinition"] = relationship(back_populates="versions")
    stages: Mapped[List["WorkflowStage"]] = relationship(
        back_populates="workflow_version",
        order_by="WorkflowStage.stage_order.asc()",
        cascade="all, delete-orphan",
        lazy="selectin",
    )


class WorkflowStage(AuditBaseModel):
    """
    Ordered stage within a WorkflowVersion supporting sequential, parallel gateway,
    conditional routing, quorum policies, and SLA escalation thresholds.
    """
    __tablename__ = "workflow_stages"
    __table_args__ = (
        UniqueConstraint("version_id", "stage_code", name="uq_workflow_version_stage_code"),
    )

    version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("workflow_versions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    stage_code: Mapped[str] = mapped_column(String(80), nullable=False)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    stage_order: Mapped[int] = mapped_column(Integer, nullable=False)
    stage_type: Mapped[str] = mapped_column(String(30), default="SEQUENTIAL", nullable=False)
    # SEQUENTIAL | PARALLEL_GATEWAY | EXECUTION
    approval_policy: Mapped[str] = mapped_column(String(20), default="ANY_ONE", nullable=False)
    # ALL | ANY_ONE | QUORUM | NONE
    quorum_count: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    required_role_code: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    required_permission: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    parallel_branches: Mapped[List[Dict[str, Any]]] = mapped_column(JSONB, default=list, nullable=False)
    routing_condition: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSONB, nullable=True)
    sla_hours: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    warning_hours: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    escalation_role_code: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    is_mandatory: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    workflow_version: Mapped["WorkflowVersion"] = relationship(back_populates="stages")


class WorkflowInstance(AuditBaseModel):
    """
    Active or historical workflow execution bound to a specific immutable WorkflowVersion
    and referencing the owning business module entity without duplicating its records.
    """
    __tablename__ = "workflow_instances"
    __table_args__ = (
        UniqueConstraint("instance_code", name="uq_workflow_instances_code"),
        UniqueConstraint("idempotency_key", name="uq_workflow_instances_idempotency"),
        Index("ix_wf_instances_status_unit", "status", "org_unit_id"),
        Index("ix_wf_instances_entity", "entity_type", "entity_id"),
    )

    instance_code: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)
    definition_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("workflow_definitions.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("workflow_versions.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    module: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    operation_type: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    entity_type: Mapped[str] = mapped_column(String(80), nullable=False)
    entity_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    org_unit_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizational_units.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    initiator_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    status: Mapped[str] = mapped_column(String(30), default="DRAFT", nullable=False, index=True)
    # DRAFT, SUBMITTED, IN_PROGRESS, PENDING_APPROVAL, CHANGES_REQUESTED, RESUBMITTED,
    # APPROVED, REJECTED, ON_HOLD, CANCELLED, COMPLETED, CLOSED
    current_stage_code: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    context_data: Mapped[Dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    idempotency_key: Mapped[Optional[str]] = mapped_column(String(150), unique=True, nullable=True)

    submitted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    approved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    closed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    suspended_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    cancellation_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    reopened_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    workflow_version: Mapped["WorkflowVersion"] = relationship(foreign_keys=[version_id], lazy="selectin")
    tasks: Mapped[List["WorkflowTask"]] = relationship(
        back_populates="instance",
        order_by="WorkflowTask.created_at.asc()",
        lazy="selectin",
    )
    actions: Mapped[List["WorkflowAction"]] = relationship(
        back_populates="instance",
        order_by="WorkflowAction.acted_at.asc()",
        lazy="selectin",
    )


class WorkflowTask(AuditBaseModel):
    """
    Assigned workflow work item (sequential, parallel branch, or execution stage).
    """
    __tablename__ = "workflow_tasks"
    __table_args__ = (
        Index("ix_wf_tasks_status_due", "status", "due_at"),
        Index("ix_wf_tasks_assigned_user", "assigned_user_id", "status"),
    )

    instance_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("workflow_instances.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    stage_code: Mapped[str] = mapped_column(String(80), nullable=False)
    stage_name: Mapped[str] = mapped_column(String(150), nullable=False)
    branch_code: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    parallel_group_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), nullable=True, index=True)
    is_mandatory: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="PENDING", nullable=False, index=True)
    # PENDING | CLAIMED | APPROVED | REJECTED | CHANGES_REQUESTED | FORWARDED | SKIPPED | CANCELLED | EXPIRED

    assigned_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    assigned_role_code: Mapped[Optional[str]] = mapped_column(String(100), nullable=True, index=True)
    required_permission: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    scope_unit_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizational_units.id", ondelete="RESTRICT"),
        nullable=True,
    )

    due_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    warning_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    sla_paused: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    escalation_level: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    escalated_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    delegation_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("delegations.id", ondelete="RESTRICT"),
        nullable=True,
    )
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    instance: Mapped["WorkflowInstance"] = relationship(back_populates="tasks")


class WorkflowAction(AuditBaseModel):
    """
    Immutable chronological record of every decision and lifecycle action on a workflow.
    """
    __tablename__ = "workflow_actions"
    __table_args__ = (
        UniqueConstraint("idempotency_key", name="uq_workflow_actions_idempotency"),
    )

    instance_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("workflow_instances.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    task_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("workflow_tasks.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    actor_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    acting_role_code: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    delegation_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("delegations.id", ondelete="RESTRICT"),
        nullable=True,
    )
    action: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    decision: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    remarks: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    idempotency_key: Mapped[Optional[str]] = mapped_column(String(150), unique=True, nullable=True)
    acted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    instance: Mapped["WorkflowInstance"] = relationship(back_populates="actions")


class WorkflowOutbox(AuditBaseModel):
    """
    Transactional outbox for reliable event publishing, notifications, and SLA triggers.
    """
    __tablename__ = "workflow_outbox"
    __table_args__ = (
        Index("ix_wf_outbox_unprocessed", "processed", "created_at"),
    )

    event_type: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    instance_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    payload: Mapped[Dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    processed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    processed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
