import uuid
from datetime import datetime, timezone
import httpx
import pytest
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token, get_password_hash
from app.database.dependencies import get_db
from app.database.session import get_db_session
from app.domains.students.models import Student
from app.main import app
from app.platform.access_control.enforcement import AuthorizationContext, require_permission
from app.platform.access_control.field_authz import FieldAuthorizationPolicy
from app.platform.access_control.models import AccessControlOutbox, Role
from app.platform.access_control.schemas import (
    ApprovalActionRequest,
    ApprovalRequestCreate,
    UserRoleAssignmentCreate,
)
from app.platform.access_control.seed import seed_access_control
from app.platform.access_control.services import RoleAssignmentService
from app.platform.access_control.sod_delegation_service import ApprovalRequestService
from app.platform.identity.models import User
from app.platform.identity.services import UserIdentityService
from app.platform.organization.models import AcademicBatch, AcademicProgram, OrganizationalUnit, University


@pytest.fixture(autouse=True)
async def ensure_seeded():
    async with get_db_session() as session:
        await seed_access_control(session)


async def _setup_stage45_fixture(session):
    suffix = uuid.uuid4().hex[:6].upper()
    univ = University(code=f"U45_{suffix}", name=f"Jeppiaar Central Univ {suffix}", status="active")
    session.add(univ)
    await session.flush()

    school_set = OrganizationalUnit(university_id=univ.id, code=f"SET45_{suffix}", name="SET", unit_type="SCHOOL", status="active")
    school_som = OrganizationalUnit(university_id=univ.id, code=f"SOM45_{suffix}", name="SOM", unit_type="SCHOOL", status="active")
    session.add_all([school_set, school_som])
    await session.flush()

    dept_cse = OrganizationalUnit(university_id=univ.id, parent_unit_id=school_set.id, code=f"CSE45_{suffix}", name="CSE", unit_type="DEPARTMENT", status="active")
    dept_mech = OrganizationalUnit(university_id=univ.id, parent_unit_id=school_set.id, code=f"MECH45_{suffix}", name="MECH", unit_type="DEPARTMENT", status="active")
    dept_mba = OrganizationalUnit(university_id=univ.id, parent_unit_id=school_som.id, code=f"MBA45_{suffix}", name="MBA", unit_type="DEPARTMENT", status="active")
    unit_coe = OrganizationalUnit(university_id=univ.id, parent_unit_id=None, code=f"COE45_{suffix}", name="COE", unit_type="FUNCTIONAL_UNIT", status="active")
    session.add_all([dept_cse, dept_mech, dept_mba, unit_coe])
    await session.flush()

    prog_cse = AcademicProgram(department_id=dept_cse.id, program_code=f"BCSE45_{suffix}", program_name="BTech CSE", program_type="UNDERGRADUATE", duration_years=4, total_semesters=8, status="active")
    prog_mba = AcademicProgram(department_id=dept_mba.id, program_code=f"MBA45_{suffix}", program_name="MBA", program_type="POSTGRADUATE", duration_years=2, total_semesters=4, status="active")
    session.add_all([prog_cse, prog_mba])
    await session.flush()

    batch_cse = AcademicBatch(program_id=prog_cse.id, batch_name=f"B45_{suffix}", admission_year=2025, graduation_year=2029, status="active")
    session.add(batch_cse)
    await session.flush()

    pwd = get_password_hash("TestPass123!")

    def mk_user(tag, utype="STAFF"):
        return User(
            username=f"{tag}_{suffix.lower()}",
            email=f"{tag}_{suffix.lower()}@jeppiaar.ac.in",
            password_hash=pwd,
            user_type=utype,
            account_status="ACTIVE",
            email_verified=True,
        )

    admin = mk_user("adm45")
    dean_set = mk_user("dean45", "FACULTY")
    approver = mk_user("app45")
    student_cse_user = mk_user("std_cse45", "STUDENT")
    student_mba_user = mk_user("std_mba45", "STUDENT")
    session.add_all([admin, dean_set, approver, student_cse_user, student_mba_user])
    await session.flush()

    std_cse = Student(
        user_id=student_cse_user.id,
        admission_number=f"ADMCSE45_{suffix}",
        first_name="CSE",
        last_name="Student",
        date_of_birth=datetime(2005, 1, 1, tzinfo=timezone.utc).date(),
        gender="FEMALE",
        admission_date=datetime(2025, 8, 1, tzinfo=timezone.utc).date(),
        department_id=dept_cse.id,
        program_id=prog_cse.id,
        batch_id=batch_cse.id,
        aadhar_number="1234-5678-9012",
        student_status="ACTIVE",
    )
    std_mech = Student(
        admission_number=f"ADMMECH45_{suffix}",
        first_name="MECH",
        last_name="Student",
        date_of_birth=datetime(2005, 2, 1, tzinfo=timezone.utc).date(),
        gender="MALE",
        admission_date=datetime(2025, 8, 1, tzinfo=timezone.utc).date(),
        department_id=dept_mech.id,
        program_id=prog_cse.id,
        student_status="ACTIVE",
    )
    std_mba = Student(
        user_id=student_mba_user.id,
        admission_number=f"ADMMBA45_{suffix}",
        first_name="MBA",
        last_name="Student",
        date_of_birth=datetime(2004, 3, 1, tzinfo=timezone.utc).date(),
        gender="FEMALE",
        admission_date=datetime(2025, 8, 1, tzinfo=timezone.utc).date(),
        department_id=dept_mba.id,
        program_id=prog_mba.id,
        aadhar_number="9999-8888-7777",
        student_status="ACTIVE",
    )
    session.add_all([std_cse, std_mech, std_mba])
    await session.flush()

    roles_res = await session.execute(select(Role).where(Role.code.in_(["SYSTEM_ADMIN", "DEAN", "STUDENT"])))
    roles = {r.code: r for r in roles_res.scalars().all()}

    assign_svc = RoleAssignmentService(session)
    await assign_svc.assign_role(
        UserRoleAssignmentCreate(user_id=admin.id, role_id=roles["SYSTEM_ADMIN"].id, scope_type="UNIVERSITY"),
        actor_id=dean_set.id,
    )
    await assign_svc.assign_role(
        UserRoleAssignmentCreate(user_id=dean_set.id, role_id=roles["DEAN"].id, scope_type="SCHOOL", scope_unit_id=school_set.id),
        actor_id=admin.id,
    )
    await assign_svc.assign_role(
        UserRoleAssignmentCreate(user_id=student_cse_user.id, role_id=roles["STUDENT"].id, scope_type="PERSONAL"),
        actor_id=admin.id,
    )

    return {
        "suffix": suffix,
        "univ": univ,
        "school_set": school_set,
        "dept_cse": dept_cse,
        "dept_mech": dept_mech,
        "dept_mba": dept_mba,
        "admin": admin,
        "dean_set": dean_set,
        "approver": approver,
        "student_cse_user": student_cse_user,
        "student_mba_user": student_mba_user,
        "std_cse": std_cse,
        "std_mech": std_mech,
        "std_mba": std_mba,
    }


@pytest.mark.asyncio
async def test_require_permission_scope_query_filter_and_field_authz():
    """
    Verify Stage 4.5 Central Engine:
    - Unauthenticated -> 401
    - ScopeQueryFilter pushes SCHOOL downward inheritance into SQLAlchemy SELECT (SET sees CSE + MECH, NOT MBA)
    - PERSONAL scope sees only own student record
    - FieldAuthorizationPolicy masks confidential fields unless cleared
    - Two-person quorum approval gate on require_permission
    """
    async with get_db_session() as session:
        fx = await _setup_stage45_fixture(session)
        approval_req = await ApprovalRequestService(session).create_request(
            ApprovalRequestCreate(
                operation_type="CRITICAL_OPERATION",
                target_permission="access:role:manage",
                justification="Sync authorization cache / manage system role",
            ),
            requester_id=fx["admin"].id,
        )
        await ApprovalRequestService(session).approve_request(
            approval_req.id,
            ApprovalActionRequest(notes="Approved by second administrator"),
            approver_id=fx["approver"].id,
        )
        await session.commit()

    # Mount temporary Stage 4.5 test routes exercising require_permission + ScopeQueryFilter + FieldAuthorizationPolicy
    test_router = APIRouter()
    prefix = f"/api/v1/_test_s45/{fx['suffix'].lower()}"

    @test_router.get(f"{prefix}/students")
    async def list_scoped_students(
        authz: AuthorizationContext = Depends(require_permission("student:profile:read")),
        session: AsyncSession = Depends(get_db),
    ):
        stmt = select(Student).where(Student.id.in_([fx["std_cse"].id, fx["std_mech"].id, fx["std_mba"].id]))
        stmt = authz.scope_filter.apply_to_select(
            stmt,
            org_unit_column=Student.department_id,
            owner_user_column=Student.user_id,
        )
        rows = list((await session.execute(stmt)).scalars().all())
        out = []
        for s in rows:
            raw = {"id": str(s.id), "first_name": s.first_name, "aadhar_number": s.aadhar_number, "counseling_notes": "Private"}
            out.append(authz.field_policy.filter_dict(raw, record_is_self=(s.user_id == authz.subject_id)))
        return {"items": out, "effective_scope": authz.effective_scope}

    @test_router.post(f"{prefix}/critical-action")
    async def run_critical_action(
        authz: AuthorizationContext = Depends(require_permission("access:role:manage", require_two_person_approval=True)),
    ):
        return {"enacted": True, "approval_id": str(authz.approval_request_id)}

    app.include_router(test_router)

    dean_token = create_access_token({"sub": str(fx["dean_set"].id), "username": fx["dean_set"].username})
    std_token = create_access_token({"sub": str(fx["student_cse_user"].id), "username": fx["student_cse_user"].username})
    admin_token = create_access_token({"sub": str(fx["admin"].id), "username": fx["admin"].username})

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Unauthenticated -> 401
        r_unauth = await client.get(f"{prefix}/students")
        assert r_unauth.status_code == 401

        # 2. Dean of SET sees CSE + MECH students, NOT MBA student!
        # Dean has student:record:export so aadhar_number is visible, but counseling_notes is [RESTRICTED]!
        r_dean = await client.get(f"{prefix}/students", headers={"Authorization": f"Bearer {dean_token}"})
        assert r_dean.status_code == 200
        dean_items = r_dean.json()["items"]
        returned_ids = {i["id"] for i in dean_items}
        assert returned_ids == {str(fx["std_cse"].id), str(fx["std_mech"].id)}
        assert all(i["counseling_notes"] == "[RESTRICTED]" for i in dean_items)
        cse_item = next(i for i in dean_items if i["id"] == str(fx["std_cse"].id))
        assert cse_item["aadhar_number"] == "1234-5678-9012"

        # 3. Student with PERSONAL scope sees ONLY their own record (and own aadhar_number via allow_self=True, counseling_notes [RESTRICTED])
        r_std = await client.get(f"{prefix}/students", headers={"Authorization": f"Bearer {std_token}"})
        assert r_std.status_code == 200
        std_items = r_std.json()["items"]
        assert len(std_items) == 1
        assert std_items[0]["id"] == str(fx["std_cse"].id)
        assert std_items[0]["aadhar_number"] == "1234-5678-9012"
        assert std_items[0]["counseling_notes"] == "[RESTRICTED]"

        # 4. Admin lacks student:profile:read -> 403 ACCESS_DENIED
        r_adm_deny = await client.get(f"{prefix}/students", headers={"Authorization": f"Bearer {admin_token}"})
        assert r_adm_deny.status_code == 403
        assert r_adm_deny.json()["error"]["code"] == "ACCESS_DENIED"

        # 5. Two-person quorum enforcement on require_permission
        r_crit_no_hdr = await client.post(f"{prefix}/critical-action", headers={"Authorization": f"Bearer {admin_token}"})
        assert r_crit_no_hdr.status_code == 403

        r_crit_ok = await client.post(
            f"{prefix}/critical-action",
            headers={"Authorization": f"Bearer {admin_token}", "X-Approval-Request-ID": str(approval_req.id)},
        )
        assert r_crit_ok.status_code == 200
        assert r_crit_ok.json()["enacted"] is True

        # 6. /me/authorization-summary & /cache/sync-outbox endpoints
        r_me = await client.get("/api/v1/access-control/me/authorization-summary", headers={"Authorization": f"Bearer {dean_token}"})
        assert r_me.status_code == 200
        assert r_me.json()["data"]["user_id"] == str(fx["dean_set"].id)

        r_sync = await client.post("/api/v1/access-control/cache/sync-outbox", headers={"Authorization": f"Bearer {admin_token}"})
        assert r_sync.status_code == 200


