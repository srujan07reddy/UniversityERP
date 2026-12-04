import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional, TYPE_CHECKING
from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import AuditBaseModel

if TYPE_CHECKING:
    from app.platform.identity.models import User
    from app.platform.organization.models import OrganizationalUnit


# ==============================================================================
# 1. Permission Aggregate Primitive
# ==============================================================================

class Permission(AuditBaseModel):
    """
    Atomic authorization primitive representing a discrete operation.
    Enforces the strict domain:resource:action naming convention and risk classification.
    """
    __tablename__ = "permissions"
    __table_args__ = (
        UniqueConstraint("code", name="uq_permissions_code"),
        Index("ix_permissions_domain_resource", "domain", "resource"),
        Index("ix_permissions_risk_level", "risk_level"),
    )

    code: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)
    # Strictly domain:resource:action (e.g., student:profile:read)
    domain: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    resource: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    action: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    display_name: Mapped[str] = mapped_column(String(150), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    risk_level: Mapped[str] = mapped_column(String(20), default="STANDARD", nullable=False, index=True)
    # Risk Levels: LOW, STANDARD, SENSITIVE, CRITICAL
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)

    # Relationships
    role_associations: Mapped[List["RolePermission"]] = relationship(
        back_populates="permission",
        cascade="all, delete-orphan",
        lazy="selectin",
    )


# ==============================================================================
# 2. Application Role Aggregate Template
# ==============================================================================

class Role(AuditBaseModel):
    """
    Scope-agnostic collection of permissions.
    Maintains an integer version for Optimistic Concurrency Control (OCC).
    """
    __tablename__ = "roles"
    __table_args__ = (
        UniqueConstraint("code", name="uq_roles_code"),
    )

    code: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(50), default="ACTIVE", nullable=False, index=True)
    # Statuses: DRAFT, ACTIVE, DEPRECATED, ARCHIVED
    is_system: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    # System roles cannot be deleted or stripped of core permissions via standard APIs
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    # Optimistic locking counter

    # Relationships
    permissions_association: Mapped[List["RolePermission"]] = relationship(
        back_populates="role",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    version_history: Mapped[List["RoleVersionHistory"]] = relationship(
        back_populates="role",
        passive_deletes="all",  # RESTRICT delete enforcement
        order_by="RoleVersionHistory.version.desc()",
        lazy="selectin",
    )
    assignments: Mapped[List["UserRoleAssignment"]] = relationship(
        back_populates="role",
        passive_deletes="all",  # RESTRICT delete enforcement
        lazy="selectin",
    )


# ==============================================================================
# 3. Role-Permission Join Mapping
# ==============================================================================

class RolePermission(AuditBaseModel):
    """
    Many-to-many join table mapping permissions to roles with provenance metadata.
    Any mutation to this mapping strictly appends a snapshot to role_version_history.
    """
    __tablename__ = "role_permissions"
    __table_args__ = (
        UniqueConstraint("role_id", "permission_id", name="uq_role_permission"),
    )

    role_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("roles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    permission_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("permissions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    granted_by_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    # Relationships
    role: Mapped["Role"] = relationship(back_populates="permissions_association")
    permission: Mapped["Permission"] = relationship(back_populates="role_associations", lazy="selectin")


# ==============================================================================
# 4. Append-Only Role Version History
# ==============================================================================

class RoleVersionHistory(AuditBaseModel):
    """
    Append-only audit ledger recording every mutation to a role.
    Guarantees forensic compliance and historical role reconstruction.
    """
    __tablename__ = "role_version_history"
    __table_args__ = (
        UniqueConstraint("role_id", "version", name="uq_role_version_history_version"),
        Index("ix_role_version_history_role_version", "role_id", "version"),
    )

    role_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("roles.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(50), nullable=False)
    permissions_snapshot: Mapped[List[str]] = mapped_column(JSONB, nullable=False)
    # Sorted JSONB array of strings: ["student:profile:read", "student:profile:update"]
    change_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    # Types: CREATED, METADATA_UPDATED, PERMISSIONS_UPDATED, STATUS_CHANGED, SEEDED
    changed_by_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    change_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Relationships
    role: Mapped["Role"] = relationship(back_populates="version_history")


# ==============================================================================
# 5. User Role Assignment Aggregate (Organizational Scope Binding)
# ==============================================================================

class UserRoleAssignment(AuditBaseModel):
    """
    Active binding connecting a User to a Role bounded by an Organizational Scope.
    Enforces zero-cascade deletion (RESTRICT) on all references to preserve institutional audit trails.
    """
    __tablename__ = "user_role_assignments"
    __table_args__ = (
        Index("ix_user_role_assignment_active", "user_id", "role_id", "status"),
        Index("ix_user_role_assignment_scope", "scope_type", "scope_unit_id"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),  # Zero-cascade safety
        nullable=False,
        index=True,
    )
    role_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("roles.id", ondelete="RESTRICT"),  # Zero-cascade safety
        nullable=False,
        index=True,
    )
    scope_type: Mapped[str] = mapped_column(String(50), default="PERSONAL", nullable=False, index=True)
    # Types: UNIVERSITY, SCHOOL, DEPARTMENT, PROGRAM, BATCH, SECTION, FUNCTIONAL_UNIT, PERSONAL
    scope_unit_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizational_units.id", ondelete="RESTRICT"),  # Zero-cascade safety
        nullable=True,
        index=True,
    )
    valid_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    valid_to: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(50), default="ACTIVE", nullable=False, index=True)
    # Statuses: ACTIVE, INACTIVE, REVOKED, EXPIRED

    assigned_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),  # Zero-cascade safety
        nullable=False,
    )
    approved_by_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    revoked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    revocation_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Relationships
    user: Mapped["User"] = relationship(foreign_keys=[user_id], lazy="selectin")
    role: Mapped["Role"] = relationship(back_populates="assignments", lazy="selectin")
    scope_unit: Mapped[Optional["OrganizationalUnit"]] = relationship(foreign_keys=[scope_unit_id], lazy="selectin")


