"""add school On Duty purposes and proof files

Revision ID: e2f3a4b5c6d7
Revises: d1e2f3a4b5c6
Create Date: 2026-12-05 04:00:00.000000+00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e2f3a4b5c6d7"
down_revision: Union[str, Sequence[str], None] = "d1e2f3a4b5c6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "on_duty_reasons",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("school_id", sa.UUID(), nullable=False),
        sa.Column("label", sa.String(length=120), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("created_by_id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["created_by_id"],
            ["users.id"],
            name=op.f("fk_on_duty_reasons_created_by_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["school_id"],
            ["organizational_units.id"],
            name=op.f("fk_on_duty_reasons_school_id_organizational_units"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_on_duty_reasons")),
        sa.UniqueConstraint("school_id", "label", name="uq_on_duty_reason_school_label"),
    )
    op.create_index(op.f("ix_on_duty_reasons_id"), "on_duty_reasons", ["id"], unique=False)
    op.create_index(op.f("ix_on_duty_reasons_school_id"), "on_duty_reasons", ["school_id"], unique=False)
    op.create_index(op.f("ix_on_duty_reasons_is_active"), "on_duty_reasons", ["is_active"], unique=False)

    for table in ("staff_leave_requests", "student_on_duty_requests"):
        op.add_column(table, sa.Column("od_reason_id", sa.UUID(), nullable=True))
        op.add_column(
            table,
            sa.Column("od_reason_other", sa.Boolean(), server_default=sa.false(), nullable=False),
        )
        op.add_column(table, sa.Column("proof_file_name", sa.String(length=255), nullable=True))
        op.add_column(table, sa.Column("proof_content_type", sa.String(length=100), nullable=True))
        op.add_column(table, sa.Column("proof_size_bytes", sa.Integer(), nullable=True))
        op.add_column(table, sa.Column("proof_data", sa.LargeBinary(), nullable=True))
        op.create_foreign_key(
            op.f(f"fk_{table}_od_reason_id_on_duty_reasons"),
            table,
            "on_duty_reasons",
            ["od_reason_id"],
            ["id"],
            ondelete="RESTRICT",
        )
        op.create_index(op.f(f"ix_{table}_od_reason_id"), table, ["od_reason_id"], unique=False)


def downgrade() -> None:
    for table in ("student_on_duty_requests", "staff_leave_requests"):
        op.drop_index(op.f(f"ix_{table}_od_reason_id"), table_name=table)
        op.drop_constraint(op.f(f"fk_{table}_od_reason_id_on_duty_reasons"), table, type_="foreignkey")
        for column in (
            "proof_data",
            "proof_size_bytes",
            "proof_content_type",
            "proof_file_name",
            "od_reason_other",
            "od_reason_id",
        ):
            op.drop_column(table, column)

    op.drop_index(op.f("ix_on_duty_reasons_is_active"), table_name="on_duty_reasons")
    op.drop_index(op.f("ix_on_duty_reasons_school_id"), table_name="on_duty_reasons")
    op.drop_index(op.f("ix_on_duty_reasons_id"), table_name="on_duty_reasons")
    op.drop_table("on_duty_reasons")
