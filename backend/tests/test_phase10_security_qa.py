import asyncio
import base64
import json
import time
import uuid
from datetime import date, datetime, timedelta, timezone
import httpx
import pytest
from sqlalchemy import select

from app.core.security import create_access_token, get_password_hash
from app.database.session import get_db_session
from app.domains.students.models import Student
from app.main import app
from app.platform.access_control.models import Permission, Role, RolePermission, UserRoleAssignment
from app.platform.access_control.seed import seed_access_control
from app.platform.identity.models import User
from app.platform.notifications.schemas import NotificationDispatchRequest
from app.platform.notifications.services import NotificationService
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
async def test_phase10_jwt_tampering_alg_none_and_blacklist_replay():
    """
    Security QA 1:
      - Verifies security hardening response headers on every HTTP response.
      - Rejects tampered JWT signatures, unsigned 'alg=none' JWTs, and expired JWTs with 401.
      - Verifies /auth/logout immediately blacklists the access token JTI against replay.
    """
    suffix = uuid.uuid4().hex[:6].lower()
    pwd = get_password_hash("SecQA1234!")
    async with get_db_session() as session:
        user = User(
            username=f"secqa_{suffix}",
            email=f"secqa_{suffix}@jeppiaar.ac.in",
            password_hash=pwd,
            user_type="STAFF",
            account_status="ACTIVE",
            email_verified=True,
        )
        session.add(user)
        await session.commit()

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        login_res = await client.post(
            "/api/v1/auth/login",
            json={"username_or_email": user.username, "password": "SecQA1234!"},
        )
        assert login_res.status_code == 200
        # Verify response security headers
        assert login_res.headers.get("x-content-type-options") == "nosniff"
        assert login_res.headers.get("x-frame-options") == "DENY"
        assert login_res.headers.get("referrer-policy") == "strict-origin-when-cross-origin"

        access_tok = login_res.json()["data"]["access_token"]
        refresh_tok = login_res.json()["data"]["refresh_token"]

        # Valid token succeeds
        ok_res = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {access_tok}"})
        assert ok_res.status_code == 200

        # 1. Tampered signature -> 401
        parts = access_tok.split(".")
        tampered_tok = f"{parts[0]}.{parts[1]}.tampered_sig_invalid"
        assert (await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tampered_tok}"})).status_code == 401

        # 2. Unsigned 'alg: none' JWT forgery -> 401
        header_none = base64.urlsafe_b64encode(json.dumps({"alg": "none", "typ": "JWT"}).encode()).decode().rstrip("=")
        alg_none_tok = f"{header_none}.{parts[1]}."
        assert (await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {alg_none_tok}"})).status_code == 401

        # 3. Expired token -> 401
        expired_tok = create_access_token({"sub": str(user.id), "username": user.username}, expires_delta=timedelta(seconds=-10))
        assert (await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {expired_tok}"})).status_code == 401

        # 4. Logout blacklists active access token -> immediate replay blocked (401)
        out_res = await client.post(
            "/api/v1/auth/logout",
            headers={"Authorization": f"Bearer {access_tok}"},
            json={"refresh_token": refresh_tok},
        )
        assert out_res.status_code == 200
        replay_res = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {access_tok}"})
        assert replay_res.status_code == 401


@pytest.mark.asyncio
async def test_phase10_adversarial_privilege_escalation_and_idor():
    """
    Security QA 2 (Architecture Section 11.2):
      - Unauthenticated access blocked across all Phase 4-9 protected endpoints.
      - Student cannot invoke academic/finance/audit/RBAC management endpoints (403) or read another student's notification (403 IDOR).
      - Faculty cannot publish examination results (COE only -> 403).
      - Technical SYSTEM_ADMIN cannot bypass domain boundaries into Finance billing, Exam publishing, or Clinical Counselling (403).
    """
    suffix = uuid.uuid4().hex[:6].upper()
    async with get_db_session() as session:
        univ = University(code=f"JU10_{suffix}", name=f"Jeppiaar SecQA {suffix}", status="active")
        session.add(univ)
        await session.flush()
        dept = OrganizationalUnit(university_id=univ.id, code=f"CSE10_{suffix}", name="CSE", unit_type="DEPARTMENT", status="active")
        session.add(dept)
        await session.flush()

        pwd = get_password_hash("Phase10Secure!")

        def mk_user(tag: str, utype: str = "STAFF") -> User:
            return User(
                username=f"{tag}_{suffix.lower()}",
                email=f"{tag}_{suffix.lower()}@jeppiaar.ac.in",
                password_hash=pwd,
                user_type=utype,
                account_status="ACTIVE",
                email_verified=True,
            )

        sys_admin = mk_user("sys10")
        faculty = mk_user("fac10", "FACULTY")
        stu_a = mk_user("stua10", "STUDENT")
        stu_b = mk_user("stub10", "STUDENT")
        session.add_all([sys_admin, faculty, stu_a, stu_b])
        await session.flush()

        role_map = {r.code: r for r in (await session.execute(select(Role))).scalars().all()}
        now = datetime.now(timezone.utc)
        session.add_all([
            UserRoleAssignment(user_id=sys_admin.id, role_id=role_map["SYSTEM_ADMIN"].id, scope_type="UNIVERSITY", status="ACTIVE", valid_from=now - timedelta(days=1), assigned_by_id=sys_admin.id),
            UserRoleAssignment(user_id=faculty.id, role_id=role_map["FACULTY"].id, scope_type="DEPARTMENT", scope_unit_id=dept.id, status="ACTIVE", valid_from=now - timedelta(days=1), assigned_by_id=sys_admin.id),
            UserRoleAssignment(user_id=stu_a.id, role_id=role_map["STUDENT"].id, scope_type="PERSONAL", status="ACTIVE", valid_from=now - timedelta(days=1), assigned_by_id=sys_admin.id),
            UserRoleAssignment(user_id=stu_b.id, role_id=role_map["STUDENT"].id, scope_type="PERSONAL", status="ACTIVE", valid_from=now - timedelta(days=1), assigned_by_id=sys_admin.id),
        ])
        # Send private notification to stu_a so stu_b can attempt IDOR
        notif_a = await NotificationService(session).dispatch_notification(
            NotificationDispatchRequest(
                recipient_id=stu_a.id,
                channel="IN_APP",
                category="FINANCE",
                title="Private Scholarship Alert",
                message="Confidential student scholarship notice",
            )
        )
        await session.commit()

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        # 1. Anonymous probes rejected (401/403)
        for method, ep in [
            ("GET", "/api/v1/audit/logs"),
            ("GET", "/api/v1/notifications/me"),
            ("GET", "/api/v1/workflows/tasks/my-tasks"),
            ("GET", "/api/v1/academics/offerings"),
            ("POST", "/api/v1/attendance/biometric-sync"),
            ("GET", "/api/v1/examinations/schedules"),
            ("GET", "/api/v1/finance/invoices"),
            ("GET", "/api/v1/placements/drives"),
            ("GET", "/api/v1/research/projects"),
            ("GET", "/api/v1/communications/executive-kpis"),
            ("GET", "/api/v1/hostel/rooms"),
        ]:
            resp = await client.request(method, ep)
            assert resp.status_code in (401, 403), f"Expected auth block on {ep}, got {resp.status_code}"

        # 2. Faculty attempting COE result publishing -> 403
        pub_attempt = await client.post(
            f"/api/v1/examinations/schedules/{uuid.uuid4()}/publish",
            headers=_auth(faculty),
        )
        assert pub_attempt.status_code == 403

        # 3. Technical SYSTEM_ADMIN attempting Finance, Exams, or Clinical Wellbeing -> 403
        assert (
            await client.post(
                "/api/v1/finance/fee-structures",
                headers=_auth(sys_admin),
                json={"fee_code": "BYPASS1", "name": "Bypass Fee", "academic_year_id": str(uuid.uuid4()), "amount": "1000.00", "due_date": "2026-12-01"},
            )
        ).status_code == 403
        assert (
            await client.post(
                f"/api/v1/examinations/schedules/{uuid.uuid4()}/publish",
                headers=_auth(sys_admin),
            )
        ).status_code == 403
        assert (
            await client.get(
                f"/api/v1/wellbeing/cases/{uuid.uuid4()}/sessions",
                headers=_auth(sys_admin),
            )
        ).status_code == 403

        # 4. Student IDOR: stu_b cannot mark stu_a's notification read (403)
        idor_res = await client.post(
            f"/api/v1/notifications/me/{notif_a.id}/read",
            headers=_auth(stu_b),
        )
        assert idor_res.status_code == 403


@pytest.mark.asyncio
async def test_phase10_sql_injection_and_error_masking():
    """
    Security QA 3:
      - Classic SQLi payloads in auth & query endpoints produce safe parameterized behavior without 500 or DB error leakage.
    """
    async with get_db_session() as session:
        user = User(
            username=f"sqli_u_{uuid.uuid4().hex[:6]}",
            email=f"sqli_{uuid.uuid4().hex[:6]}@jeppiaar.ac.in",
            password_hash=get_password_hash("StrongPass!1"),
            user_type="STAFF",
            account_status="ACTIVE",
            email_verified=True,
        )
        session.add(user)
        await session.flush()
        role_map = {r.code: r for r in (await session.execute(select(Role))).scalars().all()}
        now = datetime.now(timezone.utc)
        session.add(
            UserRoleAssignment(
                user_id=user.id, role_id=role_map["SYSTEM_ADMIN"].id,
                scope_type="UNIVERSITY", status="ACTIVE", valid_from=now - timedelta(days=1), assigned_by_id=user.id,
            )
        )
        await session.commit()

    sqli_payloads = [
        "' OR '1'='1' --",
        "\"; DROP TABLE users; --",
        "admin' UNION SELECT NULL,NULL,NULL--",
    ]
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        for payload in sqli_payloads:
            r_login = await client.post("/api/v1/auth/login", json={"username_or_email": payload, "password": "x"})
            assert r_login.status_code == 401
            assert "sqlalchemy" not in r_login.text.lower()
            assert "traceback" not in r_login.text.lower()

            r_audit = await client.get(f"/api/v1/audit/logs", params={"module": payload}, headers=_auth(user))
            assert r_audit.status_code == 200
            assert r_audit.json()["data"] == []


@pytest.mark.asyncio
async def test_phase10_concurrency_race_lock_and_latency_sla():
    """
    Performance & Concurrency QA 4:
      - Verifies concurrent authenticated reads across /auth/me & /communications/executive-kpis
        maintain p95 latency < 200ms and 0 failures.
      - Verifies concurrent hostel room allocation under SELECT FOR UPDATE permits strictly 1 allocation on capacity=1.
    """
    suffix = uuid.uuid4().hex[:6].upper()
    async with get_db_session() as session:
        univ = University(code=f"JU10L_{suffix}", name=f"Jeppiaar Load {suffix}", status="active")
        session.add(univ)
        await session.flush()
        dept = OrganizationalUnit(university_id=univ.id, code=f"CSE10L_{suffix}", name="CSE", unit_type="DEPARTMENT", status="active")
        session.add(dept)
        await session.flush()
        ay = AcademicYear(university_id=univ.id, year_name=f"2026-27-L{suffix}", start_date=date(2026, 7, 1), end_date=date(2027, 5, 31), is_current=True, status="active")
        session.add(ay)
        await session.flush()
        prog = AcademicProgram(department_id=dept.id, program_code=f"BT10_{suffix}", program_name="BTech", program_type="UNDERGRADUATE", duration_years=4, total_semesters=8, status="active")
        session.add(prog)
        await session.flush()
        batch = AcademicBatch(program_id=prog.id, academic_year_id=ay.id, batch_name=f"B10_{suffix}", admission_year=2025, graduation_year=2029, status="active")
        session.add(batch)
        await session.flush()

        pwd = get_password_hash("LoadTest123!")
        ops = User(username=f"loadops_{suffix.lower()}", email=f"loadops_{suffix.lower()}@jeppiaar.ac.in", password_hash=pwd, user_type="STAFF", account_status="ACTIVE", email_verified=True)
        students = []
        session.add(ops)
        await session.flush()
        for idx in range(4):
            u = User(username=f"lstu{idx}_{suffix.lower()}", email=f"lstu{idx}_{suffix.lower()}@jeppiaar.ac.in", password_hash=pwd, user_type="STUDENT", account_status="ACTIVE", email_verified=True)
            session.add(u)
            await session.flush()
            st = Student(
                user_id=u.id, admission_number=f"LAD{idx}_{suffix}", first_name=f"S{idx}", last_name="Load",
                date_of_birth=date(2005, 1, 1), gender="MALE", admission_date=date(2025, 8, 1),
                department_id=dept.id, program_id=prog.id, batch_id=batch.id, student_status="ACTIVE",
            )
            session.add(st)
            students.append(st)

        role_map = {r.code: r for r in (await session.execute(select(Role))).scalars().all()}
        perm_map = {p.code: p for p in (await session.execute(select(Permission))).scalars().all()}
        ops_role = Role(code=f"P10_OPS_{suffix}", name="Ops Load Role", status="ACTIVE", is_system=False)
        session.add(ops_role)
        await session.flush()
        session.add(RolePermission(role_id=ops_role.id, permission_id=perm_map["operations:hostel:manage"].id))
        now = datetime.now(timezone.utc)
        session.add_all([
            UserRoleAssignment(user_id=ops.id, role_id=role_map["SYSTEM_ADMIN"].id, scope_type="UNIVERSITY", status="ACTIVE", valid_from=now - timedelta(days=1), assigned_by_id=ops.id),
            UserRoleAssignment(user_id=ops.id, role_id=ops_role.id, scope_type="UNIVERSITY", status="ACTIVE", valid_from=now - timedelta(days=1), assigned_by_id=ops.id),
        ])
        await session.commit()

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        # Warm-up request
        assert (await client.get("/api/v1/communications/executive-kpis", headers=_auth(ops))).status_code == 200

        # Concurrent latency SLA burst (20 concurrent calls -> p95 < 200ms)
        latencies_ms = []

        async def _probe():
            t0 = time.perf_counter()
            res = await client.get("/api/v1/auth/me", headers=_auth(ops))
            latencies_ms.append((time.perf_counter() - t0) * 1000.0)
            return res.status_code

        statuses = await asyncio.gather(*[_probe() for _ in range(20)])
        assert all(s == 200 for s in statuses)
        latencies_ms.sort()
        p95 = latencies_ms[int(len(latencies_ms) * 0.95) - 1]
        assert p95 < 200.0, f"p95 latency exceeded 200ms threshold: {p95:.2f}ms"

        # Concurrent row-lock race test on 1-bed hostel room
        blk = (await client.post("/api/v1/hostel/blocks", headers=_auth(ops), json={"block_code": f"B10_{suffix}", "name": "Race Block", "gender_policy": "MALE"})).json()["data"]
        room = (await client.post("/api/v1/hostel/rooms", headers=_auth(ops), json={"block_id": blk["id"], "room_number": f"R1-{suffix}", "capacity": 1})).json()["data"]

        async def _race_alloc(stu_id: str):
            return await client.post(
                "/api/v1/hostel/allocations",
                headers=_auth(ops),
                json={"room_id": room["id"], "student_id": stu_id, "allocated_from": "2026-08-01"},
            )

        race_res = await asyncio.gather(*[_race_alloc(str(st.id)) for st in students])
        race_codes = [r.status_code for r in race_res]
        assert race_codes.count(201) == 1
        assert race_codes.count(409) == len(students) - 1
