import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import List, Optional
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AuthorizationException, BadRequestException, ConflictException, NotFoundException
from app.domains.finance.models import FeePayment, FeeStructure, StudentFeeInvoice
from app.domains.finance.repositories import FinanceRepository
from app.domains.finance.schemas import (
    FeeInvoiceCreate,
    FeePaymentCreate,
    FeePaymentResponse,
    FeeRefundRequest,
    FeeStructureCreate,
    FeeStructureResponse,
    StudentFeeInvoiceResponse,
)
from app.domains.students.models import Student
from app.platform.access_control.scope_filter import ScopeQueryFilter
from app.platform.audit.schemas import AuditLogCreate
from app.platform.audit.services import AuditService
from app.platform.notifications.schemas import NotificationDispatchRequest
from app.platform.notifications.services import NotificationService


class FinanceService:
    """
    Financial billing and fee ledger service with idempotent invoices/receipts,
    overpayment prevention, SoD payment verification, refunds, and student notifications.
    """

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = FinanceRepository(session)
        self.audit = AuditService(session)
        self.notifications = NotificationService(session)

    async def create_fee_structure(
        self, data: FeeStructureCreate, *, actor_id: uuid.UUID
    ) -> FeeStructureResponse:
        if await self.repo.get_fee_structure_by_code(data.fee_code):
            raise ConflictException(f"Fee structure '{data.fee_code}' already exists")

        fs = FeeStructure(
            fee_code=data.fee_code,
            name=data.name,
            academic_year_id=data.academic_year_id,
            program_id=data.program_id,
            department_id=data.department_id,
            semester_number=data.semester_number,
            amount=data.amount,
            due_date=data.due_date,
            is_mandatory=data.is_mandatory,
            is_active=True,
        )
        self.session.add(fs)
        await self.session.flush()

        await self.audit.record(
            AuditLogCreate(
                module="finance",
                action="FEE_STRUCTURE_CREATED",
                entity_type="FEE_STRUCTURE",
                entity_id=fs.id,
                actor_id=actor_id,
                org_unit_id=fs.department_id,
                summary=f"Created fee structure {fs.fee_code} (INR {fs.amount})",
            )
        )
        await self.session.refresh(fs)
        return FeeStructureResponse.model_validate(fs)

    async def list_fee_structures(self) -> List[FeeStructureResponse]:
        items = await self.repo.list_fee_structures()
        return [FeeStructureResponse.model_validate(i) for i in items]

    async def issue_invoice(
        self, data: FeeInvoiceCreate, *, actor_id: uuid.UUID
    ) -> StudentFeeInvoiceResponse:
        if data.idempotency_key:
            existing = await self.repo.get_invoice_by_idempotency(data.idempotency_key)
            if existing:
                return StudentFeeInvoiceResponse.model_validate(existing)

        student = (await self.session.execute(select(Student).where(Student.id == data.student_id))).scalars().first()
        if not student:
            raise NotFoundException(f"Student '{data.student_id}' not found")

        fs = await self.repo.get_fee_structure_by_id(data.fee_structure_id)
        if not fs:
            raise NotFoundException(f"Fee structure '{data.fee_structure_id}' not found")

        inv = StudentFeeInvoice(
            invoice_number=f"INV-{fs.fee_code[:8]}-{uuid.uuid4().hex[:6].upper()}",
            student_id=student.id,
            fee_structure_id=fs.id,
            department_id=student.department_id,
            total_amount=fs.amount,
            paid_amount=Decimal("0.00"),
            balance_amount=fs.amount,
            status="ISSUED",
            due_date=fs.due_date,
            idempotency_key=data.idempotency_key,
        )
        self.session.add(inv)
        await self.session.flush()

        if student.user_id:
            await self.notifications.dispatch_notification(
                NotificationDispatchRequest(
                    recipient_id=student.user_id,
                    channel="IN_APP",
                    category="FINANCE",
                    title=f"Fee Invoice Issued: {inv.invoice_number}",
                    message=f"{fs.name} invoice for INR {inv.total_amount} is due on {inv.due_date}.",
                    entity_type="FEE_INVOICE",
                    entity_id=inv.id,
                    idempotency_key=f"fee_inv:{inv.id}",
                )
            )

        await self.audit.record(
            AuditLogCreate(
                module="finance",
                action="FEE_INVOICE_ISSUED",
                entity_type="FEE_INVOICE",
                entity_id=inv.id,
                actor_id=actor_id,
                org_unit_id=inv.department_id,
                summary=f"Issued fee invoice {inv.invoice_number} (INR {inv.total_amount})",
            )
        )
        reloaded = await self.repo.get_invoice_by_id(inv.id)
        return StudentFeeInvoiceResponse.model_validate(reloaded)

    async def list_invoices(
        self,
        *,
        student_id: Optional[uuid.UUID] = None,
        status: Optional[str] = None,
        scope_filter: Optional[ScopeQueryFilter] = None,
    ) -> List[StudentFeeInvoiceResponse]:
        def _apply_scope(stmt):
            if scope_filter is None:
                return stmt
            return scope_filter.apply_to_select(stmt, org_unit_column=StudentFeeInvoice.department_id)

        rows = await self.repo.list_invoices(student_id=student_id, status=status, stmt_modifier=_apply_scope)
        return [StudentFeeInvoiceResponse.model_validate(r) for r in rows]

    async def record_payment(
        self, data: FeePaymentCreate, *, actor_id: uuid.UUID
    ) -> FeePaymentResponse:
        if data.idempotency_key:
            existing = await self.repo.get_payment_by_idempotency(data.idempotency_key)
            if existing:
                return FeePaymentResponse.model_validate(existing)

        inv = await self.repo.get_invoice_by_id(data.invoice_id)
        if not inv:
            raise NotFoundException(f"Fee invoice '{data.invoice_id}' not found")
        if inv.status in ("PAID", "WAIVED", "CANCELLED"):
            raise ConflictException(f"Invoice is already in '{inv.status}' status")
        if data.amount > inv.balance_amount:
            raise BadRequestException(
                f"Payment amount ({data.amount}) exceeds outstanding invoice balance ({inv.balance_amount})"
            )

        now = datetime.now(timezone.utc)
        pay = FeePayment(
            receipt_number=f"RCPT-{uuid.uuid4().hex[:8].upper()}",
            invoice_id=inv.id,
            student_id=inv.student_id,
            amount=data.amount,
            payment_method=data.payment_method,
            transaction_ref=data.transaction_ref,
            status="RECORDED",
            paid_at=now,
            collected_by_id=actor_id,
            idempotency_key=data.idempotency_key,
        )
        self.session.add(pay)

        inv.paid_amount = inv.paid_amount + data.amount
        inv.balance_amount = inv.total_amount - inv.paid_amount
        inv.status = "PAID" if inv.balance_amount <= Decimal("0.00") else "PARTIAL"
        await self.session.flush()

        student = (await self.session.execute(select(Student).where(Student.id == inv.student_id))).scalars().first()
        if student and student.user_id:
            await self.notifications.dispatch_notification(
                NotificationDispatchRequest(
                    recipient_id=student.user_id,
                    channel="IN_APP",
                    category="FINANCE",
                    title=f"Fee Payment Received: {pay.receipt_number}",
                    message=f"Received INR {pay.amount} towards {inv.invoice_number}. Remaining balance: INR {inv.balance_amount}.",
                    entity_type="FEE_PAYMENT",
                    entity_id=pay.id,
                    idempotency_key=f"fee_rcpt:{pay.id}",
                )
            )

        await self.audit.record(
            AuditLogCreate(
                module="finance",
                action="FEE_PAYMENT_RECORDED",
                entity_type="FEE_PAYMENT",
                entity_id=pay.id,
                actor_id=actor_id,
                org_unit_id=inv.department_id,
                summary=f"Recorded payment {pay.receipt_number} (INR {pay.amount}) -> {inv.status}",
            )
        )
        await self.session.refresh(pay)
        return FeePaymentResponse.model_validate(pay)

    async def verify_payment(self, payment_id: uuid.UUID, *, actor_id: uuid.UUID) -> FeePaymentResponse:
        pay = await self.repo.get_payment_by_id(payment_id)
        if not pay:
            raise NotFoundException(f"Payment '{payment_id}' not found")
        if pay.status != "RECORDED":
            raise ConflictException(f"Only RECORDED payments may be verified (current={pay.status})")
        if pay.collected_by_id == actor_id:
            raise AuthorizationException("SoD violation: collector cannot verify their own fee receipt.")

        pay.status = "VERIFIED"
        pay.verified_by_id = actor_id
        pay.verified_at = datetime.now(timezone.utc)
        await self.session.flush()
        await self.session.refresh(pay)
        return FeePaymentResponse.model_validate(pay)

    async def refund_payment(
        self, payment_id: uuid.UUID, data: FeeRefundRequest, *, actor_id: uuid.UUID
    ) -> FeePaymentResponse:
        pay = await self.repo.get_payment_by_id(payment_id)
        if not pay:
            raise NotFoundException(f"Payment '{payment_id}' not found")
        if pay.status == "REFUNDED":
            raise ConflictException("Payment has already been refunded")

        inv = await self.repo.get_invoice_by_id(pay.invoice_id)
        if not inv:
            raise NotFoundException("Associated invoice not found")

        pay.status = "REFUNDED"
        pay.refund_reason = data.reason
        inv.paid_amount = max(Decimal("0.00"), inv.paid_amount - pay.amount)
        inv.balance_amount = inv.total_amount - inv.paid_amount
        inv.status = "ISSUED" if inv.paid_amount == Decimal("0.00") else "PARTIAL"
        await self.session.flush()

        await self.audit.record(
            AuditLogCreate(
                module="finance",
                action="FEE_PAYMENT_REFUNDED",
                entity_type="FEE_PAYMENT",
                entity_id=pay.id,
                actor_id=actor_id,
                org_unit_id=inv.department_id,
                severity="WARNING",
                summary=f"Refunded {pay.receipt_number} (INR {pay.amount}): {data.reason}",
            )
        )
        await self.session.refresh(pay)
        return FeePaymentResponse.model_validate(pay)
