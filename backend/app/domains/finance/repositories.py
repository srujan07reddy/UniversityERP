import uuid
from typing import List, Optional
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.domains.finance.models import FeePayment, FeeStructure, StudentFeeInvoice


class FinanceRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_fee_structure_by_id(self, fs_id: uuid.UUID) -> Optional[FeeStructure]:
        stmt = select(FeeStructure).where(FeeStructure.id == fs_id)
        return (await self.session.execute(stmt)).scalars().first()

    async def get_fee_structure_by_code(self, code: str) -> Optional[FeeStructure]:
        stmt = select(FeeStructure).where(FeeStructure.fee_code == code)
        return (await self.session.execute(stmt)).scalars().first()

    async def list_fee_structures(self) -> List[FeeStructure]:
        stmt = select(FeeStructure).where(FeeStructure.is_active.is_(True)).order_by(FeeStructure.fee_code.asc())
        return list((await self.session.execute(stmt)).scalars().all())

    async def get_invoice_by_id(self, invoice_id: uuid.UUID) -> Optional[StudentFeeInvoice]:
        stmt = (
            select(StudentFeeInvoice)
            .options(selectinload(StudentFeeInvoice.payments))
            .where(StudentFeeInvoice.id == invoice_id)
            .execution_options(populate_existing=True)
        )
        return (await self.session.execute(stmt)).scalars().first()

    async def get_invoice_by_idempotency(self, key: str) -> Optional[StudentFeeInvoice]:
        stmt = (
            select(StudentFeeInvoice)
            .options(selectinload(StudentFeeInvoice.payments))
            .where(StudentFeeInvoice.idempotency_key == key)
        )
        return (await self.session.execute(stmt)).scalars().first()

    async def list_invoices(
        self,
        *,
        student_id: Optional[uuid.UUID] = None,
        status: Optional[str] = None,
        stmt_modifier=None,
    ) -> List[StudentFeeInvoice]:
        stmt = select(StudentFeeInvoice).options(selectinload(StudentFeeInvoice.payments))
        if student_id:
            stmt = stmt.where(StudentFeeInvoice.student_id == student_id)
        if status:
            stmt = stmt.where(StudentFeeInvoice.status == status)
        if stmt_modifier is not None:
            stmt = stmt_modifier(stmt)
        stmt = stmt.order_by(StudentFeeInvoice.created_at.desc())
        return list((await self.session.execute(stmt)).scalars().all())

    async def get_payment_by_id(self, payment_id: uuid.UUID) -> Optional[FeePayment]:
        stmt = select(FeePayment).where(FeePayment.id == payment_id)
        return (await self.session.execute(stmt)).scalars().first()

    async def get_payment_by_idempotency(self, key: str) -> Optional[FeePayment]:
        stmt = select(FeePayment).where(FeePayment.idempotency_key == key)
        return (await self.session.execute(stmt)).scalars().first()
