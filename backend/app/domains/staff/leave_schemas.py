import uuid
from datetime import date, datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field, model_validator

from app.schemas.response import BaseSchema


class StaffLeaveRequestCreate(BaseModel):
    leave_type: str = Field(..., min_length=2, max_length=30)
    start_date: date
    end_date: date
    reason: str = Field(..., min_length=3, max_length=2000)

    @model_validator(mode="after")
    def validate_request(self) -> "StaffLeaveRequestCreate":
        if self.end_date < self.start_date:
            raise ValueError("end_date must be on or after start_date")
        if not self.reason.strip():
            raise ValueError("reason cannot be blank")
        return self


class StaffLeaveDecision(BaseModel):
    decision: Literal["APPROVED", "REJECTED"]
    decision_reason: Optional[str] = Field(None, max_length=2000)

    @model_validator(mode="after")
    def require_rejection_reason(self) -> "StaffLeaveDecision":
        if self.decision == "REJECTED" and not (self.decision_reason or "").strip():
            raise ValueError("A reason is required when rejecting a leave request")
        return self


class StaffLeaveRequestResponse(BaseSchema):
    id: uuid.UUID
    staff_id: uuid.UUID
    staff_code: str
    staff_name: str
    department_id: uuid.UUID
    school_id: Optional[uuid.UUID]
    leave_type: str
    start_date: date
    end_date: date
    reason: str
    status: str
    decision_reason: Optional[str]
    reviewed_by_id: Optional[uuid.UUID]
    reviewed_at: Optional[datetime]
    created_at: datetime
    updated_at: datetime
