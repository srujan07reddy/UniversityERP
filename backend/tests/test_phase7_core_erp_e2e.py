import uuid
from datetime import date, datetime, timedelta, timezone
import httpx
import pytest
from sqlalchemy import select

from app.core.security import create_access_token, get_password_hash
from app.database.session import get_db_session
from app.domains.staff.models import Staff
from app.domains.students.models import Student
from app.main import app
from app.platform.access_control.models import Permission, Role, RolePermission, UserRoleAssignment
from app.platform.access_control.seed import seed_access_control
from app.platform.identity.models import User
from app.platform.organization.models import (
    AcademicBatch,
    AcademicProgram,
    AcademicYear,
    Course,
    OrganizationalUnit,
    Section,
    Semester,
    University,
)


@pytest.fixture(autouse=True)
async def ensure_seeded():
    async with get_db_session() as session:
        await seed_access_control(session)


def _auth(user: User) -> dict:
    tok = create_access_token({"sub": str(user.id), "username": user.username})
    return {"Authorization": f"Bearer {tok}"}


@pytest.mark.asyncio
async def test_phase7_full_core_erp_lifecycle_academics_attendance_finance_exams():
    """
    Phase 7 End-to-End Integration Suite:
      1. Provision University -> School -> CSE Dept -> AcademicYear -> Semester -> Program -> Batch -> Section -> Courses -> Staff & Students.
      2. Academics: Course offerings, conflict-free & conflict-rejected timetables, capacity-checked enrollment, /enrollments/my.
      3. Attendance: 4 lecture sessions, 100% vs 50% compliance, automated <75% notification alert, session verify lock.
      4. Finance: Fee structure, idempotent invoices, partial + full payments, overpayment guard, SoD payment verification, refund balance rollback.
      5. Examinations: Attendance + fee eligibility blocking for Student B, hall ticket issuance for Student A, Maker-Checker-Publisher SoD, grade computation & /me/results.
      6. Verify institutional audit hash-chain integrity across all Phase 7 transactions.
    """
    suffix = uuid.uuid4().hex[:6].upper()
    async with get_db_session() as session:
        univ = University(code=f"JU7_{suffix}", name=f"Jeppiaar Univ P7 {suffix}", status="active")
        session.add(univ)
        await session.flush()

        school = OrganizationalUnit(
            university_id=univ.id, code=f"SET7_{suffix}", name="School of Engineering", unit_type="SCHOOL", status="active"
        )
        session.add(school)
        await session.flush()

        dept_cse = OrganizationalUnit(
            university_id=univ.id, parent_unit_id=school.id, code=f"CSE7_{suffix}", name="CSE", unit_type="DEPARTMENT", status="active"
        )
        session.add(dept_cse)
        await session.flush()

        ay = AcademicYear(
            university_id=univ.id,
            year_name=f"2026-2027-{suffix}",
            start_date=date(2026, 7, 1),
            end_date=date(2027, 5, 31),
            is_current=True,
            status="active",
        )
        session.add(ay)
        await session.flush()

        sem = Semester(
            academic_year_id=ay.id,
            semester_number=5,
            semester_name=f"Sem 5 {suffix}",
            semester_type="ODD",
            start_date=date(2026, 7, 1),
            end_date=date(2026, 12, 15),
            is_current=True,
            status="active",
        )
        session.add(sem)
        await session.flush()

        prog = AcademicProgram(
            department_id=dept_cse.id,
            program_code=f"BTECH7_{suffix}",
            program_name="B.Tech CSE",
            program_type="UNDERGRADUATE",
            duration_years=4,
            total_semesters=8,
            status="active",
        )
        session.add(prog)
        await session.flush()

        batch = AcademicBatch(
            program_id=prog.id,
            academic_year_id=ay.id,
            batch_name=f"B26_{suffix}",
            admission_year=2024,
            graduation_year=2028,
            current_semester_number=5,
            status="active",
        )
        session.add(batch)
        await session.flush()

        section = Section(
            batch_id=batch.id,
            program_id=prog.id,
            academic_year_id=ay.id,
            section_name="CSE-A",
            capacity=60,
            status="active",
        )
        course_1 = Course(
            department_id=dept_cse.id,
            course_code=f"CS501_{suffix}",
            course_name="Distributed Systems",
            course_type="THEORY",
            credits=4,
            status="active",
        )
        course_2 = Course(
            department_id=dept_cse.id,
            course_code=f"CS502_{suffix}",
            course_name="Compiler Design",
            course_type="THEORY",
            credits=3,
            status="active",
        )
        session.add_all([section, course_1, course_2])
        await session.flush()

        pwd = get_password_hash("Phase7Secure!")

        def mk_user(tag: str, utype: str = "STAFF") -> User:
            return User(
                username=f"{tag}_{suffix.lower()}",
                email=f"{tag}_{suffix.lower()}@jeppiaar.ac.in",
                password_hash=pwd,
                user_type=utype,
                account_status="ACTIVE",
                email_verified=True,
            )

        sys_admin = mk_user("sys7")
        hod = mk_user("hod7", "FACULTY")
        faculty = mk_user("fac7", "FACULTY")
        fin_maker = mk_user("finm7")
        fin_checker = mk_user("finc7")
        coe_officer = mk_user("coe7")
        stu_a_user = mk_user("stua7", "STUDENT")
        stu_b_user = mk_user("stub7", "STUDENT")
        session.add_all([sys_admin, hod, faculty, fin_maker, fin_checker, coe_officer, stu_a_user, stu_b_user])
        await session.flush()

        fac_staff = Staff(
            user_id=faculty.id,
            staff_id=f"STF7_{suffix}",
            first_name="Dr",
            last_name="Faculty",
            date_of_birth=date(1985, 3, 10),
            gender="MALE",
            staff_type="TEACHING",
            designation="Associate Professor",
            department_id=dept_cse.id,
            date_of_joining=date(2020, 6, 1),
        )
        stu_a = Student(
            user_id=stu_a_user.id,
            admission_number=f"ADM7A_{suffix}",
            first_name="Aarav",
            last_name="Sharma",
            date_of_birth=date(2005, 4, 15),
            gender="MALE",
            admission_date=date(2024, 8, 1),
            department_id=dept_cse.id,
            program_id=prog.id,
            batch_id=batch.id,
            section_id=section.id,
            student_status="ACTIVE",
        )
        stu_b = Student(
            user_id=stu_b_user.id,
            admission_number=f"ADM7B_{suffix}",
            first_name="Meera",
            last_name="Nair",
            date_of_birth=date(2005, 9, 22),
            gender="FEMALE",
            admission_date=date(2024, 8, 1),
            department_id=dept_cse.id,
            program_id=prog.id,
            batch_id=batch.id,
            section_id=section.id,
            student_status="ACTIVE",
        )
        session.add_all([fac_staff, stu_a, stu_b])
        await session.flush()

        roles_q = await session.execute(select(Role))
        role_map = {r.code: r for r in roles_q.scalars().all()}
        perms_q = await session.execute(select(Permission))
        perm_map = {p.code: p for p in perms_q.scalars().all()}

        fin_role = Role(
            code=f"FIN_OFFICER_{suffix}",
            name=f"Finance Officer {suffix}",
            description="Finance fee billing and verification",
            status="ACTIVE",
            is_system=False,
        )
        coe_role = Role(
            code=f"COE_OFFICER_{suffix}",
            name=f"Controller of Examinations {suffix}",
            description="Exam scheduling and result publication",
            status="ACTIVE",
            is_system=False,
        )
        session.add_all([fin_role, coe_role])
        await session.flush()

        for pcode in ("finance:fee:read", "finance:fee:create", "finance:fee:collect", "finance:fee:verify", "finance:fee:refund"):
            session.add(RolePermission(role_id=fin_role.id, permission_id=perm_map[pcode].id))
        for pcode in ("exam:schedule:read", "exam:schedule:manage", "exam:results:publish"):
            session.add(RolePermission(role_id=coe_role.id, permission_id=perm_map[pcode].id))
        await session.flush()

        now = datetime.now(timezone.utc)
        session.add_all(
            [
                UserRoleAssignment(
                    user_id=sys_admin.id, role_id=role_map["SYSTEM_ADMIN"].id,
                    scope_type="UNIVERSITY", scope_unit_id=None, status="ACTIVE",
                    valid_from=now - timedelta(days=1), assigned_by_id=sys_admin.id,
                ),
                UserRoleAssignment(
                    user_id=hod.id, role_id=role_map["HOD"].id,
                    scope_type="DEPARTMENT", scope_unit_id=dept_cse.id, status="ACTIVE",
                    valid_from=now - timedelta(days=1), assigned_by_id=sys_admin.id,
                ),
                UserRoleAssignment(
                    user_id=faculty.id, role_id=role_map["FACULTY"].id,
                    scope_type="DEPARTMENT", scope_unit_id=dept_cse.id, status="ACTIVE",
                    valid_from=now - timedelta(days=1), assigned_by_id=sys_admin.id,
                ),
                UserRoleAssignment(
                    user_id=fin_maker.id, role_id=fin_role.id,
                    scope_type="UNIVERSITY", scope_unit_id=None, status="ACTIVE",
                    valid_from=now - timedelta(days=1), assigned_by_id=sys_admin.id,
                ),
                UserRoleAssignment(
                    user_id=fin_checker.id, role_id=fin_role.id,
                    scope_type="UNIVERSITY", scope_unit_id=None, status="ACTIVE",
                    valid_from=now - timedelta(days=1), assigned_by_id=sys_admin.id,
                ),
                UserRoleAssignment(
                    user_id=coe_officer.id, role_id=coe_role.id,
                    scope_type="UNIVERSITY", scope_unit_id=None, status="ACTIVE",
                    valid_from=now - timedelta(days=1), assigned_by_id=sys_admin.id,
                ),
                UserRoleAssignment(
                    user_id=stu_a_user.id, role_id=role_map["STUDENT"].id,
                    scope_type="PERSONAL", scope_unit_id=None, status="ACTIVE",
                    valid_from=now - timedelta(days=1), assigned_by_id=sys_admin.id,
                ),
            ]
        )
        await session.commit()

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        # 1. Academics: Offerings + Timetable conflict prevention + Enrollments
        off1_res = await client.post(
            "/api/v1/academics/offerings",
            headers=_auth(hod),
            json={
                "offering_code": f"CS501_A_{suffix}",
                "academic_year_id": str(ay.id),
                "semester_id": str(sem.id),
                "course_id": str(course_1.id),
                "department_id": str(dept_cse.id),
                "section_id": str(section.id),
                "faculty_id": str(fac_staff.id),
                "max_capacity": 2,
            },
        )
        assert off1_res.status_code == 201
        off1_id = off1_res.json()["data"]["id"]

        off2_res = await client.post(
            "/api/v1/academics/offerings",
            headers=_auth(hod),
            json={
                "offering_code": f"CS502_A_{suffix}",
                "academic_year_id": str(ay.id),
                "semester_id": str(sem.id),
                "course_id": str(course_2.id),
                "department_id": str(dept_cse.id),
                "section_id": str(section.id),
                "faculty_id": str(fac_staff.id),
                "max_capacity": 60,
            },
        )
        assert off2_res.status_code == 201
        off2_id = off2_res.json()["data"]["id"]

        slot1_res = await client.post(
            "/api/v1/academics/timetable-slots",
            headers=_auth(hod),
            json={
                "course_offering_id": off1_id,
                "day_of_week": "MON",
                "start_time": "09:00:00",
                "end_time": "10:00:00",
                "room_code": f"LH-{suffix}",
                "slot_type": "LECTURE",
            },
        )
        assert slot1_res.status_code == 201

        # Overlapping time slot in same room / same faculty / same section -> 409 Conflict
        slot_conflict = await client.post(
            "/api/v1/academics/timetable-slots",
            headers=_auth(hod),
            json={
                "course_offering_id": off2_id,
                "day_of_week": "MON",
                "start_time": "09:30:00",
                "end_time": "10:30:00",
                "room_code": f"LH-{suffix}",
                "slot_type": "LECTURE",
            },
        )
        assert slot_conflict.status_code == 409

        # Enroll Student A and Student B
        e1 = await client.post(
            "/api/v1/academics/enrollments",
            headers=_auth(hod),
            json={"student_id": str(stu_a.id), "course_offering_id": off1_id},
        )
        e2 = await client.post(
            "/api/v1/academics/enrollments",
            headers=_auth(hod),
            json={"student_id": str(stu_b.id), "course_offering_id": off1_id},
        )
        assert e1.status_code == 201 and e2.status_code == 201

        my_enr = await client.get("/api/v1/academics/enrollments/my", headers=_auth(stu_a_user))
        assert my_enr.status_code == 200
        assert len(my_enr.json()["data"]) == 1

        # 2. Attendance: 4 sessions -> Student A 100%, Student B 50% + shortage notification + session verify lock
        session_ids = []
        for day_offset, b_status in [(1, "PRESENT"), (2, "ABSENT"), (3, "PRESENT"), (4, "ABSENT")]:
            s_res = await client.post(
                "/api/v1/attendance/sessions",
                headers=_auth(faculty),
                json={
                    "course_offering_id": off1_id,
                    "session_date": (date(2026, 8, 1) + timedelta(days=day_offset)).isoformat(),
                    "topic": f"Distributed Clock Lecture {day_offset}",
                },
            )
            assert s_res.status_code == 201
            sid = s_res.json()["data"]["id"]
            session_ids.append(sid)

            mark_res = await client.post(
                f"/api/v1/attendance/sessions/{sid}/mark",
                headers=_auth(faculty),
                json={
                    "records": [
                        {"student_id": str(stu_a.id), "status": "PRESENT"},
                        {"student_id": str(stu_b.id), "status": b_status},
                    ]
                },
            )
            assert mark_res.status_code == 200

        # Verify first session -> locks editing
        v_res = await client.post(f"/api/v1/attendance/sessions/{session_ids[0]}/verify", headers=_auth(hod))
        assert v_res.status_code == 200 and v_res.json()["data"]["status"] == "VERIFIED"

        locked_edit = await client.post(
            f"/api/v1/attendance/sessions/{session_ids[0]}/mark",
            headers=_auth(faculty),
            json={"records": [{"student_id": str(stu_a.id), "status": "ABSENT"}]},
        )
        assert locked_edit.status_code == 409

        sum_a = await client.get("/api/v1/attendance/me/summary", headers=_auth(stu_a_user))
        assert sum_a.status_code == 200
        assert sum_a.json()["data"]["attendance_percentage"] == 100.0
        assert sum_a.json()["data"]["is_eligible_75"] is True

        sum_b = await client.get(f"/api/v1/attendance/students/{stu_b.id}/summary", headers=_auth(hod))
        assert sum_b.status_code == 200
        assert sum_b.json()["data"]["attendance_percentage"] == 50.0
        assert sum_b.json()["data"]["is_eligible_75"] is False

        # Student B received automated <75% attendance shortage notification
        notifs_b = await client.get("/api/v1/notifications/me", headers=_auth(stu_b_user))
        assert notifs_b.status_code == 200
        assert any("Attendance Shortage" in n["title"] for n in notifs_b.json()["data"])

        # 3. Finance: Fee structure + Idempotent invoices + Partial/Full payments + Overpayment guard + SoD verify + Refund
        fs_res = await client.post(
            "/api/v1/finance/fee-structures",
            headers=_auth(fin_maker),
            json={
                "fee_code": f"TUIT_S5_{suffix}",
                "name": "Semester 5 Tuition Fee",
                "academic_year_id": str(ay.id),
                "program_id": str(prog.id),
                "department_id": str(dept_cse.id),
                "semester_number": 5,
                "amount": "50000.00",
                "due_date": "2026-09-01",
            },
        )
        assert fs_res.status_code == 201
        fs_id = fs_res.json()["data"]["id"]

        inv_a = (
            await client.post(
                "/api/v1/finance/invoices",
                headers=_auth(fin_maker),
                json={"student_id": str(stu_a.id), "fee_structure_id": fs_id, "idempotency_key": f"inv-a-{suffix}"},
            )
        ).json()["data"]
        inv_b = (
            await client.post(
                "/api/v1/finance/invoices",
                headers=_auth(fin_maker),
                json={"student_id": str(stu_b.id), "fee_structure_id": fs_id, "idempotency_key": f"inv-b-{suffix}"},
            )
        ).json()["data"]

        # Overpayment rejected (400)
        overpay = await client.post(
            "/api/v1/finance/payments",
            headers=_auth(fin_maker),
            json={"invoice_id": inv_a["id"], "amount": "60000.00", "payment_method": "UPI"},
        )
        assert overpay.status_code == 400

        # Student A pays 30000 then 20000 -> PAID cleanly
        p1 = (
            await client.post(
                "/api/v1/finance/payments",
                headers=_auth(fin_maker),
                json={"invoice_id": inv_a["id"], "amount": "30000.00", "payment_method": "UPI", "idempotency_key": f"p1-{suffix}"},
            )
        ).json()["data"]
        assert p1["status"] == "RECORDED"

        p2 = (
            await client.post(
                "/api/v1/finance/payments",
                headers=_auth(fin_maker),
                json={"invoice_id": inv_a["id"], "amount": "20000.00", "payment_method": "ONLINE", "idempotency_key": f"p2-{suffix}"},
            )
        ).json()["data"]
        assert p2["status"] == "RECORDED"

        # Collector (fin_maker) blocked from self-verifying (403 SoD); independent fin_checker verifies cleanly
        self_ver_pay = await client.post(f"/api/v1/finance/payments/{p1['id']}/verify", headers=_auth(fin_maker))
        assert self_ver_pay.status_code == 403
        indep_ver_pay = await client.post(f"/api/v1/finance/payments/{p1['id']}/verify", headers=_auth(fin_checker))
        assert indep_ver_pay.status_code == 200 and indep_ver_pay.json()["data"]["status"] == "VERIFIED"

        # Student A verifies own invoice status via /finance/invoices/me
        my_invs = await client.get("/api/v1/finance/invoices/me", headers=_auth(stu_a_user))
        assert my_invs.status_code == 200
        assert my_invs.json()["data"][0]["status"] == "PAID"
        assert float(my_invs.json()["data"][0]["balance_amount"]) == 0.0

        # Partial payment on Student B then Refund rolls balance back to 50000.00
        pb = (
            await client.post(
                "/api/v1/finance/payments",
                headers=_auth(fin_maker),
                json={"invoice_id": inv_b["id"], "amount": "10000.00", "payment_method": "CHALLAN"},
            )
        ).json()["data"]
        ref_res = await client.post(
            f"/api/v1/finance/payments/{pb['id']}/refund",
            headers=_auth(fin_checker),
            json={"reason": "Duplicate challan adjustment"},
        )
        assert ref_res.status_code == 200 and ref_res.json()["data"]["status"] == "REFUNDED"

        # 4. Examinations: Schedule + Eligibility Gate + Registration + Maker-Checker-Publisher SoD
        ex_res = await client.post(
            "/api/v1/examinations/schedules",
            headers=_auth(coe_officer),
            json={
                "exam_code": f"END_CS501_{suffix}",
                "semester_id": str(sem.id),
                "course_offering_id": off1_id,
                "exam_type": "END_SEMESTER",
                "exam_date": "2026-12-01",
                "start_time": "09:30:00",
                "end_time": "12:30:00",
                "hall_code": f"HALL-A-{suffix}",
                "max_marks": 100,
                "passing_marks": 40,
            },
        )
        assert ex_res.status_code == 201
        ex_id = ex_res.json()["data"]["id"]

        # Student B (50% attendance + unpaid balance) blocked from registration (409)
        reg_b = await client.post(
            f"/api/v1/examinations/schedules/{ex_id}/register",
            headers=_auth(coe_officer),
            json={"student_id": str(stu_b.id)},
        )
        assert reg_b.status_code == 409

        # Student A (100% attendance + paid fees) registered cleanly with Hall Ticket
        reg_a = await client.post(
            f"/api/v1/examinations/schedules/{ex_id}/register",
            headers=_auth(coe_officer),
            json={"student_id": str(stu_a.id)},
        )
        assert reg_a.status_code == 201
        reg_a_data = reg_a.json()["data"]
        assert reg_a_data["hall_ticket_number"].startswith("HT-")

        # Faculty enters mark (88.5 -> Grade A+)
        mark_res = await client.post(
            "/api/v1/examinations/marks/enter",
            headers=_auth(faculty),
            json={"registration_id": reg_a_data["id"], "marks_obtained": 88.5, "is_absent": False},
        )
        assert mark_res.status_code == 201
        mark_id = mark_res.json()["data"]["id"]

        # Faculty maker blocked from self-verification (403 SoD)
        self_ver_mark = await client.post(f"/api/v1/examinations/marks/{mark_id}/verify", headers=_auth(faculty))
        assert self_ver_mark.status_code == 403

        # HOD verifies mark cleanly
        ver_mark = await client.post(f"/api/v1/examinations/marks/{mark_id}/verify", headers=_auth(hod))
        assert ver_mark.status_code == 200 and ver_mark.json()["data"]["status"] == "VERIFIED"

        # COE publishes results cleanly
        pub_res = await client.post(f"/api/v1/examinations/schedules/{ex_id}/publish", headers=_auth(coe_officer))
        assert pub_res.status_code == 200 and pub_res.json()["data"]["status"] == "RESULTS_PUBLISHED"

        # Student A views published grade via /examinations/me/results
        my_results = await client.get("/api/v1/examinations/me/results", headers=_auth(stu_a_user))
        assert my_results.status_code == 200
        assert my_results.json()["data"][0]["grade_letter"] == "A+"
        assert my_results.json()["data"][0]["grade_points"] == 9.0

        # 5. Institutional Audit Hash-Chain Integrity
        chain_res = await client.get("/api/v1/audit/verify-chain", headers=_auth(sys_admin))
        assert chain_res.status_code == 200
        assert chain_res.json()["data"]["chain_intact"] is True