@pytest.mark.asyncio
async def test_identity_status_change_cache_invalidation_hook_and_field_policy():
    """
    Verify:
    - Suspending / reinstating a User atomically bumps authz_version and writes USER_STATUS_CHANGED outbox event.
    - FieldAuthorizationPolicy masks sensitive fields for unauthorized viewers.
    """
    async with get_db_session() as session:
        fx = await _setup_stage45_fixture(session)
        initial_uav = fx["dean_set"].authz_version
        id_svc = UserIdentityService(session)

        await id_svc.suspend_user(fx["dean_set"].id, "Leave verification", performed_by_id=fx["admin"].id)
        await session.commit()

        refreshed = await session.get(User, fx["dean_set"].id)
        assert refreshed.authz_version == initial_uav + 1

        outbox_rows = (
            await session.execute(
                select(AccessControlOutbox).where(
                    AccessControlOutbox.aggregate_type == "USER",
                    AccessControlOutbox.aggregate_id == fx["dean_set"].id,
                    AccessControlOutbox.event_type == "USER_STATUS_CHANGED",
                )
            )
        ).scalars().all()
        assert len(outbox_rows) >= 1

    # Pure FieldAuthorizationPolicy check
    pol = FieldAuthorizationPolicy(["academic:attendance:read"], is_self=False)
    filtered = pol.filter_dict({
        "name": "Alice",
        "aadhar_number": "1234-5678-9012",
        "pan_number": "ABCDE1234F",
        "salary_breakdown": {"basic": 50000},
        "counseling_notes": "Confidential",
    })
    assert filtered["name"] == "Alice"
    assert filtered["aadhar_number"] == "[RESTRICTED]"
    assert filtered["pan_number"] == "[RESTRICTED]"
    assert filtered["salary_breakdown"] == "[RESTRICTED]"
    assert filtered["counseling_notes"] == "[RESTRICTED]"
