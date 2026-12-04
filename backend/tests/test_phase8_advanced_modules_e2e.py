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
    OrganizationalUnit,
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
async def test_phase8_placements_research_mentorship_isolated_wellbeing_and_campus_ops():
    """
    Phase 8 End-to-End Integration Suite:
      1. Placements: Company, Drive (min_cgpa=7.5), eligibility rejection (<7.5), application, Offer + student notification + Verification.
      2. Research & IQAC: Research grant creation, IQAC submission, SoD self-verification block (403), independent verification.
      3. Academic Mentorship vs Confidential Counselling Isolation:
         - Mentorship assignment + session recording works for faculty advisor.
         - Counselling clinical notes are accessible ONLY by the assigned counselor (403 for Dean, Admin, and even another Counselor).
      4. Campus Operations: Hostel capacity & vacate, Transport seat limit, Library book circulation & overdue fine calculation.
    """
    suffix = uuid.uuid4().hex[:6].upper()
    async with get_db_session() as session:
        univ = University(code=f"JU8_{suffix}", name=f"Jeppiaar Univ P8 {suffix}", status="active")
        session.add(univ)
        await session.flush()

        school = OrganizationalUnit(
            university_id=univ.id, code=f"SET8_{suffix}", name="Engineering School", unit_type="SCHOOL", status="active"
        )
        session.add(school)
        await session.flush()

        dept_cse = OrganizationalUnit(
            university_id=univ.id, parent_unit_id=school.id, code=f"CSE8_{suffix}", name="CSE", unit_type="DEPARTMENT", status="active"
        )
        session.add(dept_cse)
        await session.flush()

        ay = AcademicYear(
            university_id=univ.id, year_name=f"2026-2027-P8-{suffix}",
            start_date=date(2026, 7, 1), end_date=date(2027, 5, 31), is_current=True, status="active",
        )
        session.add(ay)
        await session.flush()

        prog = AcademicProgram(
            department_id=dept_cse.id, program_code=f"BTECH8_{suffix}", program_name="B.Tech CSE",
            program_type="UNDERGRADUATE", duration_years=4, total_semesters=8, status="active",
        )
        session.add(prog)
        await session.flush()

        batch = AcademicBatch(
            program_id=prog.id, academic_year_id=ay.id, batch_name=f"B26_8_{suffix}",
            admission_year=2023, graduation_year=2027, current_semester_number=7, status="active",
        )
        session.add(batch)
        await session.flush()

        pwd = get_password_hash("Phase8Secure!")

        def mk_user(tag: str, utype: str = "STAFF") -> User:
            return User(
                username=f"{tag}_{suffix.lower()}",
                email=f"{tag}_{suffix.lower()}@jeppiaar.ac.in",
                password_hash=pwd,
                user_type=utype,
                account_status="ACTIVE",
                email_verified=True,
            )

        sys_admin = mk_user("sys8")
        dean = mk_user("dean8", "FACULTY")
        ops_officer = mk_user("ops8")
        counselor_1 = mk_user("coun1_8")
        counselor_2 = mk_user("coun2_8")
        mentor_user = mk_user("ment8", "FACULTY")
        stu_a_user = mk_user("stua8", "STUDENT")
        stu_b_user = mk_user("stub8", "STUDENT")
        session.add_all([sys_admin, dean, ops_officer, counselor_1, counselor_2, mentor_user, stu_a_user, stu_b_user])
        await session.flush()

        mentor_staff = Staff(
            user_id=mentor_user.id, staff_id=f"STF8_{suffix}", first_name="Dr", last_name="Mentor",
            date_of_birth=date(1982, 5, 1), gender="FEMALE", staff_type="TEACHING",
            designation="Professor", department_id=dept_cse.id, date_of_joining=date(2018, 7, 1),
        )
        stu_a = Student(
            user_id=stu_a_user.id, admission_number=f"ADM8A_{suffix}", first_name="Rohan", last_name="Verma",
            date_of_birth=date(2004, 11, 2), gender="MALE", admission_date=date(2023, 8, 1),
            department_id=dept_cse.id, program_id=prog.id, batch_id=batch.id, student_status="ACTIVE",
        )
        stu_b = Student(
            user_id=stu_b_user.id, admission_number=f"ADM8B_{suffix}", first_name="Kavya", last_name="Rao",
            date_of_birth=date(2004, 8, 12), gender="FEMALE", admission_date=date(2023, 8, 1),
            department_id=dept_cse.id, program_id=prog.id, batch_id=batch.id, student_status="ACTIVE",
        )
        session.add_all([mentor_staff, stu_a, stu_b])
        await session.flush()

        role_map = {r.code: r for r in (await session.execute(select(Role))).scalars().all()}
        perm_map = {p.code: p for p in (await session.execute(select(Permission))).scalars().all()}

        ops_role = Role(
            code=f"P8_OPS_{suffix}", name="Phase 8 Operations & Placement Officer",
            description="Placements, Research, IQAC, Mentorship & Campus Ops", status="ACTIVE", is_system=False,
        )
        coun_role = Role(
            code=f"P8_COUNSEL_{suffix}", name="Campus Clinical Counsellor",
            description="Strictly isolated clinical wellbeing role", status="ACTIVE", is_system=False,
        )
        session.add_all([ops_role, coun_role])
        await session.flush()

        for pcode in (
            "placement:drive:read", "placement:drive:manage", "placement:offer:verify",
            "research:project:read", "research:project:manage", "research:iqac:manage",
            "mentorship:session:read", "mentorship:session:manage",
            "operations:facility:read", "operations:hostel:manage", "operations:transport:manage", "operations:library:manage",
        ):
            session.add(RolePermission(role_id=ops_role.id, permission_id=perm_map[pcode].id))
        for pcode in ("wellbeing:case:read", "wellbeing:case:manage"):
            session.add(RolePermission(role_id=coun_role.id, permission_id=perm_map[pcode].id))
        await session.flush()

        now = datetime.now(timezone.utc)
        session.add_all([
            UserRoleAssignment(user_id=sys_admin.id, role_id=role_map["SYSTEM_ADMIN"].id, scope_type="UNIVERSITY", scope_unit_id=None, status="ACTIVE", valid_from=now - timedelta(days=1), assigned_by_id=sys_admin.id),
            UserRoleAssignment(user_id=dean.id, role_id=role_map["DEAN"].id, scope_type="SCHOOL", scope_unit_id=school.id, status="ACTIVE", valid_from=now - timedelta(days=1), assigned_by_id=sys_admin.id),
            UserRoleAssignment(user_id=ops_officer.id, role_id=ops_role.id, scope_type="UNIVERSITY", scope_unit_id=None, status="ACTIVE", valid_from=now - timedelta(days=1), assigned_by_id=sys_admin.id),
            UserRoleAssignment(user_id=mentor_user.id, role_id=ops_role.id, scope_type="UNIVERSITY", scope_unit_id=None, status="ACTIVE", valid_from=now - timedelta(days=1), assigned_by_id=sys_admin.id),
            UserRoleAssignment(user_id=counselor_1.id, role_id=coun_role.id, scope_type="UNIVERSITY", scope_unit_id=None, status="ACTIVE", valid_from=now - timedelta(days=1), assigned_by_id=sys_admin.id),
            UserRoleAssignment(user_id=counselor_2.id, role_id=coun_role.id, scope_type="UNIVERSITY", scope_unit_id=None, status="ACTIVE", valid_from=now - timedelta(days=1), assigned_by_id=sys_admin.id),
        ])
        await session.commit()

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        # 1. Placements: Company + Drive (min_cgpa=7.50) + Eligibility check + Offer + Verify
        comp = (
            await client.post(
                "/api/v1/placements/companies",
                headers=_auth(ops_officer),
                json={"company_code": f"ACME_{suffix}", "name": "Acme Cloud Systems", "industry": "Software"},
            )
        ).json()["data"]
        drive = (
            await client.post(
                "/api/v1/placements/drives",
                headers=_auth(ops_officer),
                json={
                    "drive_code": f"DRV_SDE_{suffix}",
                    "company_id": comp["id"],
                    "academic_year_id": str(ay.id),
                    "role_title": "Software Engineer",
                    "ctc_lpa": "14.50",
                    "min_cgpa": "7.50",
                    "drive_date": "2026-10-15",
                },
            )
        ).json()["data"]

        # Student B (CGPA 6.80 < 7.50) rejected (409)
        low_app = await client.post(
            f"/api/v1/placements/drives/{drive['id']}/apply",
            headers=_auth(ops_officer),
            json={"student_id": str(stu_b.id), "cgpa": "6.80"},
        )
        assert low_app.status_code == 409

        # Student A (CGPA 8.90 >= 7.50) applies cleanly + Offer issued + Verified
        good_app = (
            await client.post(
                f"/api/v1/placements/drives/{drive['id']}/apply",
                headers=_auth(ops_officer),
                json={"student_id": str(stu_a.id), "cgpa": "8.90"},
            )
        ).json()["data"]
        offer = (
            await client.post(
                "/api/v1/placements/offers",
                headers=_auth(ops_officer),
                json={"application_id": good_app["id"]},
            )
        ).json()["data"]
        assert offer["status"] == "ISSUED"
        ver_offer = await client.post(f"/api/v1/placements/offers/{offer['id']}/verify", headers=_auth(ops_officer))
        assert ver_offer.status_code == 200 and ver_offer.json()["data"]["status"] == "VERIFIED"

        notifs_a = (await client.get("/api/v1/notifications/me", headers=_auth(stu_a_user))).json()["data"]
        assert any("Placement Offer" in n["title"] for n in notifs_a)

        # 2. Research & IQAC: Grant creation + IQAC evidence + SoD self-verify block
        proj_res = await client.post(
            "/api/v1/research/projects",
            headers=_auth(ops_officer),
            json={
                "project_code": f"DST_AI_{suffix}",
                "title": "Edge AI Campus Grid",
                "department_id": str(dept_cse.id),
                "pi_staff_id": str(mentor_staff.id),
                "funding_agency": "DST-SERB",
                "sanctioned_amount": "2500000.00",
                "start_date": "2026-08-01",
            },
        )
        assert proj_res.status_code == 201

        iqac = (
            await client.post(
                "/api/v1/research/iqac/records",
                headers=_auth(ops_officer),
                json={
                    "record_code": f"NAAC_C3_{suffix}",
                    "criterion_code": "C3",
                    "title": "Research Grants & Patents",
                    "department_id": str(dept_cse.id),
                    "academic_year_id": str(ay.id),
                    "score_value": "92.50",
                    "evidence_summary": "Verified DST-SERB sanction order and Scopus indexed publications.",
                },
            )
        ).json()["data"]
        assert (await client.post(f"/api/v1/research/iqac/records/{iqac['id']}/verify", headers=_auth(ops_officer))).status_code == 403
        assert (await client.post(f"/api/v1/research/iqac/records/{iqac['id']}/verify", headers=_auth(mentor_user))).json()["data"]["status"] == "VERIFIED"

        # 3. Mentorship vs Strictly Isolated Wellbeing Counselling
        assign = (
            await client.post(
                "/api/v1/mentorship/assignments",
                headers=_auth(mentor_user),
                json={"mentor_staff_id": str(mentor_staff.id), "student_id": str(stu_a.id), "academic_year_id": str(ay.id)},
            )
        ).json()["data"]
        assert (
            await client.post(
                "/api/v1/mentorship/sessions",
                headers=_auth(mentor_user),
                json={"assignment_id": assign["id"], "meeting_date": "2026-09-10", "topic": "Elective Track", "summary": "Advised Distributed Systems track"},
            )
        ).status_code == 201

        # Counsellor 1 opens confidential case & logs clinical note
        case = (
            await client.post(
                "/api/v1/wellbeing/cases",
                headers=_auth(counselor_1),
                json={"case_code": f"COUN8_{suffix}", "student_id": str(stu_a.id), "risk_level": "MODERATE"},
            )
        ).json()["data"]
        sess_res = await client.post(
            f"/api/v1/wellbeing/cases/{case['id']}/sessions",
            headers=_auth(counselor_1),
            json={"clinical_notes": "Confidential intake session note - exam anxiety support.", "follow_up_plan": "2 weeks"},
        )
        assert sess_res.status_code == 201

        # Confidentiality Isolation Verification: Dean, SYSTEM_ADMIN, AND even Counselor 2 MUST receive 403!
        assert (await client.get(f"/api/v1/wellbeing/cases/{case['id']}/sessions", headers=_auth(dean))).status_code == 403
        assert (await client.get(f"/api/v1/wellbeing/cases/{case['id']}/sessions", headers=_auth(sys_admin))).status_code == 403
        assert (await client.get(f"/api/v1/wellbeing/cases/{case['id']}/sessions", headers=_auth(counselor_2))).status_code == 403
        c1_read = await client.get(f"/api/v1/wellbeing/cases/{case['id']}/sessions", headers=_auth(counselor_1))
        assert c1_read.status_code == 200 and len(c1_read.json()["data"]) == 1

        # 4. Campus Operations: Hostel, Transport & Library
        blk = (await client.post("/api/v1/hostel/blocks", headers=_auth(ops_officer), json={"block_code": f"BH1_{suffix}", "name": "Emerald Boys Hostel", "gender_policy": "MALE"})).json()["data"]
        room = (await client.post("/api/v1/hostel/rooms", headers=_auth(ops_officer), json={"block_id": blk["id"], "room_number": f"101-{suffix}", "capacity": 1})).json()["data"]
        alloc = (await client.post("/api/v1/hostel/allocations", headers=_auth(ops_officer), json={"room_id": room["id"], "student_id": str(stu_a.id), "allocated_from": "2026-08-01"})).json()["data"]
        assert (await client.post("/api/v1/hostel/allocations", headers=_auth(ops_officer), json={"room_id": room["id"], "student_id": str(stu_b.id), "allocated_from": "2026-08-01"})).status_code == 409
        assert (await client.post(f"/api/v1/hostel/allocations/{alloc['id']}/vacate", headers=_auth(ops_officer))).json()["data"]["status"] == "VACATED"

        route = (await client.post("/api/v1/transport/routes", headers=_auth(ops_officer), json={"route_code": f"RT1_{suffix}", "route_name": "OMR Express", "vehicle_number": f"TN09-{suffix}", "seat_capacity": 1})).json()["data"]
        assert (await client.post("/api/v1/transport/passes", headers=_auth(ops_officer), json={"route_id": route["id"], "student_id": str(stu_a.id), "boarding_stop": "Sholinganallur", "valid_until": "2027-05-31"})).status_code == 201
        assert (await client.post("/api/v1/transport/passes", headers=_auth(ops_officer), json={"route_id": route["id"], "student_id": str(stu_b.id), "boarding_stop": "Navalur", "valid_until": "2027-05-31"})).status_code == 409

        book = (await client.post("/api/v1/library/books", headers=_auth(ops_officer), json={"isbn": f"978-{suffix}", "title": "Designing Data-Intensive Applications", "author": "Martin Kleppmann", "total_copies": 1})).json()["data"]
        due = date.today() + timedelta(days=7)
        loan = (await client.post("/api/v1/library/loans/issue", headers=_auth(ops_officer), json={"book_id": book["id"], "borrower_user_id": str(stu_a_user.id), "due_on": due.isoformat()})).json()["data"]
        assert (await client.post("/api/v1/library/loans/issue", headers=_auth(ops_officer), json={"book_id": book["id"], "borrower_user_id": str(stu_b_user.id), "due_on": due.isoformat()})).status_code == 409

        # Return 5 days overdue -> INR 50.00 fine & restores copy
        ret = (await client.post(f"/api/v1/library/loans/{loan['id']}/return", headers=_auth(ops_officer), json={"returned_on": (due + timedelta(days=5)).isoformat()})).json()["data"]
        assert ret["status"] == "RETURNED"
        assert float(ret["fine_amount"]) == 50.0
