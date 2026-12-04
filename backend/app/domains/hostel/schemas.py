import uuid
from datetime import date
from typing import Optional
from pydantic import BaseModel, ConfigDict, Field


class HostelBlockCreate(BaseModel):
    block_code: str = Field(..., pattern=r"^[A-Z0-9_-]+$", min_length=2, max_length=40)
    name: str = Field(..., min_length=2, max_length=120)
    gender_policy: str = Field(..., pattern=r"^(MALE|FEMALE|CO_ED)$")


class HostelBlockResponse(BaseModel):
    id: uuid.UUID
    block_code: str
    name: str
    gender_policy: str
    model_config = ConfigDict(from_attributes=True)


class HostelRoomCreate(BaseModel):
    block_id: uuid.UUID
    room_number: str = Field(..., min_length=1, max_length=30)
    capacity: int = Field(default=2, ge=1, le=12)


class HostelRoomResponse(BaseModel):
    id: uuid.UUID
    block_id: uuid.UUID
    room_number: str
    capacity: int
    occupied_count: int
    status: str
    model_config = ConfigDict(from_attributes=True)


class HostelAllocationCreate(BaseModel):
    room_id: uuid.UUID
    student_id: uuid.UUID
    allocated_from: date


class HostelAllocationResponse(BaseModel):
    id: uuid.UUID
    room_id: uuid.UUID
    student_id: uuid.UUID
    allocated_from: date
    vacated_on: Optional[date] = None
    status: str
    model_config = ConfigDict(from_attributes=True)