# ==============================================================================
# 6. Contextual ABAC Policy Aggregate (Stage 4.3 PAP/PDP)
# ==============================================================================

class Policy(AuditBaseModel):
    """
    Declarative contextual authorization policy governed by a strict, versioned Policy DSL.
    Enforces OCC (version), cryptographic content hashing, and multi-party approval provenance.
    """
    __tablename__ = "policies"
    __table_args__ = (
        UniqueConstraint("code", name="uq_policies_code"),
        Index("ix_policies_action_resource_status", "target_action", "target_resource_type", "status"),
    )

    code: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    target_action: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    target_resource_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)

    # Explicit Policy Effect: PERMIT | DENY
    effect: Mapped[str] = mapped_column(String(20), default="PERMIT", nullable=False)

    # DSL Schema & Conditions
    dsl_version: Mapped[str] = mapped_column(String(10), default="1.0", nullable=False)
    conditions: Mapped[Dict[str, Any]] = mapped_column(JSONB, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)

    # Lifecycle Statuses: DRAFT, PENDING_APPROVAL, APPROVED, ACTIVE, DEPRECATED, ARCHIVED
    status: Mapped[str] = mapped_column(String(50), default="DRAFT", nullable=False, index=True)
    is_critical: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    # Complete Approval Provenance (Zero-cascade RESTRICT FKs)
    created_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    updated_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    approved_by_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
    )
    approved_version: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    approved_content_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    approval_evidence: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSONB, nullable=True)
    activated_by_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
    )
    activated_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    # Relationships
    version_history: Mapped[List["PolicyVersionHistory"]] = relationship(
        back_populates="policy",
        passive_deletes="all",
        order_by="PolicyVersionHistory.version.desc()",
        lazy="selectin",
    )


# ==============================================================================
# 7. Append-Only Policy Version History (Write-Once DB Trigger Protected)
# ==============================================================================

class PolicyVersionHistory(AuditBaseModel):
    """
    Immutable append-only version history for every policy mutation, approval, and activation.
    Protected by PostgreSQL BEFORE UPDATE OR DELETE trigger.
    """
    __tablename__ = "policy_version_history"
    __table_args__ = (
        Index("ix_policy_version_history_policy_version", "policy_id", "version"),
    )

    policy_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("policies.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    code: Mapped[str] = mapped_column(String(100), nullable=False)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    target_action: Mapped[str] = mapped_column(String(100), nullable=False)
    target_resource_type: Mapped[str] = mapped_column(String(50), nullable=False)
    effect: Mapped[str] = mapped_column(String(20), nullable=False)
    dsl_version: Mapped[str] = mapped_column(String(10), nullable=False)
    conditions: Mapped[Dict[str, Any]] = mapped_column(JSONB, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(50), nullable=False)
    is_critical: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    change_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    # Types: CREATED, UPDATED, APPROVED, ACTIVATED, DEACTIVATED, ROLLED_BACK
    changed_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    change_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    approval_evidence: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSONB, nullable=True)

    # Relationships
    policy: Mapped["Policy"] = relationship(back_populates="version_history")


