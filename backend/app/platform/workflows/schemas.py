import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field


class ParallelBranchConfig(BaseModel):
    branch_code: str = Field(..., min_length=2, max_length=80)
    name: str = Field(..., min_length=2, max_length=150)
    required_role_code: Optional[str] = None
    required_permission: Optional[str] = None
    is_mandatory: bool = True
    sla_hours: Optional[int] = Field(None, ge=1)
    warning_hours: Optional[int] = Field(None, ge=1)


class RoutingConditionConfig(BaseModel):
    field: str = Field(..., min_length=1)
    operator: str = Field(..., pattern=r"^(EQUALS|NOT_EQUALS|GREATER_THAN|GREATER_THAN_OR_EQUAL|LESS_THAN|IN|NOT_IN|EXISTS)$")
    value: Any = None


class WorkflowStageCreate(BaseModel):
    stage_code: str = Field(..., pattern=r"^[A-Z0-9_]+$", min_length=2, max_length=80)
    name: str = Field(..., min_length=2, max_length=150)
    stage_order: int = Field(..., ge=1)
    stage_type: str = Field(default="SEQUENTIAL", pattern=r"^(SEQUENTIAL|PARALLEL_GATEWAY|EXECUTION)$")
    approval_policy: str = Field(default="ANY_ONE", pattern=r"^(ALL|ANY_ONE|QUORUM|NONE)$")
    quorum_count: Optional[int] = Field(None, ge=1)
    required_role_code: Optional[str] = None
    required_permission: Optional[str] = None
    parallel_branches: List[ParallelBranchConfig] = Field(default_factory=list)
    routing_condition: Optional[RoutingConditionConfig] = None
    sla_hours: Optional[int] = Field(None, ge=1)
    warning_hours: Optional[int] = Field(None, ge=1)
    escalation_role_code: Optional[str] = None
    is_mandatory: bool = True


class WorkflowStageResponse(BaseModel):
    id: uuid.UUID
    stage_code: str
    name: str
    stage_order: int
    stage_type: str
    approval_policy: str
    quorum_count: Optional[int] = None
    required_role_code: Optional[str] = None
    required_permission: Optional[str] = None
    parallel_branches: List[Dict[str, Any]] = Field(default_factory=list)
    routing_condition: Optional[Dict[str, Any]] = None
    sla_hours: Optional[int] = None
    warning_hours: Optional[int] = None
    escalation_role_code: Optional[str] = None
    is_mandatory: bool
    model_config = ConfigDict(from_attributes=True)


class WorkflowDefinitionCreate(BaseModel):
    code: str = Field(..., pattern=r"^[A-Z0-9_]+$", min_length=3, max_length=100)
    name: str = Field(..., min_length=3, max_length=150)
    module: str = Field(..., min_length=2, max_length=50)
    operation_type: str = Field(..., min_length=2, max_length=80)
    description: Optional[str] = None
    trigger_type: str = Field(default="MANUAL", pattern=r"^(MANUAL|EVENT|SCHEDULED)$")
    is_sensitive: bool = False
    allow_cancellation: bool = True
    allow_reopening: bool = False
    prevent_self_approval: bool = True
    stages: List[WorkflowStageCreate] = Field(..., min_length=1)


class WorkflowVersionCreate(BaseModel):
    allow_cancellation: bool = True
    allow_reopening: bool = False
    prevent_self_approval: bool = True
    stages: List[WorkflowStageCreate] = Field(..., min_length=1)


class WorkflowVersionResponse(BaseModel):
    id: uuid.UUID
    definition_id: uuid.UUID
    version: int
    status: str
    is_immutable: bool
    allow_cancellation: bool
    allow_reopening: bool
    prevent_self_approval: bool
    published_at: Optional[datetime] = None
    activated_at: Optional[datetime] = None
    stages: List[WorkflowStageResponse] = Field(default_factory=list)
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class WorkflowDefinitionResponse(BaseModel):
    id: uuid.UUID
    code: str
    name: str
    module: str
    operation_type: str
    description: Optional[str] = None
    trigger_type: str
    is_sensitive: bool
    is_active: bool
    versions: List[WorkflowVersionResponse] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True)


class WorkflowInstanceCreate(BaseModel):
    definition_code: str
    entity_type: str = Field(..., min_length=2, max_length=80)
    entity_id: uuid.UUID
    org_unit_id: Optional[uuid.UUID] = None
    context_data: Dict[str, Any] = Field(default_factory=dict)
    auto_submit: bool = False
    idempotency_key: Optional[str] = Field(None, max_length=150)


class WorkflowResubmitRequest(BaseModel):
    context_data: Optional[Dict[str, Any]] = None
    remarks: Optional[str] = None


class WorkflowReasonRequest(BaseModel):
    reason: str = Field(..., min_length=5)


class WorkflowTaskActionRequest(BaseModel):
    remarks: Optional[str] = None
    current_version: Optional[int] = None
    idempotency_key: Optional[str] = Field(None, max_length=150)


class WorkflowForwardRequest(BaseModel):
    target_user_id: Optional[uuid.UUID] = None
    target_role_code: Optional[str] = None
    remarks: str = Field(..., min_length=3)
    current_version: Optional[int] = None


class WorkflowTaskResponse(BaseModel):
    id: uuid.UUID
    instance_id: uuid.UUID
    stage_code: str
    stage_name: str
    branch_code: Optional[str] = None
    parallel_group_id: Optional[uuid.UUID] = None
    is_mandatory: bool
    status: str
    assigned_user_id: Optional[uuid.UUID] = None
    assigned_role_code: Optional[str] = None
    required_permission: Optional[str] = None
    scope_unit_id: Optional[uuid.UUID] = None
    due_at: Optional[datetime] = None
    warning_at: Optional[datetime] = None
    sla_paused: bool
    escalation_level: int
    escalated_at: Optional[datetime] = None
    delegation_id: Optional[uuid.UUID] = None
    version: int
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class WorkflowActionResponse(BaseModel):
    id: uuid.UUID
    instance_id: uuid.UUID
    task_id: Optional[uuid.UUID] = None
    actor_id: uuid.UUID
    acting_role_code: Optional[str] = None
    delegation_id: Optional[uuid.UUID] = None
    action: str
    decision: Optional[str] = None
    remarks: Optional[str] = None
    acted_at: datetime
    model_config = ConfigDict(from_attributes=True)


class WorkflowInstanceResponse(BaseModel):
    id: uuid.UUID
    instance_code: str
    definition_id: uuid.UUID
    version_id: uuid.UUID
    module: str
    operation_type: str
    entity_type: str
    entity_id: uuid.UUID
    org_unit_id: Optional[uuid.UUID] = None
    initiator_id: uuid.UUID
    status: str
    current_stage_code: Optional[str] = None
    context_data: Dict[str, Any] = Field(default_factory=dict)
    version: int
    submitted_at: Optional[datetime] = None
    approved_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    closed_at: Optional[datetime] = None
    suspended_reason: Optional[str] = None
    cancellation_reason: Optional[str] = None
    reopened_count: int
    tasks: List[WorkflowTaskResponse] = Field(default_factory=list)
    actions: List[WorkflowActionResponse] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True)


class WorkflowAnalyticsResponse(BaseModel):
    total_instances: int
    active_instances: int
    approved_instances: int
    completed_instances: int
    rejected_instances: int
    pending_tasks: int
    overdue_tasks: int
    escalated_tasks: int
