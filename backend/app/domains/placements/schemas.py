import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Optional
from pydantic import BaseModel, ConfigDict, Field


class PlacementCompanyCreate(BaseModel):
    company_code: str = Field(..., pattern=r"^[A-Z0-9_-]+$", min_length=2, max_length=60)
    name: str = Field(..., min_length=2, max_length=180)
    industry: str = Field(..., min_length=2, max_length=100)
    website: Optional[str] = None


class PlacementCompanyResponse(BaseModel):
    id: uuid.UUID
    company_code: str
    name: str
    industry: str
    website: Optional[str] = None
    is_verified: bool
    model_config = ConfigDict(from_attributes=True)


class PlacementDriveCreate(BaseModel):
    drive_code: str = Field(..., pattern=r"^[A-Z0-9_-]+$", min_length=3, max_length=80)
    company_id: uuid.UUID
    academic_year_id: uuid.UUID
    role_title: str = Field(..., min_length=2, max_length=150)
    ctc_lpa: Decimal = Field(..., gt=0)
    min_cgpa: Decimal = Field(default=Decimal("6.00"), ge=0, le=10)
    drive_date: date


class PlacementDriveResponse(BaseModel):
    id: uuid.UUID
    drive_code: str
    company_id: uuid.UUID
    academic_year_id: uuid.UUID
    role_title: str
    ctc_lpa: Decimal
    min_cgpa: Decimal
    drive_date: date
    status: str
    model_config = ConfigDict(from_attributes=True)


class PlacementApplicationCreate(BaseModel):
    student_id: uuid.UUID
    cgpa: Decimal = Field(..., ge=0, le=10)


class PlacementApplicationResponse(BaseModel):
    id: uuid.UUID
    drive_id: uuid.UUID
    student_id: uuid.UUID
    cgpa_snapshot: Decimal
    status: str
    applied_at: datetime
    model_config = ConfigDict(from_attributes=True)


class PlacementOfferCreate(BaseModel):
    application_id: uuid.UUID
    ctc_lpa: Optional[Decimal] = Field(None, gt=0)


class PlacementOfferResponse(BaseModel):
    id: uuid.UUID
    offer_code: str
    application_id: uuid.UUID
    student_id: uuid.UUID
    ctc_lpa: Decimal
    status: str
    issued_at: datetime
    verified_by_id: Optional[uuid.UUID] = None
    model_config = ConfigDict(from_attributes=True)
