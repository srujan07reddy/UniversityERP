import uuid
from datetime import date
from decimal import Decimal
from typing import List
from fastapi import APIRouter, Depends, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictException, NotFoundException
from app.core.logging import get_correlation_id
from app.database.dependencies import get_db
from app.domains.library.models import LibraryBook, LibraryLoan
from app.domains.library.schemas import (
    LibraryBookCreate,
    LibraryBookResponse,
    LibraryLoanIssueCreate,
    LibraryLoanResponse,
    LibraryLoanReturnRequest,
)
from app.platform.access_control.enforcement import AuthorizationContext, require_permission
from app.schemas.response import APIResponse

router = APIRouter(prefix="/library", tags=["University Library"])


@router.post("/books", response_model=APIResponse[LibraryBookResponse], status_code=status.HTTP_201_CREATED)
async def add_library_book(
    data: LibraryBookCreate,
    request: Request,
    _authz: AuthorizationContext = Depends(require_permission("operations:library:manage")),
    session: AsyncSession = Depends(get_db),
) -> APIResponse[LibraryBookResponse]:
    if (await session.execute(select(LibraryBook).where(LibraryBook.isbn == data.isbn))).scalars().first():
        raise ConflictException(f"ISBN '{data.isbn}' already cataloged")
    book = LibraryBook(
        isbn=data.isbn,
        title=data.title,
        author=data.author,
        total_copies=data.total_copies,
        available_copies=data.total_copies,
    )
    session.add(book)
    await session.flush()
    await session.commit()
    await session.refresh(book)
    return APIResponse(success=True, data=LibraryBookResponse.model_validate(book), request_id=request.headers.get("X-Request-ID") or get_correlation_id())


@router.get("/books", response_model=APIResponse[List[LibraryBookResponse]], status_code=status.HTTP_200_OK)
async def list_library_books(
    request: Request,
    _authz: AuthorizationContext = Depends(require_permission("operations:facility:read")),
    session: AsyncSession = Depends(get_db),
) -> APIResponse[List[LibraryBookResponse]]:
    rows = (await session.execute(select(LibraryBook).order_by(LibraryBook.title.asc()))).scalars().all()
    return APIResponse(success=True, data=[LibraryBookResponse.model_validate(r) for r in rows], request_id=request.headers.get("X-Request-ID") or get_correlation_id())


@router.post("/loans/issue", response_model=APIResponse[LibraryLoanResponse], status_code=status.HTTP_201_CREATED)
async def issue_library_loan(
    data: LibraryLoanIssueCreate,
    request: Request,
    _authz: AuthorizationContext = Depends(require_permission("operations:library:manage")),
    session: AsyncSession = Depends(get_db),
) -> APIResponse[LibraryLoanResponse]:
    book = (await session.execute(select(LibraryBook).where(LibraryBook.id == data.book_id).with_for_update())).scalars().first()
    if not book:
        raise NotFoundException("Library book not found")
    if book.available_copies <= 0:
        raise ConflictException(f"No available copies remaining for '{book.title}'")

    loan = LibraryLoan(
        book_id=book.id,
        borrower_user_id=data.borrower_user_id,
        issued_on=date.today(),
        due_on=data.due_on,
        status="ISSUED",
    )
    session.add(loan)
    book.available_copies -= 1
    await session.flush()
    await session.commit()
    await session.refresh(loan)
    return APIResponse(success=True, data=LibraryLoanResponse.model_validate(loan), request_id=request.headers.get("X-Request-ID") or get_correlation_id())


@router.post("/loans/{loan_id}/return", response_model=APIResponse[LibraryLoanResponse], status_code=status.HTTP_200_OK)
async def return_library_loan(
    loan_id: uuid.UUID,
    data: LibraryLoanReturnRequest,
    request: Request,
    _authz: AuthorizationContext = Depends(require_permission("operations:library:manage")),
    session: AsyncSession = Depends(get_db),
) -> APIResponse[LibraryLoanResponse]:
    loan = (await session.execute(select(LibraryLoan).where(LibraryLoan.id == loan_id))).scalars().first()
    if not loan:
        raise NotFoundException("Library loan not found")
    if loan.status == "RETURNED":
        raise ConflictException("Loan is already RETURNED")

    ret_date = data.returned_on or date.today()
    overdue_days = max(0, (ret_date - loan.due_on).days)
    loan.returned_on = ret_date
    loan.fine_amount = Decimal(overdue_days * 10)  # INR 10/day institutional overdue fine
    loan.status = "RETURNED"

    book = (await session.execute(select(LibraryBook).where(LibraryBook.id == loan.book_id).with_for_update())).scalars().first()
    if book and book.available_copies < book.total_copies:
        book.available_copies += 1

    await session.flush()
    await session.commit()
    await session.refresh(loan)
    return APIResponse(success=True, data=LibraryLoanResponse.model_validate(loan), request_id=request.headers.get("X-Request-ID") or get_correlation_id())
