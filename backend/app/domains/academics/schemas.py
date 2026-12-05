import uuid
from datetime import datetime, time
from typing import List, Optional
from pydantic import BaseModel, ConfigDict, Field, model_validator


class TimetableSlotCreate(BaseModel):
    course_offering_id: uuid.UUID
    day_of_week: str = Field(..., pattern=r"^(MON|TUE|WED|THU|FRI|SAT|SUN)$")
    start_time: time
    end_time: time
    room_code: str = Field(..., min_length=2, max_length=60)
    slot_type: str = Field(default="LECTURE", pattern=r"^(LECTURE|LAB|TUTORIAL)$")

    @model_validator(mode="after")
    def validate_times(self) -> "TimetableSlotCreate":
        if self.end_time <= self.start_time:
            raise ValueError("end_time must be after start_time")
        return self


class TimetableSlotUpdate(TimetableSlotCreate):
    pass


class TimetableSlotResponse(BaseModel):
    id: uuid.UUID
    course_offering_id: uuid.UUID
    day_of_week: str
    start_time: time
    end_time: time
    room_code: str
    slot_type: str
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class CourseOfferingCreate(BaseModel):
    offering_code: str = Field(..., pattern=r"^[A-Z0-9_-]+$", min_length=3, max_length=80)
    academic_year_id: uuid.UUID
    semester_id: uuid.UUID
    course_id: uuid.UUID
    department_id: uuid.UUID
    section_id: Optional[uuid.UUID] = None
    faculty_id: Optional[uuid.UUID] = None
    max_capacity: int = Field(default=60, ge=1, le=500)


class CourseEnrollmentCreate(BaseModel):
    student_id: uuid.UUID
    course_offering_id: uuid.UUID


class CourseEnrollmentResponse(BaseModel):
    id: uuid.UUID
    student_id: uuid.UUID
    course_offering_id: uuid.UUID
    enrollment_status: str
    credits: int
    enrolled_at: datetime
    model_config = ConfigDict(from_attributes=True)


class CourseOfferingResponse(BaseModel):
    id: uuid.UUID
    offering_code: str
    academic_year_id: uuid.UUID
    semester_id: uuid.UUID
    course_id: uuid.UUID
    department_id: uuid.UUID
    section_id: Optional[uuid.UUID] = None
    faculty_id: Optional[uuid.UUID] = None
    max_capacity: int
    status: str
    timetable_slots: List[TimetableSlotResponse] = Field(default_factory=list)
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)
