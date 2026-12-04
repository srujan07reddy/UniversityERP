import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import List, Optional
from pydantic import BaseModel, ConfigDict, Field


class FeeStructureCreate(BaseModel):
    fee_code: str = Field(..., pattern=r"^[A-Z0-9_-]+$", min_length=3, max_length=80)
    name: str = Field(..., min_length=3, max_length=150)
    academic_year_id: uuid.UUID
    program_id: Optional[uuid.UUID] = None
    department_id: Optional[uuid.UUID] = None
    semester_number: Optional[int] = Field(None, ge=1, le=12)
    amount: Decimal = Field(..., gt=0)
    due_date: date
    is_mandatory: bool = True


class FeeStructureResponse(BaseModel):
    id: uuid.UUID
    fee_code: str
    name: str
    academic_year_id: uuid.UUID
    program_id: Optional[uuid.UUID] = None
    department_id: Optional[uuid.UUID] = None
    semester_number: Optional[int] = None
    amount: Decimal
    due_date: date
    is_mandatory: bool
    is_active: bool
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class FeeInvoiceCreate(BaseModel):
    student_id: uuid.UUID
    fee_structure_id: uuid.UUID
    idempotency_key: Optional[str] = Field(None, max_length=150)


class FeePaymentCreate(BaseModel):
    invoice_id: uuid.UUID
    amount: Decimal = Field(..., gt=0)
    payment_method: str = Field(default="ONLINE", pattern=r"^(ONLINE|UPI|CHALLAN|CARD)$")
    transaction_ref: Optional[str] = Field(None, max_length=120)
    idempotency_key: Optional[str] = Field(None, max_length=150)


class FeeRefundRequest(BaseModel):
    reason: str = Field(..., min_length=5)


class FeePaymentResponse(BaseModel):
    id: uuid.UUID
    receipt_number: str
    invoice_id: uuid.UUID
    student_id: uuid.UUID
    amount: Decimal
    payment_method: str
    transaction_ref: Optional[str] = None
    status: str
    paid_at: datetime
    collected_by_id: Optional[uuid.UUID] = None
    verified_by_id: Optional[uuid.UUID] = None
    verified_at: Optional[datetime] = None
    refund_reason: Optional[str] = None
    model_config = ConfigDict(from_attributes=True)


class StudentFeeInvoiceResponse(BaseModel):
    id: uuid.UUID
    invoice_number: str
    student_id: uuid.UUID
    fee_structure_id: uuid.UUID
    department_id: Optional[uuid.UUID] = None
    total_amount: Decimal
    paid_amount: Decimal
    balance_amount: Decimal
    status: str
    due_date: date
    payments: List[FeePaymentResponse] = Field(default_factory=list)
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)
