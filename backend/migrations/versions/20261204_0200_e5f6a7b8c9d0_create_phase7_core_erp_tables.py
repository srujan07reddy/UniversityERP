"""create_phase7_core_erp_tables

Revision ID: e5f6a7b8c9d0
Revises: d4e5f6a7b8c9
Create Date: 2026-12-04 02:00:00.000000+00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "e5f6a7b8c9d0"
down_revision: Union[str, Sequence[str], None] = "d4e5f6a7b8c9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema for Phase 7: Academics, Attendance, Examinations, and Finance."""
    # 1. course_offerings
    op.create_table(
        "course_offerings",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("offering_code", sa.String(length=80), nullable=False),
        sa.Column("academic_year_id", sa.UUID(), nullable=False),
        sa.Column("semester_id", sa.UUID(), nullable=False),
        sa.Column("course_id", sa.UUID(), nullable=False),
        sa.Column("department_id", sa.UUID(), nullable=False),
        sa.Column("section_id", sa.UUID(), nullable=True),
        sa.Column("faculty_id", sa.UUID(), nullable=True),
        sa.Column("max_capacity", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["academic_year_id"], ["academic_years.id"], name=op.f("fk_course_offerings_academic_year_id_academic_years"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["course_id"], ["courses.id"], name=op.f("fk_course_offerings_course_id_courses"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["department_id"], ["organizational_units.id"], name=op.f("fk_course_offerings_department_id_organizational_units"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["faculty_id"], ["staff.id"], name=op.f("fk_course_offerings_faculty_id_staff"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["section_id"], ["sections.id"], name=op.f("fk_course_offerings_section_id_sections"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["semester_id"], ["semesters.id"], name=op.f("fk_course_offerings_semester_id_semesters"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_course_offerings")),
        sa.UniqueConstraint("offering_code", name="uq_course_offerings_code"),
    )
    op.create_index(op.f("ix_course_offerings_id"), "course_offerings", ["id"], unique=False)
    op.create_index(op.f("ix_course_offerings_offering_code"), "course_offerings", ["offering_code"], unique=True)
    op.create_index(op.f("ix_course_offerings_department_id"), "course_offerings", ["department_id"], unique=False)
    op.create_index(op.f("ix_course_offerings_semester_id"), "course_offerings", ["semester_id"], unique=False)
    op.create_index("ix_course_offerings_dept_sem", "course_offerings", ["department_id", "semester_id"], unique=False)

    # 2. course_enrollments
    op.create_table(
        "course_enrollments",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("student_id", sa.UUID(), nullable=False),
        sa.Column("course_offering_id", sa.UUID(), nullable=False),
        sa.Column("enrollment_status", sa.String(length=30), nullable=False),
        sa.Column("credits", sa.Integer(), nullable=False),
        sa.Column("enrolled_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["course_offering_id"], ["course_offerings.id"], name=op.f("fk_course_enrollments_course_offering_id_course_offerings"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["student_id"], ["students.id"], name=op.f("fk_course_enrollments_student_id_students"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_course_enrollments")),
        sa.UniqueConstraint("student_id", "course_offering_id", name="uq_student_course_offering"),
    )
    op.create_index(op.f("ix_course_enrollments_id"), "course_enrollments", ["id"], unique=False)
    op.create_index(op.f("ix_course_enrollments_student_id"), "course_enrollments", ["student_id"], unique=False)
    op.create_index(op.f("ix_course_enrollments_course_offering_id"), "course_enrollments", ["course_offering_id"], unique=False)

    # 3. timetable_slots
    op.create_table(
        "timetable_slots",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("course_offering_id", sa.UUID(), nullable=False),
        sa.Column("day_of_week", sa.String(length=12), nullable=False),
        sa.Column("start_time", sa.Time(), nullable=False),
        sa.Column("end_time", sa.Time(), nullable=False),
        sa.Column("room_code", sa.String(length=60), nullable=False),
        sa.Column("slot_type", sa.String(length=20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["course_offering_id"], ["course_offerings.id"], name=op.f("fk_timetable_slots_course_offering_id_course_offerings"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_timetable_slots")),
    )
    op.create_index(op.f("ix_timetable_slots_id"), "timetable_slots", ["id"], unique=False)
    op.create_index(op.f("ix_timetable_slots_course_offering_id"), "timetable_slots", ["course_offering_id"], unique=False)
    op.create_index("ix_timetable_day_room", "timetable_slots", ["day_of_week", "room_code"], unique=False)

    # 4. attendance_sessions
    op.create_table(
        "attendance_sessions",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("course_offering_id", sa.UUID(), nullable=False),
        sa.Column("department_id", sa.UUID(), nullable=False),
        sa.Column("conducted_by_id", sa.UUID(), nullable=True),
        sa.Column("session_date", sa.Date(), nullable=False),
        sa.Column("topic", sa.String(length=200), nullable=True),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("verified_by_id", sa.UUID(), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["conducted_by_id"], ["users.id"], name=op.f("fk_attendance_sessions_conducted_by_id_users"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["course_offering_id"], ["course_offerings.id"], name=op.f("fk_attendance_sessions_course_offering_id_course_offerings"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["department_id"], ["organizational_units.id"], name=op.f("fk_attendance_sessions_department_id_organizational_units"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["verified_by_id"], ["users.id"], name=op.f("fk_attendance_sessions_verified_by_id_users"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_attendance_sessions")),
    )
    op.create_index(op.f("ix_attendance_sessions_id"), "attendance_sessions", ["id"], unique=False)
    op.create_index(op.f("ix_attendance_sessions_course_offering_id"), "attendance_sessions", ["course_offering_id"], unique=False)
    op.create_index("ix_att_session_offering_date", "attendance_sessions", ["course_offering_id", "session_date"], unique=False)

    # 5. attendance_records
    op.create_table(
        "attendance_records",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("session_id", sa.UUID(), nullable=False),
        sa.Column("student_id", sa.UUID(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("remarks", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["session_id"], ["attendance_sessions.id"], name=op.f("fk_attendance_records_session_id_attendance_sessions"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["student_id"], ["students.id"], name=op.f("fk_attendance_records_student_id_students"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_attendance_records")),
        sa.UniqueConstraint("session_id", "student_id", name="uq_attendance_session_student"),
    )
    op.create_index(op.f("ix_attendance_records_id"), "attendance_records", ["id"], unique=False)
    op.create_index(op.f("ix_attendance_records_session_id"), "attendance_records", ["session_id"], unique=False)
    op.create_index(op.f("ix_attendance_records_student_id"), "attendance_records", ["student_id"], unique=False)

    # 6. exam_schedules
    op.create_table(
        "exam_schedules",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("exam_code", sa.String(length=80), nullable=False),
        sa.Column("semester_id", sa.UUID(), nullable=False),
        sa.Column("course_offering_id", sa.UUID(), nullable=False),
        sa.Column("department_id", sa.UUID(), nullable=False),
        sa.Column("exam_type", sa.String(length=30), nullable=False),
        sa.Column("exam_date", sa.Date(), nullable=False),
        sa.Column("start_time", sa.Time(), nullable=False),
        sa.Column("end_time", sa.Time(), nullable=False),
        sa.Column("hall_code", sa.String(length=60), nullable=False),
        sa.Column("max_marks", sa.Integer(), nullable=False),
        sa.Column("passing_marks", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["course_offering_id"], ["course_offerings.id"], name=op.f("fk_exam_schedules_course_offering_id_course_offerings"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["department_id"], ["organizational_units.id"], name=op.f("fk_exam_schedules_department_id_organizational_units"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["semester_id"], ["semesters.id"], name=op.f("fk_exam_schedules_semester_id_semesters"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_exam_schedules")),
        sa.UniqueConstraint("exam_code", name="uq_exam_schedules_code"),
    )
    op.create_index(op.f("ix_exam_schedules_id"), "exam_schedules", ["id"], unique=False)
    op.create_index(op.f("ix_exam_schedules_exam_code"), "exam_schedules", ["exam_code"], unique=True)
    op.create_index("ix_exam_schedules_sem_date", "exam_schedules", ["semester_id", "exam_date"], unique=False)

    # 7. exam_registrations
    op.create_table(
        "exam_registrations",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("exam_schedule_id", sa.UUID(), nullable=False),
        sa.Column("student_id", sa.UUID(), nullable=False),
        sa.Column("hall_ticket_number", sa.String(length=60), nullable=False),
        sa.Column("attendance_eligible", sa.Boolean(), nullable=False),
        sa.Column("fee_cleared", sa.Boolean(), nullable=False),
        sa.Column("registration_status", sa.String(length=30), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["exam_schedule_id"], ["exam_schedules.id"], name=op.f("fk_exam_registrations_exam_schedule_id_exam_schedules"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["student_id"], ["students.id"], name=op.f("fk_exam_registrations_student_id_students"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_exam_registrations")),
        sa.UniqueConstraint("exam_schedule_id", "student_id", name="uq_exam_reg_schedule_student"),
        sa.UniqueConstraint("hall_ticket_number", name="uq_exam_reg_hall_ticket"),
    )
    op.create_index(op.f("ix_exam_registrations_id"), "exam_registrations", ["id"], unique=False)
    op.create_index(op.f("ix_exam_registrations_hall_ticket_number"), "exam_registrations", ["hall_ticket_number"], unique=True)

    # 8. exam_marks
    op.create_table(
        "exam_marks",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("registration_id", sa.UUID(), nullable=False),
        sa.Column("exam_schedule_id", sa.UUID(), nullable=False),
        sa.Column("student_id", sa.UUID(), nullable=False),
        sa.Column("marks_obtained", sa.Numeric(precision=6, scale=2), nullable=False),
        sa.Column("is_absent", sa.Boolean(), nullable=False),
        sa.Column("grade_letter", sa.String(length=5), nullable=True),
        sa.Column("grade_points", sa.Numeric(precision=4, scale=2), nullable=True),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("entered_by_id", sa.UUID(), nullable=False),
        sa.Column("verified_by_id", sa.UUID(), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("published_by_id", sa.UUID(), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["entered_by_id"], ["users.id"], name=op.f("fk_exam_marks_entered_by_id_users"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["exam_schedule_id"], ["exam_schedules.id"], name=op.f("fk_exam_marks_exam_schedule_id_exam_schedules"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["published_by_id"], ["users.id"], name=op.f("fk_exam_marks_published_by_id_users"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["registration_id"], ["exam_registrations.id"], name=op.f("fk_exam_marks_registration_id_exam_registrations"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["student_id"], ["students.id"], name=op.f("fk_exam_marks_student_id_students"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["verified_by_id"], ["users.id"], name=op.f("fk_exam_marks_verified_by_id_users"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_exam_marks")),
        sa.UniqueConstraint("registration_id", name="uq_exam_marks_registration"),
    )
    op.create_index(op.f("ix_exam_marks_id"), "exam_marks", ["id"], unique=False)
    op.create_index(op.f("ix_exam_marks_exam_schedule_id"), "exam_marks", ["exam_schedule_id"], unique=False)
    op.create_index(op.f("ix_exam_marks_student_id"), "exam_marks", ["student_id"], unique=False)

    # 9. fee_structures
    op.create_table(
        "fee_structures",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("fee_code", sa.String(length=80), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("academic_year_id", sa.UUID(), nullable=False),
        sa.Column("program_id", sa.UUID(), nullable=True),
        sa.Column("department_id", sa.UUID(), nullable=True),
        sa.Column("semester_number", sa.Integer(), nullable=True),
        sa.Column("amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=False),
        sa.Column("is_mandatory", sa.Boolean(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["academic_year_id"], ["academic_years.id"], name=op.f("fk_fee_structures_academic_year_id_academic_years"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["department_id"], ["organizational_units.id"], name=op.f("fk_fee_structures_department_id_organizational_units"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["program_id"], ["academic_programs.id"], name=op.f("fk_fee_structures_program_id_academic_programs"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_fee_structures")),
        sa.UniqueConstraint("fee_code", name="uq_fee_structures_code"),
    )
    op.create_index(op.f("ix_fee_structures_id"), "fee_structures", ["id"], unique=False)
    op.create_index(op.f("ix_fee_structures_fee_code"), "fee_structures", ["fee_code"], unique=True)

    # 10. student_fee_invoices
    op.create_table(
        "student_fee_invoices",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("invoice_number", sa.String(length=80), nullable=False),
        sa.Column("student_id", sa.UUID(), nullable=False),
        sa.Column("fee_structure_id", sa.UUID(), nullable=False),
        sa.Column("department_id", sa.UUID(), nullable=True),
        sa.Column("total_amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("paid_amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("balance_amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=False),
        sa.Column("idempotency_key", sa.String(length=150), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["department_id"], ["organizational_units.id"], name=op.f("fk_student_fee_invoices_department_id_organizational_units"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["fee_structure_id"], ["fee_structures.id"], name=op.f("fk_student_fee_invoices_fee_structure_id_fee_structures"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["student_id"], ["students.id"], name=op.f("fk_student_fee_invoices_student_id_students"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_student_fee_invoices")),
        sa.UniqueConstraint("idempotency_key", name="uq_student_fee_invoices_idem"),
        sa.UniqueConstraint("invoice_number", name="uq_student_fee_invoices_number"),
    )
    op.create_index(op.f("ix_student_fee_invoices_id"), "student_fee_invoices", ["id"], unique=False)
    op.create_index(op.f("ix_student_fee_invoices_invoice_number"), "student_fee_invoices", ["invoice_number"], unique=True)
    op.create_index("ix_fee_invoices_student_status", "student_fee_invoices", ["student_id", "status"], unique=False)

    # 11. fee_payments
    op.create_table(
        "fee_payments",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("receipt_number", sa.String(length=80), nullable=False),
        sa.Column("invoice_id", sa.UUID(), nullable=False),
        sa.Column("student_id", sa.UUID(), nullable=False),
        sa.Column("amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("payment_method", sa.String(length=30), nullable=False),
        sa.Column("transaction_ref", sa.String(length=120), nullable=True),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("collected_by_id", sa.UUID(), nullable=True),
        sa.Column("verified_by_id", sa.UUID(), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("refund_reason", sa.Text(), nullable=True),
        sa.Column("idempotency_key", sa.String(length=150), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["collected_by_id"], ["users.id"], name=op.f("fk_fee_payments_collected_by_id_users"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["invoice_id"], ["student_fee_invoices.id"], name=op.f("fk_fee_payments_invoice_id_student_fee_invoices"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["student_id"], ["students.id"], name=op.f("fk_fee_payments_student_id_students"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["verified_by_id"], ["users.id"], name=op.f("fk_fee_payments_verified_by_id_users"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_fee_payments")),
        sa.UniqueConstraint("idempotency_key", name="uq_fee_payments_idem"),
        sa.UniqueConstraint("receipt_number", name="uq_fee_payments_receipt"),
    )
    op.create_index(op.f("ix_fee_payments_id"), "fee_payments", ["id"], unique=False)
    op.create_index(op.f("ix_fee_payments_receipt_number"), "fee_payments", ["receipt_number"], unique=True)
    op.create_index(op.f("ix_fee_payments_invoice_id"), "fee_payments", ["invoice_id"], unique=False)


def downgrade() -> None:
    """Downgrade schema for Phase 7."""
    op.drop_table("fee_payments")
    op.drop_table("student_fee_invoices")
    op.drop_table("fee_structures")
    op.drop_table("exam_marks")
    op.drop_table("exam_registrations")
    op.drop_table("exam_schedules")
    op.drop_table("attendance_records")
    op.drop_table("attendance_sessions")
    op.drop_table("timetable_slots")
    op.drop_table("course_enrollments")
    op.drop_table("course_offerings")
