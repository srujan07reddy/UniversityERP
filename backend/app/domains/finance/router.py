import uuid
from typing import List, Optional
from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundException
from app.core.logging import get_correlation_id
from app.database.dependencies import get_db
from app.domains.finance.schemas import (
    FeeInvoiceCreate,
    FeePaymentCreate,
    FeePaymentResponse,
    FeeRefundRequest,
    FeeStructureCreate,
    FeeStructureResponse,
    StudentFeeInvoiceResponse,
)
from app.domains.finance.services import FinanceService
from app.domains.students.models import Student
from app.platform.access_control.enforcement import AuthorizationContext, require_permission
from app.platform.identity.dependencies import get_current_user
from app.platform.identity.models import User
from app.schemas.response import APIResponse

router = APIRouter(prefix="/finance", tags=["Finance & Fee Management"])


def get_finance_service(session: AsyncSession = Depends(get_db)) -> FinanceService:
    return FinanceService(session)


@router.post(
    "/fee-structures",
    response_model=APIResponse[FeeStructureResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Create Institutional Fee Structure",
)
async def create_fee_structure(
    data: FeeStructureCreate,
    request: Request,
    authz: AuthorizationContext = Depends(require_permission("finance:fee:create")),
    service: FinanceService = Depends(get_finance_service),
) -> APIResponse[FeeStructureResponse]:
    created = await service.create_fee_structure(data, actor_id=authz.subject_id)
    await service.session.commit()
    return APIResponse(
        success=True,
        data=created,
        message=f"Fee structure '{created.fee_code}' created.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.get(
    "/fee-structures",
    response_model=APIResponse[List[FeeStructureResponse]],
    status_code=status.HTTP_200_OK,
    summary="List Active Fee Structures",
)
async def list_fee_structures(
    request: Request,
    _authz: AuthorizationContext = Depends(require_permission("finance:fee:read")),
    service: FinanceService = Depends(get_finance_service),
) -> APIResponse[List[FeeStructureResponse]]:
    items = await service.list_fee_structures()
    return APIResponse(
        success=True,
        data=items,
        message=f"Retrieved {len(items)} fee structures.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.post(
    "/invoices",
    response_model=APIResponse[StudentFeeInvoiceResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Issue Student Fee Invoice (Idempotent)",
)
async def issue_fee_invoice(
    data: FeeInvoiceCreate,
    request: Request,
    authz: AuthorizationContext = Depends(require_permission("finance:fee:create")),
    service: FinanceService = Depends(get_finance_service),
) -> APIResponse[StudentFeeInvoiceResponse]:
    inv = await service.issue_invoice(data, actor_id=authz.subject_id)
    await service.session.commit()
    return APIResponse(
        success=True,
        data=inv,
        message=f"Fee invoice '{inv.invoice_number}' issued.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.get(
    "/invoices",
    response_model=APIResponse[List[StudentFeeInvoiceResponse]],
    status_code=status.HTTP_200_OK,
    summary="List Student Fee Invoices (Scoped)",
)
async def list_fee_invoices(
    request: Request,
    student_id: Optional[uuid.UUID] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    authz: AuthorizationContext = Depends(require_permission("finance:fee:read")),
    service: FinanceService = Depends(get_finance_service),
) -> APIResponse[List[StudentFeeInvoiceResponse]]:
    items = await service.list_invoices(
        student_id=student_id, status=status_filter, scope_filter=authz.scope_filter
    )
    return APIResponse(
        success=True,
        data=items,
        message=f"Retrieved {len(items)} invoices.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.get(
    "/invoices/me",
    response_model=APIResponse[List[StudentFeeInvoiceResponse]],
    status_code=status.HTTP_200_OK,
    summary="List Current Student's Fee Invoices",
)
async def list_my_fee_invoices(
    request: Request,
    current_user: User = Depends(get_current_user),
    service: FinanceService = Depends(get_finance_service),
) -> APIResponse[List[StudentFeeInvoiceResponse]]:
    student = (
        await service.session.execute(select(Student).where(Student.user_id == current_user.id))
    ).scalars().first()
    if not student:
        raise NotFoundException("No linked student profile found for current user.")
    items = await service.list_invoices(student_id=student.id)
    return APIResponse(
        success=True,
        data=items,
        message=f"Retrieved {len(items)} personal fee invoices.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.post(
    "/payments",
    response_model=APIResponse[FeePaymentResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Record Fee Payment Receipt",
)
async def record_fee_payment(
    data: FeePaymentCreate,
    request: Request,
    authz: AuthorizationContext = Depends(require_permission("finance:fee:collect")),
    service: FinanceService = Depends(get_finance_service),
) -> APIResponse[FeePaymentResponse]:
    pay = await service.record_payment(data, actor_id=authz.subject_id)
    await service.session.commit()
    return APIResponse(
        success=True,
        data=pay,
        message=f"Payment receipt '{pay.receipt_number}' recorded.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.post(
    "/payments/{payment_id}/verify",
    response_model=APIResponse[FeePaymentResponse],
    status_code=status.HTTP_200_OK,
    summary="Verify Fee Payment Receipt (SoD)",
)
async def verify_fee_payment(
    payment_id: uuid.UUID,
    request: Request,
    authz: AuthorizationContext = Depends(require_permission("finance:fee:verify")),
    service: FinanceService = Depends(get_finance_service),
) -> APIResponse[FeePaymentResponse]:
    verified = await service.verify_payment(payment_id, actor_id=authz.subject_id)
    await service.session.commit()
    return APIResponse(
        success=True,
        data=verified,
        message="Fee payment verified.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.post(
    "/payments/{payment_id}/refund",
    response_model=APIResponse[FeePaymentResponse],
    status_code=status.HTTP_200_OK,
    summary="Refund Verified or Recorded Payment",
)
async def refund_fee_payment(
    payment_id: uuid.UUID,
    data: FeeRefundRequest,
    request: Request,
    authz: AuthorizationContext = Depends(require_permission("finance:fee:refund")),
    service: FinanceService = Depends(get_finance_service),
) -> APIResponse[FeePaymentResponse]:
    refunded = await service.refund_payment(payment_id, data, actor_id=authz.subject_id)
    await service.session.commit()
    return APIResponse(
        success=True,
        data=refunded,
        message="Payment refunded and invoice balance updated.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )
