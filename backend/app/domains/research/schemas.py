import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Optional
from pydantic import BaseModel, ConfigDict, Field


class ResearchProjectCreate(BaseModel):
    project_code: str = Field(..., pattern=r"^[A-Z0-9_-]+$", min_length=3, max_length=80)
    title: str = Field(..., min_length=3, max_length=255)
    department_id: uuid.UUID
    pi_staff_id: uuid.UUID
    funding_agency: str = Field(..., min_length=2, max_length=150)
    sanctioned_amount: Decimal = Field(..., gt=0)
    start_date: date
    end_date: Optional[date] = None


class ResearchProjectResponse(BaseModel):
    id: uuid.UUID
    project_code: str
    title: str
    department_id: uuid.UUID
    pi_staff_id: uuid.UUID
    funding_agency: str
    sanctioned_amount: Decimal
    start_date: date
    end_date: Optional[date] = None
    status: str
    model_config = ConfigDict(from_attributes=True)


class IQACQualityRecordCreate(BaseModel):
    record_code: str = Field(..., pattern=r"^[A-Z0-9_-]+$", min_length=3, max_length=80)
    criterion_code: str = Field(..., min_length=2, max_length=20)
    title: str = Field(..., min_length=3, max_length=200)
    department_id: Optional[uuid.UUID] = None
    academic_year_id: uuid.UUID
    score_value: Decimal = Field(..., ge=0, le=100)
    evidence_summary: str = Field(..., min_length=5)


class IQACQualityRecordResponse(BaseModel):
    id: uuid.UUID
    record_code: str
    criterion_code: str
    title: str
    department_id: Optional[uuid.UUID] = None
    academic_year_id: uuid.UUID
    score_value: Decimal
    evidence_summary: str
    submitted_by_id: uuid.UUID
    verified_by_id: Optional[uuid.UUID] = None
    verified_at: Optional[datetime] = None
    status: str
    model_config = ConfigDict(from_attributes=True)