# ==============================================================================
# 8. Verified Campus Network Zones Registry (Stage 4.3 Environmental Trust)
# ==============================================================================

class NetworkZone(AuditBaseModel):
    """
    Centrally managed network zone registry.
    Only zones with verification_status == 'VERIFIED' are trusted for campus CIDR checks.
    """
    __tablename__ = "network_zones"
    __table_args__ = (
        UniqueConstraint("zone_code", name="uq_network_zones_zone_code"),
    )

    zone_code: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    cidr_blocks: Mapped[List[str]] = mapped_column(JSONB, nullable=False)
    is_campus: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    verification_status: Mapped[str] = mapped_column(String(30), default="PLACEHOLDER", nullable=False, index=True)
    # Statuses: PLACEHOLDER, PENDING_VERIFICATION, VERIFIED
    approved_by_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
    )
    effective_date: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


# ==============================================================================
# 9. Transactional Outbox & Global Authz State (Stage 4.3 Cache Consistency)
# ==============================================================================

class AccessControlOutbox(AuditBaseModel):
    """
    Transactional outbox table written in the same DB transaction as authorization mutations.
    Used to guarantee Valkey cache synchronization and detect pending invalidations.
    """
    __tablename__ = "access_control_outbox"
    __table_args__ = (
        Index("ix_ac_outbox_unprocessed", "processed", "created_at"),
        Index("ix_ac_outbox_aggregate", "aggregate_type", "aggregate_id", "processed"),
    )

    event_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    aggregate_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    # Types: USER, ROLE, POLICY
    aggregate_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    authoritative_version: Mapped[int] = mapped_column(Integer, nullable=False)
    payload: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSONB, nullable=True)
    processed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    processed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class AuthzSystemState(AuditBaseModel):
    """
    Authoritative global authorization version counters stored in PostgreSQL (e.g., global_policy_version).
    """
    __tablename__ = "authz_system_state"
    __table_args__ = (
        UniqueConstraint("state_key", name="uq_authz_system_state_key"),
    )

    state_key: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)
    version_value: Mapped[int] = mapped_column(Integer, default=1, nullable=False)


# ==============================================================================
# 10. Immutable Forensic Authorization Audit Events (Write-Once Trigger)
# ==============================================================================

class AccessControlAuditEventRecord(AuditBaseModel):
    """
    Write-once forensic audit log for every PDP evaluation decision.
    Protected by PostgreSQL BEFORE UPDATE OR DELETE trigger.
    """
    __tablename__ = "access_control_audit_events"
    __table_args__ = (
        UniqueConstraint("decision_id", name="uq_ac_audit_decision_id"),
        Index("ix_ac_audit_subject_time", "subject_id", "occurred_at"),
        Index("ix_ac_audit_decision_code", "decision", "decision_code"),
    )

    decision_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), unique=True, nullable=False)
    subject_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), nullable=True, index=True)
    action: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    resource_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    resource_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), nullable=True, index=True)
    matched_policy_ids: Mapped[List[str]] = mapped_column(JSONB, default=list, nullable=False)
    decision: Mapped[str] = mapped_column(String(20), nullable=False)  # ALLOW | DENY
    decision_code: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    correlation_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    redacted_evidence: Mapped[Dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    prev_event_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    event_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)


# ==============================================================================
# 11. Separation of Duties (SoD) Conflict Matrix (Stage 4.4)
# ==============================================================================

class SoDConflictRule(AuditBaseModel):
    """
    Defines mutually incompatible permission pairs that cannot be held simultaneously
    by the same user within overlapping (or global) organizational scopes.
    """
    __tablename__ = "sod_conflict_rules"
    __table_args__ = (
        UniqueConstraint("rule_code", name="uq_sod_conflict_rules_code"),
        Index("ix_sod_rules_perm_pair", "primary_permission", "incompatible_permission"),
    )

    rule_code: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    primary_permission: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    incompatible_permission: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    scope_mode: Mapped[str] = mapped_column(String(30), default="OVERLAPPING", nullable=False)
    # OVERLAPPING (conflict when scopes overlap) | GLOBAL (conflict across any scopes)
    severity: Mapped[str] = mapped_column(String(20), default="HIGH", nullable=False)
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)


# ==============================================================================
# 12. Two-Person Approval Quorum Model (Stage 4.4)
# ==============================================================================

