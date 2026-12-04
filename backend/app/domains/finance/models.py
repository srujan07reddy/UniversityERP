import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import List, Optional
from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Index, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import AuditBaseModel


class FeeStructure(AuditBaseModel):
    """
    Institutional fee tariff per Academic Year, Programme, and Semester.
    """
    __tablename__ = "fee_structures"
    __table_args__ = (
        UniqueConstraint("fee_code", name="uq_fee_structures_code"),
    )

    fee_code: Mapped[str] = mapped_column(String(80), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    academic_year_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("academic_years.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    program_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("academic_programs.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    department_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizational_units.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    semester_number: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    due_date: Mapped[date] = mapped_column(Date, nullable=False)
    is_mandatory: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)


class StudentFeeInvoice(AuditBaseModel):
    """
    Receivable fee invoice issued against a Student record with balance tracking.
    """
    __tablename__ = "student_fee_invoices"
    __table_args__ = (
        UniqueConstraint("invoice_number", name="uq_student_fee_invoices_number"),
        UniqueConstraint("idempotency_key", name="uq_student_fee_invoices_idem"),
        Index("ix_fee_invoices_student_status", "student_id", "status"),
    )

    invoice_number: Mapped[str] = mapped_column(String(80), unique=True, index=True, nullable=False)
    student_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("students.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    fee_structure_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("fee_structures.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    department_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizational_units.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    total_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    paid_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    balance_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="ISSUED", nullable=False, index=True)
    # ISSUED | PARTIAL | PAID | WAIVED | CANCELLED
    due_date: Mapped[date] = mapped_column(Date, nullable=False)
    idempotency_key: Mapped[Optional[str]] = mapped_column(String(150), unique=True, nullable=True)

    payments: Mapped[List["FeePayment"]] = relationship(
        back_populates="invoice",
        cascade="all, delete-orphan",
        lazy="selectin",
    )


class FeePayment(AuditBaseModel):
    """
    Payment receipt and refund ledger entry linked to StudentFeeInvoice.
    """
    __tablename__ = "fee_payments"
    __table_args__ = (
        UniqueConstraint("receipt_number", name="uq_fee_payments_receipt"),
        UniqueConstraint("idempotency_key", name="uq_fee_payments_idem"),
    )

    receipt_number: Mapped[str] = mapped_column(String(80), unique=True, index=True, nullable=False)
    invoice_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("student_fee_invoices.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    student_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("students.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    payment_method: Mapped[str] = mapped_column(String(30), default="ONLINE", nullable=False)
    # ONLINE | UPI | CHALLAN | CARD
    transaction_ref: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="RECORDED", nullable=False, index=True)
    # RECORDED | VERIFIED | REFUNDED
    paid_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    collected_by_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=True
    )
    verified_by_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=True
    )
    verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    refund_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    idempotency_key: Mapped[Optional[str]] = mapped_column(String(150), unique=True, nullable=True)

    invoice: Mapped["StudentFeeInvoice"] = relationship(back_populates="payments")
