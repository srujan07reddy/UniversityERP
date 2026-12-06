"""create role-based profile forms

Revision ID: f3a4b5c6d7e8
Revises: e2f3a4b5c6d7
Create Date: 2026-12-05 14:30:00.000000+00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "f3a4b5c6d7e8"
down_revision: Union[str, Sequence[str], None] = "e2f3a4b5c6d7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "profile_field_definitions",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("role_code", sa.String(length=100), nullable=False),
        sa.Column("field_key", sa.String(length=100), nullable=False),
        sa.Column("label", sa.String(length=150), nullable=False),
        sa.Column("field_type", sa.String(length=30), nullable=False),
        sa.Column("is_custom", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("is_enabled", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("is_required", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column(
            "options_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("display_order", sa.Integer(), server_default="0", nullable=False),
        sa.Column("updated_by_id", sa.UUID(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["role_code"],
            ["roles.code"],
            name=op.f("fk_profile_field_definitions_role_code_roles"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["updated_by_id"],
            ["users.id"],
            name=op.f("fk_profile_field_definitions_updated_by_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_profile_field_definitions")),
        sa.UniqueConstraint("role_code", "field_key", name="uq_profile_field_role_key"),
    )
    op.create_index(
        op.f("ix_profile_field_definitions_id"),
        "profile_field_definitions",
        ["id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_profile_field_definitions_role_code"),
        "profile_field_definitions",
        ["role_code"],
        unique=False,
    )

    op.create_table(
        "user_profile_field_values",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("role_code", sa.String(length=100), nullable=False),
        sa.Column("field_key", sa.String(length=100), nullable=False),
        sa.Column("value_json", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("updated_by_id", sa.UUID(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["role_code", "field_key"],
            ["profile_field_definitions.role_code", "profile_field_definitions.field_key"],
            name=op.f("fk_user_profile_value_role_field"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["updated_by_id"],
            ["users.id"],
            name=op.f("fk_user_profile_field_values_updated_by_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_user_profile_field_values_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_user_profile_field_values")),
        sa.UniqueConstraint("user_id", "role_code", "field_key", name="uq_user_profile_role_field"),
    )
    op.create_index(
        op.f("ix_user_profile_field_values_id"),
        "user_profile_field_values",
        ["id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_user_profile_field_values_user_id"),
        "user_profile_field_values",
        ["user_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_user_profile_field_values_user_id"), table_name="user_profile_field_values")
    op.drop_index(op.f("ix_user_profile_field_values_id"), table_name="user_profile_field_values")
    op.drop_table("user_profile_field_values")
    op.drop_index(op.f("ix_profile_field_definitions_role_code"), table_name="profile_field_definitions")
    op.drop_index(op.f("ix_profile_field_definitions_id"), table_name="profile_field_definitions")
    op.drop_table("profile_field_definitions")
