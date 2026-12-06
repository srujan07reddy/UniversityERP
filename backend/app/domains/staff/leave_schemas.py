import uuid
from datetime import date, datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field, model_validator

from app.schemas.response import BaseSchema


class StaffLeaveRequestCreate(BaseModel):
    leave_type: str = Field(..., min_length=2, max_length=30)
    start_date: date
    end_date: date
    reason: str = Field("", max_length=2000)
    od_reason_id: Optional[uuid.UUID] = None
    od_reason_other: bool = False

    @model_validator(mode="after")
    def validate_request(self) -> "StaffLeaveRequestCreate":
        if self.end_date < self.start_date:
            raise ValueError("end_date must be on or after start_date")
        is_on_duty = self.leave_type.strip().upper() == "ON_DUTY"
        if is_on_duty and self.od_reason_other == (self.od_reason_id is not None):
            raise ValueError("Select an approved On Duty purpose or choose Other.")
        if is_on_duty and self.od_reason_other and len(self.reason.strip()) < 3:
            raise ValueError("Provide at least three characters of details when choosing Other.")
        if not is_on_duty and len(self.reason.strip()) < 3:
            raise ValueError("reason must contain at least three characters")
        if not is_on_duty and (self.od_reason_id is not None or self.od_reason_other):
            raise ValueError("On Duty purposes can only be selected for On Duty requests.")
        return self


class StaffLeaveDecision(BaseModel):
    decision: Literal["APPROVED", "REJECTED"]
    decision_reason: Optional[str] = Field(None, max_length=2000)

    @model_validator(mode="after")
    def require_rejection_reason(self) -> "StaffLeaveDecision":
        if self.decision == "REJECTED" and not (self.decision_reason or "").strip():
            raise ValueError("A reason is required when rejecting a leave request")
        return self


class StaffLeaveApprovalResponse(BaseSchema):
    stage_role: str
    decision: str
    decision_reason: Optional[str]
    created_at: datetime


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
    od_reason_label: Optional[str] = None
    od_reason_other: bool = False
    proof_file_name: Optional[str] = None
    proof_content_type: Optional[str] = None
    proof_size_bytes: Optional[int] = None
    status: str
    requester_role: str
    current_approver_role: Optional[str]
    decision_reason: Optional[str]
    reviewed_by_id: Optional[uuid.UUID]
    reviewed_at: Optional[datetime]
    approvals: list["StaffLeaveApprovalResponse"] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime
