import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field


class AuditLogCreate(BaseModel):
    module: str = Field(..., min_length=2, max_length=50)
    action: str = Field(..., min_length=2, max_length=100)
    entity_type: str = Field(..., min_length=2, max_length=80)
    entity_id: Optional[uuid.UUID] = None
    actor_id: Optional[uuid.UUID] = None
    org_unit_id: Optional[uuid.UUID] = None
    correlation_id: Optional[str] = None
    severity: str = Field(default="INFO", pattern=r"^(INFO|WARNING|CRITICAL)$")
    summary: str = Field(..., min_length=3)
    metadata_json: Dict[str, Any] = Field(default_factory=dict)


class AuditLogResponse(BaseModel):
    id: uuid.UUID
    event_id: uuid.UUID
    module: str
    action: str
    entity_type: str
    entity_id: Optional[uuid.UUID] = None
    actor_id: Optional[uuid.UUID] = None
    org_unit_id: Optional[uuid.UUID] = None
    correlation_id: str
    severity: str
    summary: str
    metadata_json: Dict[str, Any] = Field(default_factory=dict)
    occurred_at: datetime
    prev_event_hash: str
    event_hash: str
    model_config = ConfigDict(from_attributes=True)


class AuditChainVerifyResponse(BaseModel):
    total_checked: int
    verified_count: int
    chain_intact: bool
    broken_event_ids: List[uuid.UUID] = Field(default_factory=list)
