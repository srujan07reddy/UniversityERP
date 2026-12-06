"""add staged staff leave and student on-duty workflows

Revision ID: c9d0e1f2a3b4
Revises: b8c9d0e1f2a3
Create Date: 2026-12-05 02:00:00.000000+00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c9d0e1f2a3b4"
down_revision: Union[str, Sequence[str], None] = "b8c9d0e1f2a3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "staff_leave_requests",
        sa.Column("requester_role", sa.String(length=50), nullable=False, server_default="STAFF"),
    )
    op.add_column(
        "staff_leave_requests",
        sa.Column("current_approver_role", sa.String(length=50), nullable=True),
    )
    op.execute(
        "UPDATE staff_leave_requests SET current_approver_role = 'DEAN' WHERE status = 'PENDING'"
    )
    op.create_index(
        op.f("ix_staff_leave_requests_current_approver_role"),
        "staff_leave_requests",
        ["current_approver_role"],
        unique=False,
    )

    op.create_table(
        "staff_leave_approvals",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("request_id", sa.UUID(), nullable=False),
        sa.Column("stage_role", sa.String(length=50), nullable=False),
        sa.Column("actor_id", sa.UUID(), nullable=False),
        sa.Column("decision", sa.String(length=30), nullable=False),
        sa.Column("decision_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["actor_id"],
            ["users.id"],
            name=op.f("fk_staff_leave_approvals_actor_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["request_id"],
            ["staff_leave_requests.id"],
            name=op.f("fk_staff_leave_approvals_request_id_staff_leave_requests"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_staff_leave_approvals")),
    )
    op.create_index(
        op.f("ix_staff_leave_approvals_id"),
        "staff_leave_approvals",
        ["id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_staff_leave_approvals_request_id"),
        "staff_leave_approvals",
        ["request_id"],
        unique=False,
    )

    op.create_table(
        "class_coordinator_assignments",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("section_id", sa.UUID(), nullable=False),
        sa.Column("staff_id", sa.UUID(), nullable=False),
        sa.Column("assigned_by_id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["assigned_by_id"],
            ["users.id"],
            name=op.f("fk_class_coordinator_assignments_assigned_by_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["section_id"],
            ["sections.id"],
            name=op.f("fk_class_coordinator_assignments_section_id_sections"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["staff_id"],
            ["staff.id"],
            name=op.f("fk_class_coordinator_assignments_staff_id_staff"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_class_coordinator_assignments")),
        sa.UniqueConstraint("section_id", name="uq_class_coordinator_section"),
    )
    op.create_index(
        op.f("ix_class_coordinator_assignments_id"),
        "class_coordinator_assignments",
        ["id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_class_coordinator_assignments_section_id"),
        "class_coordinator_assignments",
        ["section_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_class_coordinator_assignments_staff_id"),
        "class_coordinator_assignments",
        ["staff_id"],
        unique=False,
    )

    op.create_table(
        "student_on_duty_requests",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("student_id", sa.UUID(), nullable=False),
        sa.Column("section_id", sa.UUID(), nullable=False),
        sa.Column("department_id", sa.UUID(), nullable=False),
        sa.Column("school_id", sa.UUID(), nullable=True),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("current_stage", sa.String(length=50), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["department_id"],
            ["organizational_units.id"],
            name=op.f("fk_student_on_duty_requests_department_id_organizational_units"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["school_id"],
            ["organizational_units.id"],
            name=op.f("fk_student_on_duty_requests_school_id_organizational_units"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["section_id"],
            ["sections.id"],
            name=op.f("fk_student_on_duty_requests_section_id_sections"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["student_id"],
            ["students.id"],
            name=op.f("fk_student_on_duty_requests_student_id_students"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_student_on_duty_requests")),
    )
    op.create_index(
        op.f("ix_student_on_duty_requests_id"),
        "student_on_duty_requests",
        ["id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_student_on_duty_requests_student_id"),
        "student_on_duty_requests",
        ["student_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_student_on_duty_requests_section_id"),
        "student_on_duty_requests",
        ["section_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_student_on_duty_requests_department_id"),
        "student_on_duty_requests",
        ["department_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_student_on_duty_requests_school_id"),
        "student_on_duty_requests",
        ["school_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_student_on_duty_requests_start_date"),
        "student_on_duty_requests",
        ["start_date"],
        unique=False,
    )
    op.create_index(
        op.f("ix_student_on_duty_requests_end_date"),
        "student_on_duty_requests",
        ["end_date"],
        unique=False,
    )
    op.create_index(
        op.f("ix_student_on_duty_requests_status"),
        "student_on_duty_requests",
        ["status"],
        unique=False,
    )
    op.create_index(
        op.f("ix_student_on_duty_requests_current_stage"),
        "student_on_duty_requests",
        ["current_stage"],
        unique=False,
    )

    op.create_table(
        "student_on_duty_actions",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("request_id", sa.UUID(), nullable=False),
        sa.Column("stage", sa.String(length=50), nullable=False),
        sa.Column("actor_id", sa.UUID(), nullable=False),
        sa.Column("decision", sa.String(length=30), nullable=False),
        sa.Column("remarks", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["actor_id"],
            ["users.id"],
            name=op.f("fk_student_on_duty_actions_actor_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["request_id"],
            ["student_on_duty_requests.id"],
            name=op.f("fk_student_on_duty_actions_request_id_student_on_duty_requests"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_student_on_duty_actions")),
    )
    op.create_index(
        op.f("ix_student_on_duty_actions_id"),
        "student_on_duty_actions",
        ["id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_student_on_duty_actions_request_id"),
        "student_on_duty_actions",
        ["request_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_student_on_duty_actions_id"), table_name="student_on_duty_actions")
    op.drop_index(op.f("ix_student_on_duty_actions_request_id"), table_name="student_on_duty_actions")
    op.drop_table("student_on_duty_actions")
    op.drop_index(op.f("ix_student_on_duty_requests_id"), table_name="student_on_duty_requests")
    op.drop_index(op.f("ix_student_on_duty_requests_current_stage"), table_name="student_on_duty_requests")
    op.drop_index(op.f("ix_student_on_duty_requests_status"), table_name="student_on_duty_requests")
    op.drop_index(op.f("ix_student_on_duty_requests_end_date"), table_name="student_on_duty_requests")
    op.drop_index(op.f("ix_student_on_duty_requests_start_date"), table_name="student_on_duty_requests")
    op.drop_index(op.f("ix_student_on_duty_requests_school_id"), table_name="student_on_duty_requests")
    op.drop_index(op.f("ix_student_on_duty_requests_department_id"), table_name="student_on_duty_requests")
    op.drop_index(op.f("ix_student_on_duty_requests_section_id"), table_name="student_on_duty_requests")
    op.drop_index(op.f("ix_student_on_duty_requests_student_id"), table_name="student_on_duty_requests")
    op.drop_table("student_on_duty_requests")
    op.drop_index(op.f("ix_class_coordinator_assignments_staff_id"), table_name="class_coordinator_assignments")
    op.drop_index(op.f("ix_class_coordinator_assignments_section_id"), table_name="class_coordinator_assignments")
    op.drop_index(op.f("ix_class_coordinator_assignments_id"), table_name="class_coordinator_assignments")
    op.drop_table("class_coordinator_assignments")
    op.drop_index(op.f("ix_staff_leave_approvals_id"), table_name="staff_leave_approvals")
    op.drop_index(op.f("ix_staff_leave_approvals_request_id"), table_name="staff_leave_approvals")
    op.drop_table("staff_leave_approvals")
    op.drop_index(op.f("ix_staff_leave_requests_current_approver_role"), table_name="staff_leave_requests")
    op.drop_column("staff_leave_requests", "current_approver_role")
    op.drop_column("staff_leave_requests", "requester_role")
