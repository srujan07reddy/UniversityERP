import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


# ==============================================================================
# 1. Permission DTO Schemas
# ==============================================================================

class PermissionBase(BaseModel):
    code: str = Field(
        ...,
        pattern=r"^[a-z0-9_]+:[a-z0-9_]+:[a-z0-9_]+$",
        description="Strict domain:resource:action identifier (e.g. student:profile:read)",
        json_schema_extra={"example": "student:profile:read"},
    )
    domain: str = Field(..., min_length=2, max_length=50, json_schema_extra={"example": "student"})
    resource: str = Field(..., min_length=2, max_length=50, json_schema_extra={"example": "profile"})
    action: str = Field(..., min_length=2, max_length=50, json_schema_extra={"example": "read"})
    display_name: str = Field(..., min_length=3, max_length=150, json_schema_extra={"example": "Read Student Profile"})
    description: Optional[str] = Field(None, json_schema_extra={"example": "Allows viewing student biodata and academic enrollment records."})
    risk_level: str = Field(
        default="STANDARD",
        pattern=r"^(LOW|STANDARD|SENSITIVE|CRITICAL)$",
        description="Risk classification: LOW, STANDARD, SENSITIVE, CRITICAL",
        json_schema_extra={"example": "STANDARD"},
    )

    @field_validator("code")
    @classmethod
    def validate_code_segments(cls, v: str) -> str:
        parts = v.split(":")
        if len(parts) != 3 or not all(parts):
            raise ValueError("Permission code must follow strict domain:resource:action format")
        return v.lower()


class PermissionCreate(PermissionBase):
    pass


class PermissionResponse(PermissionBase):
    id: uuid.UUID
    is_active: bool
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


# ==============================================================================
# 2. Role DTO Schemas
# ==============================================================================

class RoleCreate(BaseModel):
    code: str = Field(
        ...,
        pattern=r"^[A-Z0-9_]+$",
        min_length=3,
        max_length=100,
        description="Globally unique role code (e.g. LAB_COORDINATOR_ROLE)",
        json_schema_extra={"example": "LAB_COORDINATOR_ROLE"},
    )
    name: str = Field(..., min_length=3, max_length=150, json_schema_extra={"example": "Lab Coordinator"})
    description: Optional[str] = Field(None, json_schema_extra={"example": "Oversees department laboratory sessions and inventory."})
    permission_codes: List[str] = Field(default_factory=list, description="Initial set of permission codes to attach")


class RoleUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=3, max_length=150)
    description: Optional[str] = None
    status: Optional[str] = Field(None, pattern=r"^(DRAFT|ACTIVE|DEPRECATED|ARCHIVED)$")
    current_version: int = Field(..., description="Expected current version counter for Optimistic Concurrency Control")
    change_reason: str = Field(..., min_length=5, description="Mandatory audit explanation for role modification")


class RolePermissionUpdate(BaseModel):
    permission_codes: List[str] = Field(..., description="Complete target set of permission codes to bind to the role")
    current_version: int = Field(..., description="Expected current version counter for Optimistic Concurrency Control")
    change_reason: str = Field(..., min_length=5, description="Mandatory audit explanation for permission assignment modification")


class RoleResponse(BaseModel):
    id: uuid.UUID
    code: str
    name: str
    description: Optional[str] = None
    status: str
    is_system: bool
    version: int
    permissions: List[str] = Field(default_factory=list, description="List of active permission codes bound to the role")
    created_at: datetime
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True)


# ==============================================================================
# 3. Role Version History DTO Schemas
# ==============================================================================

class RoleVersionHistoryResponse(BaseModel):
    id: uuid.UUID
    role_id: uuid.UUID
    version: int
    name: str
    description: Optional[str] = None
    status: str
    permissions_snapshot: List[str] = Field(default_factory=list)
    change_type: str
    changed_by_id: Optional[uuid.UUID] = None
    changed_at: datetime
    change_reason: Optional[str] = None
    model_config = ConfigDict(from_attributes=True)


# ==============================================================================
# 4. User Role Assignment DTO Schemas (Stage 4.2)
# ==============================================================================

