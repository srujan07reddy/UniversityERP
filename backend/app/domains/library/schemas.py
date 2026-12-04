import uuid
from datetime import date
from decimal import Decimal
from typing import Optional
from pydantic import BaseModel, ConfigDict, Field


class LibraryBookCreate(BaseModel):
    isbn: str = Field(..., min_length=5, max_length=40)
    title: str = Field(..., min_length=2, max_length=255)
    author: str = Field(..., min_length=2, max_length=180)
    total_copies: int = Field(default=1, ge=1, le=500)


class LibraryBookResponse(BaseModel):
    id: uuid.UUID
    isbn: str
    title: str
    author: str
    total_copies: int
    available_copies: int
    model_config = ConfigDict(from_attributes=True)


class LibraryLoanIssueCreate(BaseModel):
    book_id: uuid.UUID
    borrower_user_id: uuid.UUID
    due_on: date


class LibraryLoanReturnRequest(BaseModel):
    returned_on: Optional[date] = None


class LibraryLoanResponse(BaseModel):
    id: uuid.UUID
    book_id: uuid.UUID
    borrower_user_id: uuid.UUID
    issued_on: date
    due_on: date
    returned_on: Optional[date] = None
    fine_amount: Decimal
    status: str
    model_config = ConfigDict(from_attributes=True)
