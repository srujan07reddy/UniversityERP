import uuid
from datetime import date, datetime, time
from typing import Optional
from pydantic import BaseModel, ConfigDict, Field, model_validator


class ExamScheduleCreate(BaseModel):
    exam_code: str = Field(..., pattern=r"^[A-Z0-9_-]+$", min_length=3, max_length=80)
    semester_id: uuid.UUID
    course_offering_id: uuid.UUID
    exam_type: str = Field(default="END_SEMESTER", pattern=r"^(INTERNAL|END_SEMESTER|PRACTICAL|ARREAR)$")
    exam_date: date
    start_time: time
    end_time: time
    hall_code: str = Field(..., min_length=2, max_length=60)
    max_marks: int = Field(default=100, ge=1, le=500)
    passing_marks: int = Field(default=40, ge=0)

    @model_validator(mode="after")
    def validate_schedule(self) -> "ExamScheduleCreate":
        if self.end_time <= self.start_time:
            raise ValueError("end_time must be after start_time")
        if self.passing_marks > self.max_marks:
            raise ValueError("passing_marks cannot exceed max_marks")
        return self


class ExamScheduleResponse(BaseModel):
    id: uuid.UUID
    exam_code: str
    semester_id: uuid.UUID
    course_offering_id: uuid.UUID
    department_id: uuid.UUID
    exam_type: str
    exam_date: date
    start_time: time
    end_time: time
    hall_code: str
    max_marks: int
    passing_marks: int
    status: str
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class ExamRegistrationCreate(BaseModel):
    student_id: uuid.UUID
    bypass_eligibility_check: bool = False


class ExamRegistrationResponse(BaseModel):
    id: uuid.UUID
    exam_schedule_id: uuid.UUID
    student_id: uuid.UUID
    hall_ticket_number: str
    attendance_eligible: bool
    fee_cleared: bool
    registration_status: str
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class ExamMarkEnterRequest(BaseModel):
    registration_id: uuid.UUID
    marks_obtained: float = Field(..., ge=0)
    is_absent: bool = False


class ExamMarkResponse(BaseModel):
    id: uuid.UUID
    registration_id: uuid.UUID
    exam_schedule_id: uuid.UUID
    student_id: uuid.UUID
    marks_obtained: float
    is_absent: bool
    grade_letter: Optional[str] = None
    grade_points: Optional[float] = None
    status: str
    entered_by_id: uuid.UUID
    verified_by_id: Optional[uuid.UUID] = None
    verified_at: Optional[datetime] = None
    published_by_id: Optional[uuid.UUID] = None
    published_at: Optional[datetime] = None
    model_config = ConfigDict(from_attributes=True)