class UserRoleAssignmentCreate(BaseModel):
    user_id: uuid.UUID = Field(..., description="Target user ID to receive the role")
    role_id: uuid.UUID = Field(..., description="Role ID to assign")
    scope_type: str = Field(
        default="PERSONAL",
        pattern=r"^(UNIVERSITY|SCHOOL|DEPARTMENT|PROGRAM|BATCH|SECTION|FUNCTIONAL_UNIT|PERSONAL)$",
        description="Scope boundary type",
        json_schema_extra={"example": "DEPARTMENT"},
    )
    scope_unit_id: Optional[uuid.UUID] = Field(
        None,
        description="Target organizational unit ID bounding this role (required for SCHOOL, DEPARTMENT, FUNCTIONAL_UNIT, etc.)",
    )
    valid_from: Optional[datetime] = Field(None, description="Start date/time for role validity (defaults to now)")
    valid_to: Optional[datetime] = Field(None, description="Expiration date/time for time-bound role validity")
    assignment_reason: Optional[str] = Field(None, min_length=3, description="Institutional justification for role grant")
    replace_assignment_ids: List[uuid.UUID] = Field(
        default_factory=list,
        description="Active directory-managed assignments for this user to replace during a role update",
    )
    allow_sod_override: bool = Field(False, description="Allow an authorized administrator to override a SoD conflict")
    sod_override_reason: Optional[str] = Field(
        None,
        min_length=5,
        description="Required audit reason when overriding a Separation of Duties conflict",
    )

    @model_validator(mode="after")
    def validate_scope_and_dates(self) -> "UserRoleAssignmentCreate":
        if self.scope_type in ("UNIVERSITY", "PERSONAL"):
            if self.scope_unit_id is not None:
                raise ValueError(f"scope_unit_id must be None when scope_type is {self.scope_type}")
        else:
            if self.scope_unit_id is None:
                raise ValueError(f"scope_unit_id is required when scope_type is {self.scope_type}")

        if self.valid_from and self.valid_to:
            if self.valid_to <= self.valid_from:
                raise ValueError("valid_to must be chronologically after valid_from")
        if self.allow_sod_override and not (self.sod_override_reason or "").strip():
            raise ValueError("sod_override_reason is required when allow_sod_override is true")
        return self


class UserRoleAssignmentRevoke(BaseModel):
    revocation_reason: str = Field(..., min_length=5, description="Mandatory audit explanation for role revocation")


class UserRoleAssignmentResponse(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    role_id: uuid.UUID
    role_code: Optional[str] = None
    role_name: Optional[str] = None
    scope_type: str
    scope_unit_id: Optional[uuid.UUID] = None
    scope_unit_code: Optional[str] = None
    scope_unit_name: Optional[str] = None
    valid_from: datetime
    valid_to: Optional[datetime] = None
    status: str
    assigned_by_id: uuid.UUID
    approved_by_id: Optional[uuid.UUID] = None
    revoked_at: Optional[datetime] = None
    revocation_reason: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True)


# ==============================================================================
# 5. Scope Resolution & Verification DTO Schemas
# ==============================================================================

class ScopeCheckRequest(BaseModel):
    user_id: uuid.UUID = Field(..., description="User ID attempting the operation")
    permission_code: str = Field(
        ...,
        pattern=r"^[a-z0-9_]+:[a-z0-9_]+:[a-z0-9_]+$",
        description="Permission required for the operation (domain:resource:action)",
        json_schema_extra={"example": "academic:attendance:mark"},
    )
    target_unit_id: Optional[uuid.UUID] = Field(
        None,
        description="Target organizational unit where the resource resides",
    )
    target_user_id: Optional[uuid.UUID] = Field(
        None,
        description="Target user ID if the operation targets an individual identity (for PERSONAL scope)",
    )


class ScopeCheckResponse(BaseModel):
    allowed: bool
    reason: str
    matched_assignment_id: Optional[uuid.UUID] = None
    effective_scope: Optional[str] = None


class EffectiveScopeItem(BaseModel):
    assignment_id: uuid.UUID
    role_code: str
    scope_type: str
    scope_unit_id: Optional[uuid.UUID] = None
    scope_unit_code: Optional[str] = None
    scope_unit_name: Optional[str] = None
    valid_to: Optional[datetime] = None


class EffectivePermissionItem(BaseModel):
    permission_code: str
    domain: str
    resource: str
    action: str
    risk_level: str
    scopes: List[EffectiveScopeItem] = Field(default_factory=list)


class UserEffectiveScopesResponse(BaseModel):
    user_id: uuid.UUID
    effective_permissions: List[EffectivePermissionItem] = Field(default_factory=list)


