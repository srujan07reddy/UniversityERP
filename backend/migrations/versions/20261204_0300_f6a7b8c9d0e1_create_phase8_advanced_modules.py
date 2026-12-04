"""create_phase8_advanced_modules

Revision ID: f6a7b8c9d0e1
Revises: e5f6a7b8c9d0
Create Date: 2026-12-04 03:00:00.000000+00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "f6a7b8c9d0e1"
down_revision: Union[str, Sequence[str], None] = "e5f6a7b8c9d0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema for Phase 8: Placements, Research & IQAC, Mentorship, Isolated Wellbeing, and Campus Operations."""
    op.create_table(
        "placement_companies",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("company_code", sa.String(length=60), nullable=False),
        sa.Column("name", sa.String(length=180), nullable=False),
        sa.Column("industry", sa.String(length=100), nullable=False),
        sa.Column("website", sa.String(length=255), nullable=True),
        sa.Column("is_verified", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_placement_companies")),
        sa.UniqueConstraint("company_code", name="uq_placement_companies_code"),
    )
    op.create_index(op.f("ix_placement_companies_id"), "placement_companies", ["id"], unique=False)
    op.create_index(op.f("ix_placement_companies_company_code"), "placement_companies", ["company_code"], unique=True)

    op.create_table(
        "placement_drives",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("drive_code", sa.String(length=80), nullable=False),
        sa.Column("company_id", sa.UUID(), nullable=False),
        sa.Column("academic_year_id", sa.UUID(), nullable=False),
        sa.Column("role_title", sa.String(length=150), nullable=False),
        sa.Column("ctc_lpa", sa.Numeric(precision=6, scale=2), nullable=False),
        sa.Column("min_cgpa", sa.Numeric(precision=4, scale=2), nullable=False),
        sa.Column("drive_date", sa.Date(), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["academic_year_id"], ["academic_years.id"], name=op.f("fk_placement_drives_academic_year_id_academic_years"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["company_id"], ["placement_companies.id"], name=op.f("fk_placement_drives_company_id_placement_companies"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_placement_drives")),
        sa.UniqueConstraint("drive_code", name="uq_placement_drives_code"),
    )
    op.create_index(op.f("ix_placement_drives_id"), "placement_drives", ["id"], unique=False)
    op.create_index(op.f("ix_placement_drives_drive_code"), "placement_drives", ["drive_code"], unique=True)

    op.create_table(
        "placement_applications",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("drive_id", sa.UUID(), nullable=False),
        sa.Column("student_id", sa.UUID(), nullable=False),
        sa.Column("cgpa_snapshot", sa.Numeric(precision=4, scale=2), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("applied_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["drive_id"], ["placement_drives.id"], name=op.f("fk_placement_applications_drive_id_placement_drives"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["student_id"], ["students.id"], name=op.f("fk_placement_applications_student_id_students"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_placement_applications")),
        sa.UniqueConstraint("drive_id", "student_id", name="uq_placement_drive_student"),
    )
    op.create_index(op.f("ix_placement_applications_id"), "placement_applications", ["id"], unique=False)

    op.create_table(
        "placement_offers",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("offer_code", sa.String(length=80), nullable=False),
        sa.Column("application_id", sa.UUID(), nullable=False),
        sa.Column("student_id", sa.UUID(), nullable=False),
        sa.Column("ctc_lpa", sa.Numeric(precision=6, scale=2), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("verified_by_id", sa.UUID(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["application_id"], ["placement_applications.id"], name=op.f("fk_placement_offers_application_id_placement_applications"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["student_id"], ["students.id"], name=op.f("fk_placement_offers_student_id_students"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["verified_by_id"], ["users.id"], name=op.f("fk_placement_offers_verified_by_id_users"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_placement_offers")),
        sa.UniqueConstraint("application_id", name=op.f("uq_placement_offers_application_id")),
        sa.UniqueConstraint("offer_code", name="uq_placement_offers_code"),
    )
    op.create_index(op.f("ix_placement_offers_id"), "placement_offers", ["id"], unique=False)

    op.create_table(
        "research_projects",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("project_code", sa.String(length=80), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("department_id", sa.UUID(), nullable=False),
        sa.Column("pi_staff_id", sa.UUID(), nullable=False),
        sa.Column("funding_agency", sa.String(length=150), nullable=False),
        sa.Column("sanctioned_amount", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=True),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["department_id"], ["organizational_units.id"], name=op.f("fk_research_projects_department_id_organizational_units"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["pi_staff_id"], ["staff.id"], name=op.f("fk_research_projects_pi_staff_id_staff"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_research_projects")),
        sa.UniqueConstraint("project_code", name="uq_research_projects_code"),
    )
    op.create_index(op.f("ix_research_projects_id"), "research_projects", ["id"], unique=False)
    op.create_index(op.f("ix_research_projects_project_code"), "research_projects", ["project_code"], unique=True)

    op.create_table(
        "research_publications",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("project_id", sa.UUID(), nullable=True),
        sa.Column("department_id", sa.UUID(), nullable=False),
        sa.Column("author_staff_id", sa.UUID(), nullable=False),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("journal_name", sa.String(length=200), nullable=False),
        sa.Column("doi", sa.String(length=120), nullable=True),
        sa.Column("published_year", sa.Integer(), nullable=False),
        sa.Column("indexing", sa.String(length=50), nullable=False),
        sa.Column("iqac_verified", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["author_staff_id"], ["staff.id"], name=op.f("fk_research_publications_author_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["department_id"], ["organizational_units.id"], name=op.f("fk_research_publications_department_id_organizational_units"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["project_id"], ["research_projects.id"], name=op.f("fk_research_publications_project_id_research_projects"), ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_research_publications")),
        sa.UniqueConstraint("doi", name=op.f("uq_research_publications_doi")),
    )
    op.create_index(op.f("ix_research_publications_id"), "research_publications", ["id"], unique=False)

    op.create_table(
        "iqac_quality_records",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("record_code", sa.String(length=80), nullable=False),
        sa.Column("criterion_code", sa.String(length=20), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("department_id", sa.UUID(), nullable=True),
        sa.Column("academic_year_id", sa.UUID(), nullable=False),
        sa.Column("score_value", sa.Numeric(precision=6, scale=2), nullable=False),
        sa.Column("evidence_summary", sa.Text(), nullable=False),
        sa.Column("submitted_by_id", sa.UUID(), nullable=False),
        sa.Column("verified_by_id", sa.UUID(), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["academic_year_id"], ["academic_years.id"], name=op.f("fk_iqac_quality_records_academic_year_id_academic_years"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["department_id"], ["organizational_units.id"], name=op.f("fk_iqac_quality_records_department_id_organizational_units"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["submitted_by_id"], ["users.id"], name=op.f("fk_iqac_quality_records_submitted_by_id_users"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["verified_by_id"], ["users.id"], name=op.f("fk_iqac_quality_records_verified_by_id_users"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_iqac_quality_records")),
        sa.UniqueConstraint("record_code", name="uq_iqac_quality_records_code"),
    )
    op.create_index(op.f("ix_iqac_quality_records_id"), "iqac_quality_records", ["id"], unique=False)
    op.create_index(op.f("ix_iqac_quality_records_record_code"), "iqac_quality_records", ["record_code"], unique=True)

    op.create_table(
        "mentor_assignments",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("mentor_staff_id", sa.UUID(), nullable=False),
        sa.Column("student_id", sa.UUID(), nullable=False),
        sa.Column("academic_year_id", sa.UUID(), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["academic_year_id"], ["academic_years.id"], name=op.f("fk_mentor_assignments_academic_year_id_academic_years"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["mentor_staff_id"], ["staff.id"], name=op.f("fk_mentor_assignments_mentor_staff_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["student_id"], ["students.id"], name=op.f("fk_mentor_assignments_student_id_students"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_mentor_assignments")),
        sa.UniqueConstraint("mentor_staff_id", "student_id", "academic_year_id", name="uq_mentor_student_ay"),
    )
    op.create_index(op.f("ix_mentor_assignments_id"), "mentor_assignments", ["id"], unique=False)

    op.create_table(
        "mentorship_sessions",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("assignment_id", sa.UUID(), nullable=False),
        sa.Column("meeting_date", sa.Date(), nullable=False),
        sa.Column("topic", sa.String(length=180), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("action_items", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["assignment_id"], ["mentor_assignments.id"], name=op.f("fk_mentorship_sessions_assignment_id_mentor_assignments"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_mentorship_sessions")),
    )
    op.create_index(op.f("ix_mentorship_sessions_id"), "mentorship_sessions", ["id"], unique=False)

    op.create_table(
        "counselling_cases",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("case_code", sa.String(length=60), nullable=False),
        sa.Column("student_id", sa.UUID(), nullable=False),
        sa.Column("counselor_user_id", sa.UUID(), nullable=False),
        sa.Column("risk_level", sa.String(length=20), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["counselor_user_id"], ["users.id"], name=op.f("fk_counselling_cases_counselor_user_id_users"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["student_id"], ["students.id"], name=op.f("fk_counselling_cases_student_id_students"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_counselling_cases")),
        sa.UniqueConstraint("case_code", name="uq_counselling_cases_code"),
    )
    op.create_index(op.f("ix_counselling_cases_id"), "counselling_cases", ["id"], unique=False)
    op.create_index(op.f("ix_counselling_cases_case_code"), "counselling_cases", ["case_code"], unique=True)

    op.create_table(
        "counselling_sessions",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("case_id", sa.UUID(), nullable=False),
        sa.Column("recorded_by_user_id", sa.UUID(), nullable=False),
        sa.Column("session_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("clinical_notes", sa.Text(), nullable=False),
        sa.Column("follow_up_plan", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["case_id"], ["counselling_cases.id"], name=op.f("fk_counselling_sessions_case_id_counselling_cases"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["recorded_by_user_id"], ["users.id"], name=op.f("fk_counselling_sessions_recorded_by_user_id_users"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_counselling_sessions")),
    )
    op.create_index(op.f("ix_counselling_sessions_id"), "counselling_sessions", ["id"], unique=False)

    op.create_table(
        "hostel_blocks",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("block_code", sa.String(length=40), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("gender_policy", sa.String(length=20), nullable=False),
        sa.Column("warden_staff_id", sa.UUID(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["warden_staff_id"], ["staff.id"], name=op.f("fk_hostel_blocks_warden_staff_id_staff"), ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_hostel_blocks")),
        sa.UniqueConstraint("block_code", name="uq_hostel_blocks_code"),
    )
    op.create_index(op.f("ix_hostel_blocks_id"), "hostel_blocks", ["id"], unique=False)
    op.create_index(op.f("ix_hostel_blocks_block_code"), "hostel_blocks", ["block_code"], unique=True)

    op.create_table(
        "hostel_rooms",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("block_id", sa.UUID(), nullable=False),
        sa.Column("room_number", sa.String(length=30), nullable=False),
        sa.Column("capacity", sa.Integer(), nullable=False),
        sa.Column("occupied_count", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["block_id"], ["hostel_blocks.id"], name=op.f("fk_hostel_rooms_block_id_hostel_blocks"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_hostel_rooms")),
        sa.UniqueConstraint("block_id", "room_number", name="uq_hostel_block_room"),
    )
    op.create_index(op.f("ix_hostel_rooms_id"), "hostel_rooms", ["id"], unique=False)

    op.create_table(
        "hostel_allocations",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("room_id", sa.UUID(), nullable=False),
        sa.Column("student_id", sa.UUID(), nullable=False),
        sa.Column("allocated_from", sa.Date(), nullable=False),
        sa.Column("vacated_on", sa.Date(), nullable=True),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["room_id"], ["hostel_rooms.id"], name=op.f("fk_hostel_allocations_room_id_hostel_rooms"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["student_id"], ["students.id"], name=op.f("fk_hostel_allocations_student_id_students"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_hostel_allocations")),
    )
    op.create_index(op.f("ix_hostel_allocations_id"), "hostel_allocations", ["id"], unique=False)

    op.create_table(
        "transport_routes",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("route_code", sa.String(length=40), nullable=False),
        sa.Column("route_name", sa.String(length=150), nullable=False),
        sa.Column("vehicle_number", sa.String(length=40), nullable=False),
        sa.Column("seat_capacity", sa.Integer(), nullable=False),
        sa.Column("occupied_seats", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_transport_routes")),
        sa.UniqueConstraint("route_code", name="uq_transport_routes_code"),
    )
    op.create_index(op.f("ix_transport_routes_id"), "transport_routes", ["id"], unique=False)
    op.create_index(op.f("ix_transport_routes_route_code"), "transport_routes", ["route_code"], unique=True)

    op.create_table(
        "transport_passes",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("pass_code", sa.String(length=60), nullable=False),
        sa.Column("route_id", sa.UUID(), nullable=False),
        sa.Column("student_id", sa.UUID(), nullable=False),
        sa.Column("boarding_stop", sa.String(length=120), nullable=False),
        sa.Column("valid_until", sa.Date(), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["route_id"], ["transport_routes.id"], name=op.f("fk_transport_passes_route_id_transport_routes"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["student_id"], ["students.id"], name=op.f("fk_transport_passes_student_id_students"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_transport_passes")),
        sa.UniqueConstraint("pass_code", name="uq_transport_passes_code"),
    )
    op.create_index(op.f("ix_transport_passes_id"), "transport_passes", ["id"], unique=False)

    op.create_table(
        "library_books",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("isbn", sa.String(length=40), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("author", sa.String(length=180), nullable=False),
        sa.Column("total_copies", sa.Integer(), nullable=False),
        sa.Column("available_copies", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_library_books")),
        sa.UniqueConstraint("isbn", name="uq_library_books_isbn"),
    )
    op.create_index(op.f("ix_library_books_id"), "library_books", ["id"], unique=False)
    op.create_index(op.f("ix_library_books_isbn"), "library_books", ["isbn"], unique=True)

    op.create_table(
        "library_loans",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("book_id", sa.UUID(), nullable=False),
        sa.Column("borrower_user_id", sa.UUID(), nullable=False),
        sa.Column("issued_on", sa.Date(), nullable=False),
        sa.Column("due_on", sa.Date(), nullable=False),
        sa.Column("returned_on", sa.Date(), nullable=True),
        sa.Column("fine_amount", sa.Numeric(precision=8, scale=2), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["book_id"], ["library_books.id"], name=op.f("fk_library_loans_book_id_library_books"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["borrower_user_id"], ["users.id"], name=op.f("fk_library_loans_borrower_user_id_users"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_library_loans")),
    )
    op.create_index(op.f("ix_library_loans_id"), "library_loans", ["id"], unique=False)


def downgrade() -> None:
    """Downgrade schema for Phase 8."""
    op.drop_table("library_loans")
    op.drop_table("library_books")
    op.drop_table("transport_passes")
    op.drop_table("transport_routes")
    op.drop_table("hostel_allocations")
    op.drop_table("hostel_rooms")
    op.drop_table("hostel_blocks")
    op.drop_table("counselling_sessions")
    op.drop_table("counselling_cases")
    op.drop_table("mentorship_sessions")
    op.drop_table("mentor_assignments")
    op.drop_table("iqac_quality_records")
    op.drop_table("research_publications")
    op.drop_table("research_projects")
    op.drop_table("placement_offers")
    op.drop_table("placement_applications")
    op.drop_table("placement_drives")
    op.drop_table("placement_companies")
