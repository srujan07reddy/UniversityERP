import uuid
from datetime import date, datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, Field, model_validator

from app.schemas.response import BaseSchema


class StudentOnDutyRequestCreate(BaseModel):
    start_date: date
    end_date: date
    reason: str = Field("", max_length=2000)
    od_reason_id: Optional[uuid.UUID] = None
    od_reason_other: bool = False

    @model_validator(mode="after")
    def validate_request(self) -> "StudentOnDutyRequestCreate":
        if self.end_date < self.start_date:
            raise ValueError("end_date must be on or after start_date")
        if self.od_reason_other == (self.od_reason_id is not None):
            raise ValueError("Select an approved On Duty purpose or choose Other.")
        if self.od_reason_other and len(self.reason.strip()) < 3:
            raise ValueError("Provide at least three characters of details when choosing Other.")
        return self


class StudentOnDutyDecision(BaseModel):
    decision: Literal["APPROVED", "REJECTED", "FORWARD_TO_DEAN"]
    remarks: Optional[str] = Field(None, max_length=2000)

    @model_validator(mode="after")
    def require_rejection_reason(self) -> "StudentOnDutyDecision":
        if self.decision == "REJECTED" and not (self.remarks or "").strip():
            raise ValueError("A reason is required when rejecting an On Duty request")
        return self


class StudentOnDutyActionResponse(BaseSchema):
    stage: str
    decision: str
    remarks: Optional[str]
    created_at: datetime


class StudentOnDutyRequestResponse(BaseSchema):
    id: uuid.UUID
    student_id: uuid.UUID
    admission_number: str
    student_name: str
    section_id: uuid.UUID
    section_name: str
    department_id: uuid.UUID
    school_id: Optional[uuid.UUID]
    start_date: date
    end_date: date
    reason: str
    od_reason_label: Optional[str] = None
    od_reason_other: bool = False
    proof_file_name: Optional[str] = None
    proof_content_type: Optional[str] = None
    proof_size_bytes: Optional[int] = None
    status: str
    current_stage: Optional[str]
    actions: List[StudentOnDutyActionResponse] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class ClassCoordinatorAssignmentInput(BaseModel):
    staff_id: uuid.UUID


class ClassSectionCreate(BaseModel):
    batch_id: uuid.UUID
    section_name: str = Field(..., min_length=1, max_length=50)
    capacity: int = Field(default=60, ge=1, le=200)

    @model_validator(mode="after")
    def validate_section_name(self) -> "ClassSectionCreate":
        if not self.section_name.strip():
            raise ValueError("section_name cannot be blank")
        self.section_name = self.section_name.strip()
        return self


class ClassSectionUpdate(BaseModel):
    section_name: Optional[str] = Field(None, min_length=1, max_length=50)
    capacity: Optional[int] = Field(None, ge=1, le=200)

    @model_validator(mode="after")
    def validate_changes(self) -> "ClassSectionUpdate":
        if self.section_name is None and self.capacity is None:
            raise ValueError("Provide a class name or capacity to update.")
        if self.section_name is not None:
            self.section_name = self.section_name.strip()
            if not self.section_name:
                raise ValueError("section_name cannot be blank")
        return self


class ClassCoordinatorBatchResponse(BaseSchema):
    batch_id: uuid.UUID
    batch_name: str
    program_id: uuid.UUID
    program_name: str
    department_name: str
    academic_year_id: Optional[uuid.UUID]
    current_semester_number: int
    total_semesters: int


class ClassCoordinatorSectionResponse(BaseSchema):
    section_id: uuid.UUID
    batch_id: uuid.UUID
    department_id: uuid.UUID
    section_name: str
    capacity: int
    batch_name: str
    program_name: str
    department_name: str
    coordinator_staff_id: Optional[uuid.UUID]
    coordinator_staff_code: Optional[str]
    coordinator_name: Optional[str]


class ClassCoordinatorCandidateResponse(BaseSchema):
    staff_id: uuid.UUID
    staff_code: str
    name: str
    designation: str
    department_id: uuid.UUID
    assigned_section_id: Optional[uuid.UUID]


class ClassCoordinatorDirectoryResponse(BaseSchema):
    sections: List[ClassCoordinatorSectionResponse]
    batches: List[ClassCoordinatorBatchResponse]
    faculty: List[ClassCoordinatorCandidateResponse]


class ClassCoordinatorRosterStudentResponse(BaseSchema):
    student_id: uuid.UUID
    admission_number: str
    register_number: Optional[str]
    roll_number: Optional[str]
    first_name: str
    middle_name: Optional[str]
    last_name: str
    current_semester: int
    student_status: str


class ClassCoordinatorRosterResponse(BaseSchema):
    section: Optional[ClassCoordinatorSectionResponse]
    students: List[ClassCoordinatorRosterStudentResponse]
    total: int
    page: int
    page_size: int


class OnDutyReasonCreate(BaseModel):
    school_id: uuid.UUID
    label: str = Field(..., min_length=2, max_length=120)

    @model_validator(mode="after")
    def validate_label(self) -> "OnDutyReasonCreate":
        self.label = self.label.strip()
        if len(self.label) < 2:
            raise ValueError("The purpose label must contain at least two characters.")
        if self.label.casefold() == "other":
            raise ValueError("Other is a built-in purpose and cannot be configured.")
        return self


class OnDutyReasonResponse(BaseSchema):
    id: uuid.UUID
    school_id: uuid.UUID
    label: str
    is_active: bool


class OnDutyReasonSchoolResponse(BaseSchema):
    school_id: uuid.UUID
    school_name: str


class OnDutyReasonAdminDirectoryResponse(BaseSchema):
    schools: List[OnDutyReasonSchoolResponse]
    reasons: List[OnDutyReasonResponse]