# ==============================================================================
# 6. Contextual ABAC Policy & PAP Governance DTO Schemas (Stage 4.3)
# ==============================================================================

class PolicyCreate(BaseModel):
    code: str = Field(..., pattern=r"^[A-Z0-9_]+$", min_length=3, max_length=100)
    name: str = Field(..., min_length=3, max_length=150)
    description: Optional[str] = None
    target_action: str = Field(..., pattern=r"^[a-z0-9_]+:[a-z0-9_]+:[a-z0-9_]+$")
    target_resource_type: str = Field(..., min_length=2, max_length=50)
    effect: str = Field(default="PERMIT", pattern=r"^(PERMIT|DENY)$")
    dsl_version: str = Field(default="1.0", pattern=r"^1\.[0-9]+$")
    conditions: Dict[str, Any] = Field(..., description="PolicyDSLSchema JSON structure")
    is_critical: bool = False


class PolicyUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=3, max_length=150)
    description: Optional[str] = None
    effect: Optional[str] = Field(None, pattern=r"^(PERMIT|DENY)$")
    dsl_version: Optional[str] = Field(None, pattern=r"^1\.[0-9]+$")
    conditions: Optional[Dict[str, Any]] = None
    is_critical: Optional[bool] = None
    current_version: int = Field(..., description="Expected current version for OCC")
    change_reason: str = Field(..., min_length=5)


class PolicyApproveRequest(BaseModel):
    approval_notes: str = Field(..., min_length=5)
    ticket_reference: Optional[str] = None


class PolicyActivateRequest(BaseModel):
    activation_reason: str = Field(..., min_length=5)


class PolicyDeactivateRequest(BaseModel):
    deactivation_reason: str = Field(..., min_length=5)


class PolicyRollbackRequest(BaseModel):
    target_version: int = Field(..., ge=1)
    rollback_reason: str = Field(..., min_length=5)


class PolicyResponse(BaseModel):
    id: uuid.UUID
    code: str
    name: str
    description: Optional[str] = None
    target_action: str
    target_resource_type: str
    effect: str
    dsl_version: str
    conditions: Dict[str, Any]
    content_hash: str
    status: str
    is_critical: bool
    version: int
    created_by_id: uuid.UUID
    updated_by_id: uuid.UUID
    approved_by_id: Optional[uuid.UUID] = None
    approved_version: Optional[int] = None
    approved_content_hash: Optional[str] = None
    approval_evidence: Optional[Dict[str, Any]] = None
    activated_by_id: Optional[uuid.UUID] = None
    activated_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True)


class PolicyVersionHistoryResponse(BaseModel):
    id: uuid.UUID
    policy_id: uuid.UUID
    version: int
    code: str
    name: str
    description: Optional[str] = None
    target_action: str
    target_resource_type: str
    effect: str
    dsl_version: str
    conditions: Dict[str, Any]
    content_hash: str
    status: str
    is_critical: bool
    change_type: str
    changed_by_id: uuid.UUID
    changed_at: datetime
    change_reason: Optional[str] = None
    approval_evidence: Optional[Dict[str, Any]] = None
    model_config = ConfigDict(from_attributes=True)


# ==============================================================================
# 7. Network Zones & PDP Evaluation DTO Schemas (Stage 4.3)
# ==============================================================================

class NetworkZoneCreate(BaseModel):
    zone_code: str = Field(..., pattern=r"^[A-Z0-9_]+$", min_length=3, max_length=100)
    name: str = Field(..., min_length=3, max_length=150)
    description: Optional[str] = None
    cidr_blocks: List[str] = Field(..., min_length=1, max_length=50)
    is_campus: bool = True
    verification_status: str = Field(default="PLACEHOLDER", pattern=r"^(PLACEHOLDER|PENDING_VERIFICATION)$")


class NetworkZoneVerifyRequest(BaseModel):
    verification_notes: str = Field(..., min_length=5)


class NetworkZoneResponse(BaseModel):
    id: uuid.UUID
    zone_code: str
    name: str
    description: Optional[str] = None
    cidr_blocks: List[str]
    is_campus: bool
    verification_status: str
    approved_by_id: Optional[uuid.UUID] = None
    effective_date: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True)


class AuthorizationEvaluationRequest(BaseModel):
    subject_id: uuid.UUID
    action: str = Field(..., pattern=r"^[a-z0-9_]+:[a-z0-9_]+:[a-z0-9_]+$")
    resource_type: str = Field(..., min_length=2, max_length=50)
    resource_id: Optional[uuid.UUID] = None
    target_unit_id: Optional[uuid.UUID] = None
    target_user_id: Optional[uuid.UUID] = None
    expected_university_id: Optional[uuid.UUID] = None
    client_metadata: Dict[str, Any] = Field(default_factory=dict)


class AuthorizationEvaluationResponse(BaseModel):
    decision_id: uuid.UUID
    allowed: bool
    decision: str  # ALLOW | DENY
    decision_code: str
    reason: str
    matched_policy_ids: List[str] = Field(default_factory=list)
    used_cache: bool = False
    used_db_fallback: bool = False


class AuthorizationAuditEventResponse(BaseModel):
    id: uuid.UUID
    decision_id: uuid.UUID
    subject_id: Optional[uuid.UUID] = None
    action: str
    resource_type: str
    resource_id: Optional[uuid.UUID] = None
    matched_policy_ids: List[str] = Field(default_factory=list)
    decision: str
    decision_code: str
    correlation_id: str
    reason: str
    redacted_evidence: Dict[str, Any] = Field(default_factory=dict)
    occurred_at: datetime
    prev_event_hash: Optional[str] = None
    event_hash: Optional[str] = None
    model_config = ConfigDict(from_attributes=True)


# ==============================================================================
# 8. Separation of Duties, Two-Person Approvals & Delegations DTOs (Stage 4.4)
# ==============================================================================

class SoDConflictRuleCreate(BaseModel):
    rule_code: str = Field(..., pattern=r"^[A-Z0-9_]+$", min_length=3, max_length=100)
    name: str = Field(..., min_length=3, max_length=150)
    primary_permission: str = Field(..., pattern=r"^[a-z0-9_]+:[a-z0-9_]+:[a-z0-9_]+$")
    incompatible_permission: str = Field(..., pattern=r"^[a-z0-9_]+:[a-z0-9_]+:[a-z0-9_]+$")
    scope_mode: str = Field(default="OVERLAPPING", pattern=r"^(OVERLAPPING|GLOBAL)$")
    severity: str = Field(default="HIGH", pattern=r"^(HIGH|CRITICAL)$")
    rationale: str = Field(..., min_length=5)


class SoDConflictRuleResponse(BaseModel):
    id: uuid.UUID
    rule_code: str
    name: str
    primary_permission: str
    incompatible_permission: str
    scope_mode: str
    severity: str
    rationale: str
    is_active: bool
    created_at: datetime
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True)


class SoDCheckRequest(BaseModel):
    user_id: uuid.UUID
    candidate_permissions: List[str] = Field(..., min_length=1)
    scope_type: str = Field(default="PERSONAL")
    scope_unit_id: Optional[uuid.UUID] = None


class SoDCheckResponse(BaseModel):
    passed: bool
    conflicts: List[str] = Field(default_factory=list)


class ApprovalRequestCreate(BaseModel):
    operation_type: str = Field(..., min_length=3, max_length=50)
    target_permission: str = Field(..., pattern=r"^[a-z0-9_]+:[a-z0-9_]+:[a-z0-9_]+$")
    target_resource_type: Optional[str] = None
    target_resource_id: Optional[uuid.UUID] = None
    scope_type: Optional[str] = None
    scope_unit_id: Optional[uuid.UUID] = None
    payload: Dict[str, Any] = Field(default_factory=dict)
    justification: str = Field(..., min_length=5)
    expires_at: Optional[datetime] = None


class ApprovalActionRequest(BaseModel):
    notes: str = Field(..., min_length=5)


class ApprovalRequestResponse(BaseModel):
    id: uuid.UUID
    operation_type: str
    target_permission: str
    target_resource_type: Optional[str] = None
    target_resource_id: Optional[uuid.UUID] = None
    scope_type: Optional[str] = None
    scope_unit_id: Optional[uuid.UUID] = None
    payload: Dict[str, Any] = Field(default_factory=dict)
    requester_id: uuid.UUID
    recommender_id: Optional[uuid.UUID] = None
    approver_id: Optional[uuid.UUID] = None
    execution_identity_id: Optional[uuid.UUID] = None
    approval_status: str
    requested_at: datetime
    expires_at: Optional[datetime] = None
    decided_at: Optional[datetime] = None
    enacted_at: Optional[datetime] = None
    justification: str
    rejection_reason: Optional[str] = None
    sod_validation_passed: bool
    sod_conflict_notes: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True)


