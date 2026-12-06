"""allow one class coordinator assignment per faculty member

Revision ID: d1e2f3a4b5c6
Revises: c9d0e1f2a3b4
Create Date: 2026-12-05 03:00:00.000000+00:00

"""
from typing import Sequence, Union

from alembic import op


revision: str = "d1e2f3a4b5c6"
down_revision: Union[str, Sequence[str], None] = "c9d0e1f2a3b4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_index(
        op.f("ix_class_coordinator_assignments_staff_id"),
        table_name="class_coordinator_assignments",
    )
    op.create_unique_constraint(
        "uq_class_coordinator_staff",
        "class_coordinator_assignments",
        ["staff_id"],
    )


def downgrade() -> None:
    op.drop_constraint(
        "uq_class_coordinator_staff",
        "class_coordinator_assignments",
        type_="unique",
    )
    op.create_index(
        op.f("ix_class_coordinator_assignments_staff_id"),
        "class_coordinator_assignments",
        ["staff_id"],
        unique=False,
    )