class ApprovalRequest(AuditBaseModel):
    """
    Two-person quorum governance record for CRITICAL operations and privileged grants.
    Enforces strict requester != recommender != approver separation.
    """
    __tablename__ = "approval_requests"
    __table_args__ = (
        Index("ix_approval_requests_status_req", "approval_status", "requester_id"),
    )

    operation_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    target_permission: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    target_resource_type: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    target_resource_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), nullable=True)
    scope_type: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    scope_unit_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizational_units.id", ondelete="RESTRICT"),
        nullable=True,
    )
    payload: Mapped[Dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)

    requester_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    recommender_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
    )
    approver_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
    )
    execution_identity_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
    )

    approval_status: Mapped[str] = mapped_column(String(30), default="PENDING_REVIEW", nullable=False, index=True)
    # Statuses: DRAFT, PENDING_REVIEW, RECOMMENDED, APPROVED, REJECTED, EXPIRED, CANCELLED, ENACTED
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    decided_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    enacted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    justification: Mapped[str] = mapped_column(Text, nullable=False)
    rejection_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    sod_validation_passed: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    sod_conflict_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


# ==============================================================================
# 13. Temporary Operational Delegation Model (Stage 4.4)
# ==============================================================================

class Delegation(AuditBaseModel):
    """
    Time-bounded, non-sub-delegable transfer of specific permissions from a substantive
    UserRoleAssignment holder to a delegatee within contained scope boundaries.
    """
    __tablename__ = "delegations"
    __table_args__ = (
        Index("ix_delegations_delegatee_active", "delegatee_id", "status", "valid_from", "valid_to"),
    )

    delegator_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    delegatee_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    source_assignment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("user_role_assignments.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    role_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("roles.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    delegated_permissions: Mapped[List[str]] = mapped_column(JSONB, nullable=False)
    scope_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    scope_unit_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizational_units.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    valid_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    valid_to: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="ACTIVE", nullable=False, index=True)
    # Statuses: ACTIVE, REVOKED, EXPIRED
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    revoked_by_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
    )
    revoked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    revocation_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Relationships
    delegator: Mapped["User"] = relationship(foreign_keys=[delegator_id], lazy="selectin")
    delegatee: Mapped["User"] = relationship(foreign_keys=[delegatee_id], lazy="selectin")
    source_assignment: Mapped["UserRoleAssignment"] = relationship(foreign_keys=[source_assignment_id], lazy="selectin")
    role: Mapped["Role"] = relationship(foreign_keys=[role_id], lazy="selectin")
    scope_unit: Mapped[Optional["OrganizationalUnit"]] = relationship(foreign_keys=[scope_unit_id], lazy="selectin")


# ==============================================================================
# 14. Periodic Access Certification Campaigns & Review Items (Stage 4.6)
# ==============================================================================

class AccessCertificationCampaign(AuditBaseModel):
    """
    Periodic access review campaign snapshotting active role assignments within a scope
    for mandatory supervisory re-certification or revocation.
    """
    __tablename__ = "access_certification_campaigns"
    __table_args__ = (
        UniqueConstraint("campaign_code", name="uq_ac_cert_campaign_code"),
    )

    campaign_code: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    scope_type: Mapped[str] = mapped_column(String(50), default="UNIVERSITY", nullable=False)
    scope_unit_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizational_units.id", ondelete="RESTRICT"),
        nullable=True,
    )
    status: Mapped[str] = mapped_column(String(30), default="ACTIVE", nullable=False, index=True)
    # Statuses: DRAFT, ACTIVE, COMPLETED, CANCELLED
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    items: Mapped[List["AccessCertificationItem"]] = relationship(
        back_populates="campaign",
        passive_deletes="all",
        lazy="selectin",
    )


class AccessCertificationItem(AuditBaseModel):
    """
    Individual UserRoleAssignment review item inside an AccessCertificationCampaign.
    """
    __tablename__ = "access_certification_items"
    __table_args__ = (
        UniqueConstraint("campaign_id", "assignment_id", name="uq_cert_campaign_assignment"),
        Index("ix_cert_items_campaign_decision", "campaign_id", "decision"),
    )

    campaign_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("access_certification_campaigns.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    assignment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("user_role_assignments.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    role_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("roles.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    reviewer_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
    )
    decision: Mapped[str] = mapped_column(String(20), default="PENDING", nullable=False, index=True)
    # Decisions: PENDING, CERTIFIED, REVOKED
    decision_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    decided_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    campaign: Mapped["AccessCertificationCampaign"] = relationship(back_populates="items")
    assignment: Mapped["UserRoleAssignment"] = relationship(foreign_keys=[assignment_id], lazy="selectin")
    user: Mapped["User"] = relationship(foreign_keys=[user_id], lazy="selectin")
    role: Mapped["Role"] = relationship(foreign_keys=[role_id], lazy="selectin")

