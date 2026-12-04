import uuid
from datetime import date
from pydantic import BaseModel, ConfigDict, Field


class TransportRouteCreate(BaseModel):
    route_code: str = Field(..., pattern=r"^[A-Z0-9_-]+$", min_length=2, max_length=40)
    route_name: str = Field(..., min_length=3, max_length=150)
    vehicle_number: str = Field(..., min_length=4, max_length=40)
    seat_capacity: int = Field(default=45, ge=1, le=120)


class TransportRouteResponse(BaseModel):
    id: uuid.UUID
    route_code: str
    route_name: str
    vehicle_number: str
    seat_capacity: int
    occupied_seats: int
    model_config = ConfigDict(from_attributes=True)


class TransportPassCreate(BaseModel):
    route_id: uuid.UUID
    student_id: uuid.UUID
    boarding_stop: str = Field(..., min_length=2, max_length=120)
    valid_until: date


class TransportPassResponse(BaseModel):
    id: uuid.UUID
    pass_code: str
    route_id: uuid.UUID
    student_id: uuid.UUID
    boarding_stop: str
    valid_until: date
    status: str
    model_config = ConfigDict(from_attributes=True)
