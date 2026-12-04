import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field


class NotificationTemplateCreate(BaseModel):
    code: str = Field(..., pattern=r"^[A-Z0-9_]+$", min_length=3, max_length=100)
    name: str = Field(..., min_length=3, max_length=150)
    channel: str = Field(default="IN_APP", pattern=r"^(IN_APP|EMAIL|PUSH|SMS)$")
    subject_template: str = Field(..., min_length=3, max_length=200)
    body_template: str = Field(..., min_length=3)
    is_sensitive: bool = False


class NotificationTemplateResponse(BaseModel):
    id: uuid.UUID
    code: str
    name: str
    channel: str
    subject_template: str
    body_template: str
    is_sensitive: bool
    is_active: bool
    created_at: datetime
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True)


class NotificationDispatchRequest(BaseModel):
    recipient_id: uuid.UUID
    channel: str = Field(default="IN_APP", pattern=r"^(IN_APP|EMAIL|PUSH|SMS)$")
    category: str = Field(default="WORKFLOW", min_length=2, max_length=50)
    title: str = Field(..., min_length=2, max_length=200)
    message: str = Field(..., min_length=2)
    entity_type: Optional[str] = None
    entity_id: Optional[uuid.UUID] = None
    idempotency_key: Optional[str] = Field(None, max_length=150)
    is_sensitive: bool = False
    metadata_json: Dict[str, Any] = Field(default_factory=dict)


class NotificationDeliveryLogResponse(BaseModel):
    id: uuid.UUID
    channel: str
    attempt_number: int
    status: str
    provider_response: Optional[str] = None
    attempted_at: datetime
    model_config = ConfigDict(from_attributes=True)


class NotificationResponse(BaseModel):
    id: uuid.UUID
    recipient_id: uuid.UUID
    channel: str
    category: str
    title: str
    message: str
    entity_type: Optional[str] = None
    entity_id: Optional[uuid.UUID] = None
    status: str
    is_read: bool
    read_at: Optional[datetime] = None
    idempotency_key: Optional[str] = None
    retry_count: int
    error_message: Optional[str] = None
    metadata_json: Dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    delivery_logs: List[NotificationDeliveryLogResponse] = Field(default_factory=list)
    model_config = ConfigDict(from_attributes=True)
