import uuid
from datetime import date, datetime, timedelta, timezone
import httpx
import pytest
from sqlalchemy import select

from app.core.security import create_access_token, get_password_hash
from app.database.session import get_db_session
from app.domains.communications.tasks import run_scheduled_intelligence_reports
from app.domains.staff.models import Staff
from app.domains.students.models import Student
from app.main import app
from app.platform.access_control.models import Role, UserRoleAssignment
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
async def test_phase9_executive_kpis_biometric_sync_campaigns_and_scheduled_reports():
    """
    Phase 9 End-to-End Integration Suite:
      1. Biometric Attendance Sync: matches Staff biometric_id & Student admission_number, logs UNMATCHED, skips idempotent replays.
      2. Automated Multi-Channel Communication Campaign: targets DEPARTMENT users & delivers to /notifications/me idempotently.
      3. Scheduled Intelligence Reports: creates report definition, persists KPI ReportSnapshot via HTTP & background worker.
      4. Executive KPIs: /communications/executive-kpis aggregates cross-module live metrics accurately.
    """
    suffix = uuid.uuid4().hex[:6].upper()
    async with get_db_session() as session:
        univ = University(code=f"JU9_{suffix}", name=f"Jeppiaar Univ P9 {suffix}", status="active")
        session.add(univ)
        await session.flush()

        dept = OrganizationalUnit(
            university_id=univ.id, code=f"CSE9_{suffix}", name="CSE", unit_type="DEPARTMENT", status="active"
        )
        session.add(dept)
        await session.flush()

        ay = AcademicYear(
            university_id=univ.id, year_name=f"2026-2027-P9-{suffix}",
            start_date=date(2026, 7, 1), end_date=date(2027, 5, 31), is_current=True, status="active",
        )
        session.add(ay)
        await session.flush()

        prog = AcademicProgram(
            department_id=dept.id, program_code=f"BTECH9_{suffix}", program_name="B.Tech CSE",
            program_type="UNDERGRADUATE", duration_years=4, total_semesters=8, status="active",
        )
        session.add(prog)
        await session.flush()

        batch = AcademicBatch(
            program_id=prog.id, academic_year_id=ay.id, batch_name=f"B26_9_{suffix}",
            admission_year=2024, graduation_year=2028, current_semester_number=5, status="active",
        )
        session.add(batch)
        await session.flush()

        pwd = get_password_hash("Phase9Secure!")

        def mk_user(tag: str, utype: str = "STAFF") -> User:
            return User(
                username=f"{tag}_{suffix.lower()}",
                email=f"{tag}_{suffix.lower()}@jeppiaar.ac.in",
                password_hash=pwd,
                user_type=utype,
                account_status="ACTIVE",
                email_verified=True,
            )

        sys_admin = mk_user("sys9")
        fac_user = mk_user("fac9", "FACULTY")
        stu_user = mk_user("stu9", "STUDENT")
        session.add_all([sys_admin, fac_user, stu_user])
        await session.flush()

        bio_staff_id = f"BIO_{suffix}"
        adm_stu_id = f"ADM9_{suffix}"
        session.add(
            Staff(
                user_id=fac_user.id, staff_id=f"STF9_{suffix}", biometric_id=bio_staff_id,
                first_name="Dr", last_name="Bio", date_of_birth=date(1980, 1, 1), gender="MALE",
                staff_type="TEACHING", designation="Professor", department_id=dept.id, date_of_joining=date(2019, 1, 1),
            )
        )
        session.add(
            Student(
                user_id=stu_user.id, admission_number=adm_stu_id, first_name="Ananya", last_name="R",
                date_of_birth=date(2005, 2, 2), gender="FEMALE", admission_date=date(2024, 8, 1),
                department_id=dept.id, program_id=prog.id, batch_id=batch.id, student_status="ACTIVE",
            )
        )
        role_map = {r.code: r for r in (await session.execute(select(Role))).scalars().all()}
        now = datetime.now(timezone.utc)
        session.add(
            UserRoleAssignment(
                user_id=sys_admin.id, role_id=role_map["SYSTEM_ADMIN"].id,
                scope_type="UNIVERSITY", scope_unit_id=None, status="ACTIVE",
                valid_from=now - timedelta(days=1), assigned_by_id=sys_admin.id,
            )
        )
        await session.commit()

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        # 1. Hardware Biometric Punch Ingestion + Idempotency Replay Check
        punch_ts = datetime.now(timezone.utc).isoformat()
        sync_payload = {
            "punches": [
                {"device_code": "GATE-CSE-01", "biometric_identifier": bio_staff_id, "punch_type": "IN", "punched_at": punch_ts, "idempotency_key": f"p-stf-{suffix}"},
                {"device_code": "GATE-CSE-01", "biometric_identifier": adm_stu_id, "punch_type": "IN", "punched_at": punch_ts, "idempotency_key": f"p-stu-{suffix}"},
                {"device_code": "GATE-CSE-01", "biometric_identifier": f"UNKNOWN_{suffix}", "punch_type": "IN", "punched_at": punch_ts, "idempotency_key": f"p-unk-{suffix}"},
            ]
        }
        s1 = await client.post("/api/v1/attendance/biometric-sync", headers=_auth(sys_admin), json=sync_payload)
        assert s1.status_code == 200
        d1 = s1.json()["data"]
        assert d1["ingested_count"] == 3 and d1["matched_count"] == 2 and d1["unmatched_count"] == 1

        # Replay skips all 3 duplicates
        s2 = await client.post("/api/v1/attendance/biometric-sync", headers=_auth(sys_admin), json=sync_payload)
        assert s2.status_code == 200
        assert s2.json()["data"]["duplicates_skipped"] == 3

        # 2. Automated Broadcast Campaign to CSE Department
        camp_res = await client.post(
            "/api/v1/communications/campaigns",
            headers=_auth(sys_admin),
            json={
                "campaign_code": f"EXAM_ALERT_{suffix}",
                "title": f"Semester Timetable Published {suffix}",
                "channel": "IN_APP",
                "target_audience": "DEPARTMENT",
                "target_unit_id": str(dept.id),
                "message_body": "Check your updated classroom slots in the portal.",
                "idempotency_key": f"camp-{suffix}",
            },
        )
        assert camp_res.status_code == 201
        assert camp_res.json()["data"]["dispatched_count"] == 2

        stu_notifs = (await client.get("/api/v1/notifications/me", headers=_auth(stu_user))).json()["data"]
        assert any(f"Semester Timetable Published {suffix}" in n["title"] for n in stu_notifs)

        # 3. Scheduled Report + On-Demand Snapshot Execution
        rep_res = await client.post(
            "/api/v1/communications/reports",
            headers=_auth(sys_admin),
            json={
                "report_code": f"DAILY_KPI_{suffix}",
                "title": "Daily Executive Snapshot",
                "report_type": "EXECUTIVE_KPI",
                "cron_expression": "0 7 * * *",
            },
        )
        assert rep_res.status_code == 201
        rep_id = rep_res.json()["data"]["id"]

        snap_res = await client.post(f"/api/v1/communications/reports/{rep_id}/run", headers=_auth(sys_admin))
        assert snap_res.status_code == 201
        assert snap_res.json()["data"]["metrics_json"]["biometric_punches_logged"] >= 3

        # 4. Executive KPI Live Endpoint
        kpi_res = await client.get("/api/v1/communications/executive-kpis", headers=_auth(sys_admin))
        assert kpi_res.status_code == 200
        kpis = kpi_res.json()["data"]
        assert kpis["active_students"] >= 1
        assert kpis["active_staff"] >= 1
        assert kpis["biometric_punches_logged"] >= 3

    # Verify background worker runner executes cleanly
    executed_count = await run_scheduled_intelligence_reports()
    assert executed_count >= 1
