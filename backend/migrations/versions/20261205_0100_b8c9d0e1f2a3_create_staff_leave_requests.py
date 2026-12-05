"""create_staff_leave_requests

Revision ID: b8c9d0e1f2a3
Revises: a7b8c9d0e1f2
Create Date: 2026-12-05 01:00:00.000000+00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b8c9d0e1f2a3"
down_revision: Union[str, Sequence[str], None] = "a7b8c9d0e1f2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "staff_leave_requests",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("staff_id", sa.UUID(), nullable=False),
        sa.Column("leave_type", sa.String(length=30), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("decision_reason", sa.Text(), nullable=True),
        sa.Column("reviewed_by_id", sa.UUID(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["reviewed_by_id"],
            ["users.id"],
            name=op.f("fk_staff_leave_requests_reviewed_by_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["staff_id"],
            ["staff.id"],
            name=op.f("fk_staff_leave_requests_staff_id_staff"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_staff_leave_requests")),
    )
    op.create_index(op.f("ix_staff_leave_requests_id"), "staff_leave_requests", ["id"], unique=False)
    op.create_index(op.f("ix_staff_leave_requests_staff_id"), "staff_leave_requests", ["staff_id"], unique=False)
    op.create_index(op.f("ix_staff_leave_requests_start_date"), "staff_leave_requests", ["start_date"], unique=False)
    op.create_index(op.f("ix_staff_leave_requests_end_date"), "staff_leave_requests", ["end_date"], unique=False)
    op.create_index(op.f("ix_staff_leave_requests_status"), "staff_leave_requests", ["status"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_staff_leave_requests_status"), table_name="staff_leave_requests")
    op.drop_index(op.f("ix_staff_leave_requests_end_date"), table_name="staff_leave_requests")
    op.drop_index(op.f("ix_staff_leave_requests_start_date"), table_name="staff_leave_requests")
    op.drop_index(op.f("ix_staff_leave_requests_staff_id"), table_name="staff_leave_requests")
    op.drop_index(op.f("ix_staff_leave_requests_id"), table_name="staff_leave_requests")
    op.drop_table("staff_leave_requests")
