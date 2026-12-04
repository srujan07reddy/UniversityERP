import uuid
from datetime import date
from typing import Optional
from pydantic import BaseModel, ConfigDict, Field


class MentorAssignmentCreate(BaseModel):
    mentor_staff_id: uuid.UUID
    student_id: uuid.UUID
    academic_year_id: uuid.UUID


class MentorAssignmentResponse(BaseModel):
    id: uuid.UUID
    mentor_staff_id: uuid.UUID
    student_id: uuid.UUID
    academic_year_id: uuid.UUID
    status: str
    model_config = ConfigDict(from_attributes=True)


class MentorshipSessionCreate(BaseModel):
    assignment_id: uuid.UUID
    meeting_date: date
    topic: str = Field(..., min_length=3, max_length=180)
    summary: str = Field(..., min_length=3)
    action_items: Optional[str] = None


class MentorshipSessionResponse(BaseModel):
    id: uuid.UUID
    assignment_id: uuid.UUID
    meeting_date: date
    topic: str
    summary: str
    action_items: Optional[str] = None
    model_config = ConfigDict(from_attributes=True)