class DelegationCreate(BaseModel):
    delegatee_id: uuid.UUID
    source_assignment_id: uuid.UUID
    delegated_permissions: List[str] = Field(..., min_length=1)
    scope_type: str = Field(
        ...,
        pattern=r"^(UNIVERSITY|SCHOOL|DEPARTMENT|PROGRAM|BATCH|SECTION|FUNCTIONAL_UNIT|PERSONAL)$",
    )
    scope_unit_id: Optional[uuid.UUID] = None
    valid_from: Optional[datetime] = None
    valid_to: datetime
    reason: str = Field(..., min_length=5)
    source_delegation_id: Optional[uuid.UUID] = Field(
        None, description="If provided, triggers explicit anti-sub-delegation guard"
    )

    @model_validator(mode="after")
    def validate_dates_and_scope(self) -> "DelegationCreate":
        if self.scope_type in ("UNIVERSITY", "PERSONAL"):
            if self.scope_unit_id is not None:
                raise ValueError(f"scope_unit_id must be None when scope_type is {self.scope_type}")
        else:
            if self.scope_unit_id is None:
                raise ValueError(f"scope_unit_id is required when scope_type is {self.scope_type}")
        if self.valid_from and self.valid_to <= self.valid_from:
            raise ValueError("valid_to must be strictly after valid_from")
        return self


class DelegationRevokeRequest(BaseModel):
    revocation_reason: str = Field(..., min_length=5)


class DelegationResponse(BaseModel):
    id: uuid.UUID
    delegator_id: uuid.UUID
    delegatee_id: uuid.UUID
    source_assignment_id: uuid.UUID
    role_id: uuid.UUID
    role_code: Optional[str] = None
    delegated_permissions: List[str]
    scope_type: str
    scope_unit_id: Optional[uuid.UUID] = None
    scope_unit_code: Optional[str] = None
    valid_from: datetime
    valid_to: datetime
    status: str
    reason: str
    revoked_by_id: Optional[uuid.UUID] = None
    revoked_at: Optional[datetime] = None
    revocation_reason: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True)


# ==============================================================================
# 9. Periodic Access Certification & Tamper-Evident Audit DTOs (Stage 4.6)
# ==============================================================================

class CertificationCampaignCreate(BaseModel):
    campaign_code: str = Field(..., pattern=r"^[A-Z0-9_]+$", min_length=3, max_length=100)
    title: str = Field(..., min_length=3, max_length=200)
    description: Optional[str] = None
    scope_type: str = Field(default="UNIVERSITY", pattern=r"^(UNIVERSITY|SCHOOL|DEPARTMENT|FUNCTIONAL_UNIT)$")
    scope_unit_id: Optional[uuid.UUID] = None
    due_at: datetime

    @model_validator(mode="after")
    def validate_scope(self) -> "CertificationCampaignCreate":
        if self.scope_type == "UNIVERSITY" and self.scope_unit_id is not None:
            raise ValueError("scope_unit_id must be None for UNIVERSITY certification campaign")
        if self.scope_type != "UNIVERSITY" and self.scope_unit_id is None:
            raise ValueError(f"scope_unit_id is required for {self.scope_type} certification campaign")
        return self


class CertificationDecisionRequest(BaseModel):
    decision: str = Field(..., pattern=r"^(CERTIFIED|REVOKED)$")
    decision_notes: str = Field(..., min_length=5)


class CertificationItemResponse(BaseModel):
    id: uuid.UUID
    campaign_id: uuid.UUID
    assignment_id: uuid.UUID
    user_id: uuid.UUID
    role_id: uuid.UUID
    reviewer_id: Optional[uuid.UUID] = None
    decision: str
    decision_notes: Optional[str] = None
    decided_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True)


class CertificationCampaignResponse(BaseModel):
    id: uuid.UUID
    campaign_code: str
    title: str
    description: Optional[str] = None
    scope_type: str
    scope_unit_id: Optional[uuid.UUID] = None
    status: str
    due_at: datetime
    created_by_id: uuid.UUID
    completed_at: Optional[datetime] = None
    items_count: int = 0
    pending_count: int = 0
    certified_count: int = 0
    revoked_count: int = 0
    created_at: datetime
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True)


class AuditChainVerificationResponse(BaseModel):
    total_checked: int
    verified_count: int
    chain_intact: bool
    broken_decision_ids: List[uuid.UUID] = Field(default_factory=list)

