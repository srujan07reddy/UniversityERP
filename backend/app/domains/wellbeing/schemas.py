import uuid
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, ConfigDict, Field


class CounsellingCaseCreate(BaseModel):
    case_code: str = Field(..., pattern=r"^[A-Z0-9_-]+$", min_length=3, max_length=60)
    student_id: uuid.UUID
    risk_level: str = Field(default="MODERATE", pattern=r"^(LOW|MODERATE|HIGH)$")


class CounsellingCaseResponse(BaseModel):
    id: uuid.UUID
    case_code: str
    student_id: uuid.UUID
    counselor_user_id: uuid.UUID
    risk_level: str
    status: str
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class CounsellingSessionCreate(BaseModel):
    clinical_notes: str = Field(..., min_length=5)
    follow_up_plan: Optional[str] = None


class CounsellingSessionResponse(BaseModel):
    id: uuid.UUID
    case_id: uuid.UUID
    recorded_by_user_id: uuid.UUID
    session_at: datetime
    clinical_notes: str
    follow_up_plan: Optional[str] = None
    model_config = ConfigDict(from_attributes=True)
