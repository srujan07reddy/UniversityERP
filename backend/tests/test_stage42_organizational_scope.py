import uuid
from datetime import datetime, timezone, timedelta
import httpx
import pytest
from sqlalchemy import select

from app.core.security import get_password_hash
from app.database.session import get_db_session
from app.main import app
from app.platform.access_control.models import Permission, Role, UserRoleAssignment
from app.platform.access_control.services import RoleAssignmentService
from app.platform.access_control.seed import seed_access_control
from app.platform.identity.models import User
from app.platform.organization.models import AcademicBatch, AcademicProgram, OrganizationalUnit, University


@pytest.fixture(autouse=True)
async def ensure_access_control_seeded():
    """Ensure access control permissions and system roles are populated."""
    async with get_db_session() as session:
        await seed_access_control(session)


async def create_test_hierarchy(session):
    """Creates a consistent institutional hierarchy and test identities."""
    suffix = uuid.uuid4().hex[:6].upper()

    # Apex University
    univ = University(
        code=f"UNIV_{suffix}",
        name=f"Jeppiaar Test University {suffix}",
        status="active",
    )
    session.add(univ)
    await session.flush()

    # Schools
    school_set = OrganizationalUnit(
        university_id=univ.id,
        code=f"SET_{suffix}",
        name="School of Engineering and Technology",
        unit_type="SCHOOL",
        status="active",
    )
    school_som = OrganizationalUnit(
        university_id=univ.id,
        code=f"SOM_{suffix}",
        name="School of Management",
        unit_type="SCHOOL",
        status="active",
    )
    session.add_all([school_set, school_som])
    await session.flush()

    # Departments
    dept_cse = OrganizationalUnit(
        university_id=univ.id,
        parent_unit_id=school_set.id,
        code=f"CSE_{suffix}",
        name="Department of Computer Science and Engineering",
        unit_type="DEPARTMENT",
        status="active",
    )
    dept_mech = OrganizationalUnit(
        university_id=univ.id,
        parent_unit_id=school_set.id,
        code=f"MECH_{suffix}",
        name="Department of Mechanical Engineering",
        unit_type="DEPARTMENT",
        status="active",
    )
    dept_mba = OrganizationalUnit(
        university_id=univ.id,
        parent_unit_id=school_som.id,
        code=f"MBA_{suffix}",
        name="Department of Management Studies",
        unit_type="DEPARTMENT",
        status="active",
    )
    # Functional Unit (COE)
    unit_coe = OrganizationalUnit(
        university_id=univ.id,
        parent_unit_id=None,
        code=f"COE_{suffix}",
        name="Office of Controller of Examinations",
        unit_type="FUNCTIONAL_UNIT",
        status="active",
    )
    session.add_all([dept_cse, dept_mech, dept_mba, unit_coe])
    await session.flush()

    # Users
    pwd_hash = get_password_hash("TestPassword123!")

    def make_user(uname, utype):
        return User(
            username=f"{uname}_{suffix.lower()}",
            email=f"{uname}_{suffix.lower()}@jeppiaar.ac.in",
            password_hash=pwd_hash,
            user_type=utype,
            account_status="ACTIVE",
            email_verified=True,
        )

    admin1 = make_user("admin1", "STAFF")
    admin2 = make_user("admin2", "STAFF")
    admin3 = make_user("admin3", "STAFF")
    dean = make_user("dean", "FACULTY")
    faculty = make_user("faculty", "FACULTY")
    student = make_user("student", "STUDENT")
    officer = make_user("officer", "STAFF")

    session.add_all([admin1, admin2, admin3, dean, faculty, student, officer])
    await session.flush()

    # Fetch System Roles
    roles_stmt = select(Role).where(
        Role.code.in_(["SYSTEM_ADMIN", "EXECUTIVE", "DEAN", "HOD", "FACULTY", "STUDENT"])
    )
    roles_res = await session.execute(roles_stmt)
    roles = {r.code: r for r in roles_res.scalars().all()}

    # Provision admin1 with SYSTEM_ADMIN role on UNIVERSITY scope
    admin1_assignment = UserRoleAssignment(
        user_id=admin1.id,
        role_id=roles["SYSTEM_ADMIN"].id,
        scope_type="UNIVERSITY",
        valid_from=datetime.now(timezone.utc) - timedelta(hours=1),
        status="ACTIVE",
        assigned_by_id=admin1.id,
    )
    session.add(admin1_assignment)
    await session.commit()

    return {
        "univ": univ,
        "school_set": school_set,
        "school_som": school_som,
        "dept_cse": dept_cse,
        "dept_mech": dept_mech,
        "dept_mba": dept_mba,
        "unit_coe": unit_coe,
        "admin1": admin1,
        "admin2": admin2,
        "admin3": admin3,
        "dean": dean,
        "faculty": faculty,
        "student": student,
        "officer": officer,
        "roles": roles,
    }


# ==============================================================================
# Test Scenarios for Stage 4.2: Organizational Scope Management
# ==============================================================================

@pytest.mark.asyncio
async def test_assignment_creation_and_retrieval_across_scope_types():
    """
    Scenario 1: Assign roles with UNIVERSITY, SCHOOL, DEPARTMENT, FUNCTIONAL_UNIT, and PERSONAL scopes.
    Verify successful assignment and filtering via GET endpoints.
    """
    async with get_db_session() as session:
        ctx = await create_test_hierarchy(session)

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        admin_headers = {"X-Actor-ID": str(ctx["admin1"].id)}

        # 1. UNIVERSITY Scope (scope_unit_id is None)
        res_univ = await client.post(
            "/api/v1/access-control/assignments",
            headers=admin_headers,
            json={
                "user_id": str(ctx["admin2"].id),
                "role_id": str(ctx["roles"]["SYSTEM_ADMIN"].id),
                "scope_type": "UNIVERSITY",
                "scope_unit_id": None,
                "assignment_reason": "Appointed secondary institutional administrator",
            },
        )
        assert res_univ.status_code == 201
        data_univ = res_univ.json()["data"]
        assert data_univ["scope_type"] == "UNIVERSITY"
        assert data_univ["scope_unit_id"] is None
        assert data_univ["status"] == "ACTIVE"

        # 2. SCHOOL Scope
        res_school = await client.post(
            "/api/v1/access-control/assignments",
            headers=admin_headers,
            json={
                "user_id": str(ctx["dean"].id),
                "role_id": str(ctx["roles"]["DEAN"].id),
                "scope_type": "SCHOOL",
                "scope_unit_id": str(ctx["school_set"].id),
                "assignment_reason": "Appointed Dean of SET",
            },
        )
        assert res_school.status_code == 201
        data_school = res_school.json()["data"]
        assert data_school["scope_type"] == "SCHOOL"
        assert data_school["scope_unit_id"] == str(ctx["school_set"].id)
        assert data_school["scope_unit_code"] == ctx["school_set"].code

        # 3. DEPARTMENT Scope
        res_dept = await client.post(
            "/api/v1/access-control/assignments",
            headers=admin_headers,
            json={
                "user_id": str(ctx["faculty"].id),
                "role_id": str(ctx["roles"]["FACULTY"].id),
                "scope_type": "DEPARTMENT",
                "scope_unit_id": str(ctx["dept_cse"].id),
                "assignment_reason": "Appointed Assistant Professor in CSE",
            },
        )
        assert res_dept.status_code == 201
        data_dept = res_dept.json()["data"]
        assert data_dept["scope_type"] == "DEPARTMENT"
        assert data_dept["scope_unit_id"] == str(ctx["dept_cse"].id)

        # 4. FUNCTIONAL_UNIT Scope
        res_func = await client.post(
            "/api/v1/access-control/assignments",
            headers=admin_headers,
            json={
                "user_id": str(ctx["officer"].id),
                "role_id": str(ctx["roles"]["FACULTY"].id),
                "scope_type": "FUNCTIONAL_UNIT",
                "scope_unit_id": str(ctx["unit_coe"].id),
                "assignment_reason": "COE functional deputation",
            },
        )
        assert res_func.status_code == 201
        data_func = res_func.json()["data"]
        assert data_func["scope_type"] == "FUNCTIONAL_UNIT"

        # 5. PERSONAL Scope
        res_personal = await client.post(
            "/api/v1/access-control/assignments",
            headers=admin_headers,
            json={
                "user_id": str(ctx["student"].id),
                "role_id": str(ctx["roles"]["STUDENT"].id),
                "scope_type": "PERSONAL",
                "scope_unit_id": None,
                "assignment_reason": "Enrolled student self-service scope",
            },
        )
        assert res_personal.status_code == 201
        data_personal = res_personal.json()["data"]
        assert data_personal["scope_type"] == "PERSONAL"

        # 6. Query assignments by user_id
        list_res = await client.get(
            f"/api/v1/access-control/assignments?user_id={ctx['dean'].id}",
            headers=admin_headers,
        )
        assert list_res.status_code == 200
        assignments = list_res.json()["data"]
        assert len(assignments) == 1
        assert assignments[0]["role_code"] == "DEAN"


@pytest.mark.asyncio
async def test_anti_self_escalation_guard_prohibits_self_assignment():
    """
    Scenario 2: Security Invariant 6.1: An administrator cannot assign a role to themselves.
    Must be blocked with HTTP 403 Forbidden (SELF_PRIVILEGE_ESCALATION).
    """
    async with get_db_session() as session:
        ctx = await create_test_hierarchy(session)

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # actor_id is admin1, and target user_id is ALSO admin1
        self_headers = {"X-Actor-ID": str(ctx["admin1"].id)}
        res = await client.post(
            "/api/v1/access-control/assignments",
            headers=self_headers,
            json={
                "user_id": str(ctx["admin1"].id),
                "role_id": str(ctx["roles"]["SYSTEM_ADMIN"].id),
                "scope_type": "UNIVERSITY",
                "scope_unit_id": None,
                "assignment_reason": "Unauthorized self-promotion attempt",
            },
        )
        assert res.status_code == 403
        body = res.json()
        assert body["success"] is False
        assert body["error"]["code"] == "SELF_PRIVILEGE_ESCALATION"


@pytest.mark.asyncio
async def test_executive_assignment_requires_system_admin_and_separate_accounts():
    async with get_db_session() as session:
        ctx = await create_test_hierarchy(session)

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        admin_login = await client.post(
            "/api/v1/auth/login",
            json={
                "username_or_email": ctx["admin1"].username,
                "password": "TestPassword123!",
            },
        )
        assert admin_login.status_code == 200
        admin_headers = {
            "Authorization": f"Bearer {admin_login.json()['data']['access_token']}"
        }
        executive_assignment = await client.post(
            "/api/v1/access-control/assignments",
            headers=admin_headers,
            json={
                "user_id": str(ctx["admin2"].id),
                "role_id": str(ctx["roles"]["EXECUTIVE"].id),
                "scope_type": "UNIVERSITY",
                "scope_unit_id": None,
                "assignment_reason": "Appointed university executive",
            },
        )
        assert executive_assignment.status_code == 201

        same_account_admin = await client.post(
            "/api/v1/access-control/assignments",
            headers=admin_headers,
            json={
                "user_id": str(ctx["admin2"].id),
                "role_id": str(ctx["roles"]["SYSTEM_ADMIN"].id),
                "scope_type": "UNIVERSITY",
                "scope_unit_id": None,
                "assignment_reason": "Attempt to combine System Admin and Executive accounts",
            },
        )
        assert same_account_admin.status_code == 409

        same_account_dean = await client.post(
            "/api/v1/access-control/assignments",
            headers=admin_headers,
            json={
                "user_id": str(ctx["admin2"].id),
                "role_id": str(ctx["roles"]["DEAN"].id),
                "scope_type": "SCHOOL",
                "scope_unit_id": str(ctx["school_set"].id),
                "assignment_reason": "Attempt to combine executive and dean accounts",
            },
        )
        assert same_account_dean.status_code == 409

        hod_assignment = await client.post(
            "/api/v1/access-control/assignments",
            headers=admin_headers,
            json={
                "user_id": str(ctx["officer"].id),
                "role_id": str(ctx["roles"]["HOD"].id),
                "scope_type": "DEPARTMENT",
                "scope_unit_id": str(ctx["dept_cse"].id),
                "assignment_reason": "Appointed department HOD",
            },
        )
        assert hod_assignment.status_code == 201

        same_account_hod = await client.post(
            "/api/v1/access-control/assignments",
            headers=admin_headers,
            json={
                "user_id": str(ctx["officer"].id),
                "role_id": str(ctx["roles"]["DEAN"].id),
                "scope_type": "SCHOOL",
                "scope_unit_id": str(ctx["school_set"].id),
                "assignment_reason": "Attempt to combine dean and HOD accounts",
            },
        )
        assert same_account_hod.status_code == 409

        non_admin_login = await client.post(
            "/api/v1/auth/login",
            json={
                "username_or_email": ctx["admin3"].username,
                "password": "TestPassword123!",
            },
        )
        assert non_admin_login.status_code == 200
        non_admin_headers = {
            "Authorization": f"Bearer {non_admin_login.json()['data']['access_token']}"
        }
        unauthorized_executive = await client.post(
            "/api/v1/access-control/assignments",
            headers=non_admin_headers,
            json={
                "user_id": str(ctx["faculty"].id),
                "role_id": str(ctx["roles"]["EXECUTIVE"].id),
                "scope_type": "UNIVERSITY",
                "scope_unit_id": None,
                "assignment_reason": "Unauthorized Executive assignment",
            },
        )
        assert unauthorized_executive.status_code == 403

    async with get_db_session() as session:
        assignment_service = RoleAssignmentService(session)
        await assignment_service.revoke_assignment(
            uuid.UUID(executive_assignment.json()["data"]["id"]),
            "Automated role-separation test cleanup",
            ctx["admin1"].id,
        )
        await assignment_service.revoke_assignment(
            uuid.UUID(hod_assignment.json()["data"]["id"]),
            "Automated role-separation test cleanup",
            ctx["admin1"].id,
        )
        await session.commit()


@pytest.mark.asyncio
async def test_scope_configuration_and_unit_type_validation():
    """
    Scenario 3: Validate scope unit requirements and unit-type constraints.
    - UNIVERSITY with a scope_unit_id -> HTTP 422
    - SCHOOL without a scope_unit_id -> HTTP 422
    - SCHOOL pointing to a unit of type DEPARTMENT -> HTTP 422
    - Inactive/Draft role cannot be assigned -> HTTP 400
    """
    async with get_db_session() as session:
        ctx = await create_test_hierarchy(session)
        # Create a DRAFT role
        draft_role = Role(code=f"DRAFT_ROLE_{uuid.uuid4().hex[:4].upper()}", name="Draft Role", status="DRAFT")
        session.add(draft_role)
        await session.commit()
        draft_role_id = draft_role.id

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        admin_headers = {"X-Actor-ID": str(ctx["admin1"].id)}

        # 1. UNIVERSITY with scope_unit_id must fail (HTTP 422)
        res1 = await client.post(
            "/api/v1/access-control/assignments",
            headers=admin_headers,
            json={
                "user_id": str(ctx["faculty"].id),
                "role_id": str(ctx["roles"]["FACULTY"].id),
                "scope_type": "UNIVERSITY",
                "scope_unit_id": str(ctx["dept_cse"].id),
            },
        )
        assert res1.status_code == 422

        # 2. SCHOOL without scope_unit_id must fail (HTTP 422)
        res2 = await client.post(
            "/api/v1/access-control/assignments",
            headers=admin_headers,
            json={
                "user_id": str(ctx["faculty"].id),
                "role_id": str(ctx["roles"]["FACULTY"].id),
                "scope_type": "SCHOOL",
                "scope_unit_id": None,
            },
        )
        assert res2.status_code == 422

        # 3. SCHOOL scope pointing to DEPARTMENT unit must fail (HTTP 422)
        res3 = await client.post(
            "/api/v1/access-control/assignments",
            headers=admin_headers,
            json={
                "user_id": str(ctx["faculty"].id),
                "role_id": str(ctx["roles"]["FACULTY"].id),
                "scope_type": "SCHOOL",
                "scope_unit_id": str(ctx["dept_cse"].id),  # CSE is DEPARTMENT, not SCHOOL
            },
        )
        assert res3.status_code == 422

        # 4. Attempting to assign a DRAFT role must fail (HTTP 400)
        res4 = await client.post(
            "/api/v1/access-control/assignments",
            headers=admin_headers,
            json={
                "user_id": str(ctx["faculty"].id),
                "role_id": str(draft_role_id),
                "scope_type": "DEPARTMENT",
                "scope_unit_id": str(ctx["dept_cse"].id),
            },
        )
        assert res4.status_code == 400
        assert res4.json()["error"]["code"] == "ROLE_NOT_ACTIVE"


@pytest.mark.asyncio
async def test_duplicate_active_assignment_prevention():
    """
    Scenario 4: Attempting to grant the same user the same active role and scope returns 409 Conflict.
    """
    async with get_db_session() as session:
        ctx = await create_test_hierarchy(session)

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        admin_headers = {"X-Actor-ID": str(ctx["admin1"].id)}

        payload = {
            "user_id": str(ctx["faculty"].id),
            "role_id": str(ctx["roles"]["FACULTY"].id),
            "scope_type": "DEPARTMENT",
            "scope_unit_id": str(ctx["dept_cse"].id),
            "assignment_reason": "First assignment",
        }

        # First grant succeeds
        res1 = await client.post("/api/v1/access-control/assignments", headers=admin_headers, json=payload)
        assert res1.status_code == 201

        # Second identical grant fails with 409 Conflict
        res2 = await client.post("/api/v1/access-control/assignments", headers=admin_headers, json=payload)
        assert res2.status_code == 409
        body = res2.json()
        assert body["error"]["code"] == "DUPLICATE_ROLE_ASSIGNMENT"


@pytest.mark.asyncio
async def test_academic_line_downward_inheritance():
    """
    Scenario 5: Hierarchical downward inheritance along Academic Line:
    Dean assigned SCHOOL scope on SET automatically inherits access to child departments (CSE, MECH).
    """
    async with get_db_session() as session:
        ctx = await create_test_hierarchy(session)

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        admin_headers = {"X-Actor-ID": str(ctx["admin1"].id)}

        # Grant Dean role on SET
        res = await client.post(
            "/api/v1/access-control/assignments",
            headers=admin_headers,
            json={
                "user_id": str(ctx["dean"].id),
                "role_id": str(ctx["roles"]["DEAN"].id),
                "scope_type": "SCHOOL",
                "scope_unit_id": str(ctx["school_set"].id),
            },
        )
        assert res.status_code == 201

        # Check permission academic:attendance:approve on child department CSE
        check_cse = await client.post(
            "/api/v1/access-control/check-scope",
            json={
                "user_id": str(ctx["dean"].id),
                "permission_code": "academic:attendance:approve",
                "target_unit_id": str(ctx["dept_cse"].id),
            },
        )
        assert check_cse.status_code == 200
        res_cse = check_cse.json()["data"]
        assert res_cse["allowed"] is True
        assert "downward academic inheritance" in res_cse["reason"]

        # Check permission academic:attendance:approve on child department MECH
        check_mech = await client.post(
            "/api/v1/access-control/check-scope",
            json={
                "user_id": str(ctx["dean"].id),
                "permission_code": "academic:attendance:approve",
                "target_unit_id": str(ctx["dept_mech"].id),
            },
        )
        assert check_mech.status_code == 200
        res_mech = check_mech.json()["data"]
        assert res_mech["allowed"] is True


@pytest.mark.asyncio
async def test_cross_school_isolation():
    """
    Scenario 6: Cross-School Scope Boundary Isolation:
    Dean assigned to School of Engineering & Technology (SET) is DENIED access
    to Department of Management Studies (MBA) under School of Management (SOM).
    """
    async with get_db_session() as session:
        ctx = await create_test_hierarchy(session)

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        admin_headers = {"X-Actor-ID": str(ctx["admin1"].id)}

        # Grant Dean on SET
        await client.post(
            "/api/v1/access-control/assignments",
            headers=admin_headers,
            json={
                "user_id": str(ctx["dean"].id),
                "role_id": str(ctx["roles"]["DEAN"].id),
                "scope_type": "SCHOOL",
                "scope_unit_id": str(ctx["school_set"].id),
            },
        )

        # Attempt to access MBA department under SOM
        check_res = await client.post(
            "/api/v1/access-control/check-scope",
            json={
                "user_id": str(ctx["dean"].id),
                "permission_code": "academic:attendance:approve",
                "target_unit_id": str(ctx["dept_mba"].id),
            },
        )
        assert check_res.status_code == 200
        data = check_res.json()["data"]
        assert data["allowed"] is False
        assert "outside the user's authorized scope" in data["reason"]


@pytest.mark.asyncio
async def test_functional_unit_strict_isolation():
    """
    Scenario 7: Section 5.3: Functional units (COE) are strictly isolated.
    - Dean of SET does NOT inherit access into COE.
    - Officer assigned to COE cannot access academic department CSE.
    - Officer assigned to COE has access strictly to COE.
    """
    async with get_db_session() as session:
        ctx = await create_test_hierarchy(session)

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        admin_headers = {"X-Actor-ID": str(ctx["admin1"].id)}

        # Dean assigned to SET
        await client.post(
            "/api/v1/access-control/assignments",
            headers=admin_headers,
            json={
                "user_id": str(ctx["dean"].id),
                "role_id": str(ctx["roles"]["DEAN"].id),
                "scope_type": "SCHOOL",
                "scope_unit_id": str(ctx["school_set"].id),
            },
        )

        # Officer assigned to COE with FACULTY role (which has exam:marks:enter)
        await client.post(
            "/api/v1/access-control/assignments",
            headers=admin_headers,
            json={
                "user_id": str(ctx["officer"].id),
                "role_id": str(ctx["roles"]["FACULTY"].id),
                "scope_type": "FUNCTIONAL_UNIT",
                "scope_unit_id": str(ctx["unit_coe"].id),
            },
        )

        # 1. Dean cannot access COE
        res_dean_coe = await client.post(
            "/api/v1/access-control/check-scope",
            json={
                "user_id": str(ctx["dean"].id),
                "permission_code": "exam:marks:verify",
                "target_unit_id": str(ctx["unit_coe"].id),
            },
        )
        assert res_dean_coe.json()["data"]["allowed"] is False

        # 2. Officer cannot access CSE department
        res_officer_cse = await client.post(
            "/api/v1/access-control/check-scope",
            json={
                "user_id": str(ctx["officer"].id),
                "permission_code": "exam:marks:enter",
                "target_unit_id": str(ctx["dept_cse"].id),
            },
        )
        assert res_officer_cse.json()["data"]["allowed"] is False

        # 3. Officer CAN access COE
        res_officer_coe = await client.post(
            "/api/v1/access-control/check-scope",
            json={
                "user_id": str(ctx["officer"].id),
                "permission_code": "exam:marks:enter",
                "target_unit_id": str(ctx["unit_coe"].id),
            },
        )
        assert res_officer_coe.json()["data"]["allowed"] is True
        assert "FUNCTIONAL_UNIT scope" in res_officer_coe.json()["data"]["reason"]


@pytest.mark.asyncio
async def test_personal_scope_evaluation():
    """
    Scenario 8: PERSONAL scope allows access exclusively when target_user_id == current user.
    """
    async with get_db_session() as session:
        ctx = await create_test_hierarchy(session)

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        admin_headers = {"X-Actor-ID": str(ctx["admin1"].id)}

        # Assign STUDENT role with PERSONAL scope
        await client.post(
            "/api/v1/access-control/assignments",
            headers=admin_headers,
            json={
                "user_id": str(ctx["student"].id),
                "role_id": str(ctx["roles"]["STUDENT"].id),
                "scope_type": "PERSONAL",
                "scope_unit_id": None,
            },
        )

        # Accessing own profile -> ALLOW
        res_self = await client.post(
            "/api/v1/access-control/check-scope",
            json={
                "user_id": str(ctx["student"].id),
                "permission_code": "student:profile:read",
                "target_user_id": str(ctx["student"].id),
            },
        )
        assert res_self.json()["data"]["allowed"] is True
        assert "PERSONAL scope" in res_self.json()["data"]["reason"]

        # Accessing someone else's profile -> DENY
        res_other = await client.post(
            "/api/v1/access-control/check-scope",
            json={
                "user_id": str(ctx["student"].id),
                "permission_code": "student:profile:read",
                "target_user_id": str(ctx["faculty"].id),
            },
        )
        assert res_other.json()["data"]["allowed"] is False


@pytest.mark.asyncio
async def test_multiple_independent_assignments_and_effective_scopes():
    """
    Scenario 9: Multiple assignments evaluate independently and permissions do not bleed.
    Also verifies the GET /users/{id}/effective-scopes consolidated reporting endpoint.
    """
    async with get_db_session() as session:
        ctx = await create_test_hierarchy(session)

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        admin_headers = {"X-Actor-ID": str(ctx["admin1"].id)}

        # Assignment 1: Faculty in CSE
        await client.post(
            "/api/v1/access-control/assignments",
            headers=admin_headers,
            json={
                "user_id": str(ctx["faculty"].id),
                "role_id": str(ctx["roles"]["FACULTY"].id),
                "scope_type": "DEPARTMENT",
                "scope_unit_id": str(ctx["dept_cse"].id),
            },
        )

        # Assignment 2: Student self-service in PERSONAL
        await client.post(
            "/api/v1/access-control/assignments",
            headers=admin_headers,
            json={
                "user_id": str(ctx["faculty"].id),
                "role_id": str(ctx["roles"]["STUDENT"].id),
                "scope_type": "PERSONAL",
                "scope_unit_id": None,
            },
        )

        # Can mark attendance in CSE
        res_cse = await client.post(
            "/api/v1/access-control/check-scope",
            json={
                "user_id": str(ctx["faculty"].id),
                "permission_code": "academic:attendance:mark",
                "target_unit_id": str(ctx["dept_cse"].id),
            },
        )
        assert res_cse.json()["data"]["allowed"] is True

        # Cannot mark attendance in MECH
        res_mech = await client.post(
            "/api/v1/access-control/check-scope",
            json={
                "user_id": str(ctx["faculty"].id),
                "permission_code": "academic:attendance:mark",
                "target_unit_id": str(ctx["dept_mech"].id),
            },
        )
        assert res_mech.json()["data"]["allowed"] is False

        # Consolidated effective scopes check
        eff_res = await client.get(
            f"/api/v1/access-control/users/{ctx['faculty'].id}/effective-scopes",
            headers=admin_headers,
        )
        assert eff_res.status_code == 200
        eff_data = eff_res.json()["data"]
        assert eff_data["user_id"] == str(ctx["faculty"].id)
        assert len(eff_data["effective_permissions"]) > 0


@pytest.mark.asyncio
async def test_assignment_revocation_and_anti_self_revocation():
    """
    Scenario 10: Revocation workflow and anti-self-revocation invariant:
    - User cannot revoke their own assignment (403 Forbidden).
    - Administrator revoking assignment updates status to REVOKED.
    - Revoked assignment immediately denies subsequent scope checks.
    """
    async with get_db_session() as session:
        ctx = await create_test_hierarchy(session)

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        admin_headers = {"X-Actor-ID": str(ctx["admin1"].id)}

        # Create assignment for faculty
        create_res = await client.post(
            "/api/v1/access-control/assignments",
            headers=admin_headers,
            json={
                "user_id": str(ctx["faculty"].id),
                "role_id": str(ctx["roles"]["FACULTY"].id),
                "scope_type": "DEPARTMENT",
                "scope_unit_id": str(ctx["dept_cse"].id),
            },
        )
        assignment_id = create_res.json()["data"]["id"]

        # 1. Faculty attempts to revoke their own assignment -> 403 Forbidden
        faculty_headers = {"X-Actor-ID": str(ctx["faculty"].id)}
        self_revoke_res = await client.post(
            f"/api/v1/access-control/assignments/{assignment_id}/revoke",
            headers=faculty_headers,
            json={"revocation_reason": "Attempting self-revocation"},
        )
        assert self_revoke_res.status_code == 403
        assert self_revoke_res.json()["error"]["code"] == "SELF_PRIVILEGE_ESCALATION"

        # 2. Admin revokes assignment -> 200 OK
        admin_revoke_res = await client.post(
            f"/api/v1/access-control/assignments/{assignment_id}/revoke",
            headers=admin_headers,
            json={"revocation_reason": "Faculty transferred to research duty"},
        )
        assert admin_revoke_res.status_code == 200
        revoked_data = admin_revoke_res.json()["data"]
        assert revoked_data["status"] == "REVOKED"
        assert revoked_data["revoked_at"] is not None
        assert revoked_data["revocation_reason"] == "Faculty transferred to research duty"

        # 3. Subsequent check is immediately denied
        check_res = await client.post(
            "/api/v1/access-control/check-scope",
            json={
                "user_id": str(ctx["faculty"].id),
                "permission_code": "academic:attendance:mark",
                "target_unit_id": str(ctx["dept_cse"].id),
            },
        )
        assert check_res.json()["data"]["allowed"] is False


@pytest.mark.asyncio
async def test_last_administrator_protection():
    """
    Scenario 11: Section 4.2 / 4.6 Last Administrator Protection:
    The ERP prohibits revoking or eliminating the final remaining active SYSTEM_ADMIN
    with UNIVERSITY scope.
    """
    async with get_db_session() as session:
        ctx = await create_test_hierarchy(session)
        # Ensure a clean baseline of 0 active SYSTEM_ADMIN assignments for the threshold test
        stmt = (
            select(UserRoleAssignment)
            .join(Role, UserRoleAssignment.role_id == Role.id)
            .where(
                Role.code == "SYSTEM_ADMIN",
                UserRoleAssignment.scope_type == "UNIVERSITY",
                UserRoleAssignment.status == "ACTIVE",
            )
        )
        existing_admins = list((await session.execute(stmt)).scalars().all())
        for a in existing_admins:
            a.status = "REVOKED"
        await session.commit()

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # We use a third-party admin as actor
        superuser_headers = {"X-Actor-ID": str(ctx["admin3"].id)}

        # 1. Assign SYSTEM_ADMIN to admin2 with UNIVERSITY scope (count becomes exactly 1)
        res_assign = await client.post(
            "/api/v1/access-control/assignments",
            headers=superuser_headers,
            json={
                "user_id": str(ctx["admin2"].id),
                "role_id": str(ctx["roles"]["SYSTEM_ADMIN"].id),
                "scope_type": "UNIVERSITY",
                "scope_unit_id": None,
            },
        )
        assignment_id_1 = res_assign.json()["data"]["id"]

        # Attempting to revoke this sole active SYSTEM_ADMIN assignment must fail with 403
        res_revoke_fail = await client.post(
            f"/api/v1/access-control/assignments/{assignment_id_1}/revoke",
            headers=superuser_headers,
            json={"revocation_reason": "Attempting to remove the last admin"},
        )
        assert res_revoke_fail.status_code == 403
        assert res_revoke_fail.json()["error"]["code"] == "LAST_ADMINISTRATOR_PROTECTION"

        # 2. Grant a second SYSTEM_ADMIN assignment to admin1
        res_assign2 = await client.post(
            "/api/v1/access-control/assignments",
            headers=superuser_headers,
            json={
                "user_id": str(ctx["admin1"].id),
                "role_id": str(ctx["roles"]["SYSTEM_ADMIN"].id),
                "scope_type": "UNIVERSITY",
                "scope_unit_id": None,
            },
        )
        assert res_assign2.status_code == 201

        # 3. Now revoking assignment 1 is allowed because count is 2
        res_revoke_ok = await client.post(
            f"/api/v1/access-control/assignments/{assignment_id_1}/revoke",
            headers=superuser_headers,
            json={"revocation_reason": "Succession handover to admin1 completed"},
        )
        assert res_revoke_ok.status_code == 200
        assert res_revoke_ok.json()["data"]["status"] == "REVOKED"


@pytest.mark.asyncio
async def test_foreign_key_restrict_prevents_user_cascade_deletion():
    """
    Scenario 12: Zero-cascade deactivation principle (Section 4.6):
    Hard-deleting a User who has records in user_role_assignments is blocked
    by the RESTRICT foreign key constraint.
    """
    async with get_db_session() as session:
        ctx = await create_test_hierarchy(session)

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        admin_headers = {"X-Actor-ID": str(ctx["admin1"].id)}

        # Assign role to faculty
        await client.post(
            "/api/v1/access-control/assignments",
            headers=admin_headers,
            json={
                "user_id": str(ctx["faculty"].id),
                "role_id": str(ctx["roles"]["FACULTY"].id),
                "scope_type": "DEPARTMENT",
                "scope_unit_id": str(ctx["dept_cse"].id),
            },
        )

    # Directly attempt to delete the faculty user from database
    async with get_db_session() as session:
        user_to_delete = await session.get(User, ctx["faculty"].id)
        assert user_to_delete is not None
        await session.delete(user_to_delete)

        with pytest.raises(Exception) as exc_info:
            await session.commit()

        # Must raise IntegrityError due to foreign key RESTRICT constraint
        assert "foreign key constraint" in str(exc_info.value).lower() or "restrict" in str(exc_info.value).lower()


@pytest.mark.asyncio
async def test_assignment_lifecycle_temporal_exclusion_and_reassignment():
    """
    Scenario 13: Assignment Lifecycle Verification (Review Area 3):
    - Expired assignments are automatically excluded from scope checks and effective-scopes.
    - Future-dated assignments do not become active prematurely.
    - Revoked assignments cannot be reused to authorize actions.
    - Historical revoked records remain intact and queryable.
    - Reassignment creates a distinct active record without mutating historical records.
    """
    async with get_db_session() as session:
        ctx = await create_test_hierarchy(session)

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        admin_headers = {"X-Actor-ID": str(ctx["admin1"].id)}
        now = datetime.now(timezone.utc)

        # 1. Past expired assignment (valid_to in the past)
        res_expired = await client.post(
            "/api/v1/access-control/assignments",
            headers=admin_headers,
            json={
                "user_id": str(ctx["faculty"].id),
                "role_id": str(ctx["roles"]["FACULTY"].id),
                "scope_type": "DEPARTMENT",
                "scope_unit_id": str(ctx["dept_cse"].id),
                "valid_from": (now - timedelta(days=30)).isoformat(),
                "valid_to": (now - timedelta(days=1)).isoformat(),
                "assignment_reason": "Expired past semester teaching assignment",
            },
        )
        assert res_expired.status_code == 201

        # Check scope -> must be DENIED because assignment is expired
        check_expired = await client.post(
            "/api/v1/access-control/check-scope",
            json={
                "user_id": str(ctx["faculty"].id),
                "permission_code": "academic:attendance:mark",
                "target_unit_id": str(ctx["dept_cse"].id),
            },
        )
        assert check_expired.json()["data"]["allowed"] is False

        # Effective scopes must NOT include the expired assignment
        eff_res1 = await client.get(
            f"/api/v1/access-control/users/{ctx['faculty'].id}/effective-scopes",
            headers=admin_headers,
        )
        assert len(eff_res1.json()["data"]["effective_permissions"]) == 0

        # 2. Future-dated assignment (valid_from in the future)
        res_future = await client.post(
            "/api/v1/access-control/assignments",
            headers=admin_headers,
            json={
                "user_id": str(ctx["dean"].id),
                "role_id": str(ctx["roles"]["DEAN"].id),
                "scope_type": "SCHOOL",
                "scope_unit_id": str(ctx["school_set"].id),
                "valid_from": (now + timedelta(days=7)).isoformat(),
                "valid_to": (now + timedelta(days=365)).isoformat(),
                "assignment_reason": "Upcoming dean appointment effective next week",
            },
        )
        assert res_future.status_code == 201

        # Check scope -> must be DENIED because assignment is not yet active
        check_future = await client.post(
            "/api/v1/access-control/check-scope",
            json={
                "user_id": str(ctx["dean"].id),
                "permission_code": "academic:attendance:approve",
                "target_unit_id": str(ctx["dept_cse"].id),
            },
        )
        assert check_future.json()["data"]["allowed"] is False

        # 3. Create active assignment, revoke it, then reassign
        res_active = await client.post(
            "/api/v1/access-control/assignments",
            headers=admin_headers,
            json={
                "user_id": str(ctx["officer"].id),
                "role_id": str(ctx["roles"]["FACULTY"].id),
                "scope_type": "FUNCTIONAL_UNIT",
                "scope_unit_id": str(ctx["unit_coe"].id),
                "assignment_reason": "Initial appointment",
            },
        )
        active_id = res_active.json()["data"]["id"]

        # Revoke it
        await client.post(
            f"/api/v1/access-control/assignments/{active_id}/revoke",
            headers=admin_headers,
            json={"revocation_reason": "Temporary transfer away"},
        )

        # Reassign again -> creates a NEW assignment record
        res_reassign = await client.post(
            "/api/v1/access-control/assignments",
            headers=admin_headers,
            json={
                "user_id": str(ctx["officer"].id),
                "role_id": str(ctx["roles"]["FACULTY"].id),
                "scope_type": "FUNCTIONAL_UNIT",
                "scope_unit_id": str(ctx["unit_coe"].id),
                "assignment_reason": "Re-deputation back to COE",
            },
        )
        assert res_reassign.status_code == 201
        new_id = res_reassign.json()["data"]["id"]
        assert new_id != active_id

        # Verify old assignment remains queryable in history with status REVOKED
        old_assignment = await client.get(
            f"/api/v1/access-control/assignments/{active_id}",
            headers=admin_headers,
        )
        assert old_assignment.json()["data"]["status"] == "REVOKED"


@pytest.mark.asyncio
async def test_authoritative_hierarchy_traversal_with_academic_programs_and_batches():
    """
    Scenario 14: Authoritative Scope Hierarchy Traversal (Review Area 4):
    Verifies that the resolver traverses actual foreign-key relationships from
    AcademicBatch -> AcademicProgram -> Department -> School -> University,
    without inferring authority from naming conventions.
    """
    async with get_db_session() as session:
        ctx = await create_test_hierarchy(session)
        # Create an AcademicProgram under CSE department
        prog = AcademicProgram(
            department_id=ctx["dept_cse"].id,
            program_code=f"BTECH_CYBER_{uuid.uuid4().hex[:4].upper()}",
            program_name="B.Tech Computer Science and Engineering (Cyber Security)",
            program_type="UNDERGRADUATE",
            duration_years=4,
            total_semesters=8,
            status="active",
        )
        session.add(prog)
        await session.flush()

        # Create an AcademicBatch under the Program
        batch = AcademicBatch(
            program_id=prog.id,
            batch_name="2023-2027 Cohort",
            admission_year=2023,
            graduation_year=2027,
            status="active",
        )
        session.add(batch)
        await session.commit()
        prog_id = prog.id
        batch_id = batch.id

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        admin_headers = {"X-Actor-ID": str(ctx["admin1"].id)}

        # Grant Dean role on SET (School of Engineering & Technology)
        await client.post(
            "/api/v1/access-control/assignments",
            headers=admin_headers,
            json={
                "user_id": str(ctx["dean"].id),
                "role_id": str(ctx["roles"]["DEAN"].id),
                "scope_type": "SCHOOL",
                "scope_unit_id": str(ctx["school_set"].id),
            },
        )

        # 1. Dean checks permission on AcademicProgram -> ALLOW (inherited via Department -> School)
        check_prog = await client.post(
            "/api/v1/access-control/check-scope",
            json={
                "user_id": str(ctx["dean"].id),
                "permission_code": "academic:attendance:approve",
                "target_unit_id": str(prog_id),
            },
        )
        assert check_prog.json()["data"]["allowed"] is True
        assert "downward academic inheritance" in check_prog.json()["data"]["reason"]

        # 2. Dean checks permission on AcademicBatch -> ALLOW (inherited via Program -> Department -> School)
        check_batch = await client.post(
            "/api/v1/access-control/check-scope",
            json={
                "user_id": str(ctx["dean"].id),
                "permission_code": "academic:attendance:approve",
                "target_unit_id": str(batch_id),
            },
        )
        assert check_batch.json()["data"]["allowed"] is True


@pytest.mark.asyncio
async def test_effective_scopes_and_assignments_idor_information_leakage_protection():
    """
    Scenario 15: Security Guardrail: IDOR / Information Leakage Protection (Review Area 5):
    - Unprivileged users (Student) attempting to inspect another user's effective scopes
      or role assignments receive 403 Forbidden.
    - Unprivileged users can view their own effective scopes and role assignments.
    - Privileged administrative actors holding 'access:assignment:read' can inspect
      any user's effective scopes and assignments.
    """
    async with get_db_session() as session:
        ctx = await create_test_hierarchy(session)

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        admin_headers = {"X-Actor-ID": str(ctx["admin1"].id)}

        # Grant Student role to student user
        res_stud = await client.post(
            "/api/v1/access-control/assignments",
            headers=admin_headers,
            json={
                "user_id": str(ctx["student"].id),
                "role_id": str(ctx["roles"]["STUDENT"].id),
                "scope_type": "PERSONAL",
                "scope_unit_id": None,
            },
        )
        student_assignment_id = res_stud.json()["data"]["id"]

        student_headers = {"X-Actor-ID": str(ctx["student"].id)}

        # 1. Student attempts to inspect faculty user's effective scopes -> 403 Forbidden
        leak_check = await client.get(
            f"/api/v1/access-control/users/{ctx['faculty'].id}/effective-scopes",
            headers=student_headers,
        )
        assert leak_check.status_code == 403
        assert "access:assignment:read" in leak_check.json()["error"]["message"]

        # 2. Student views their OWN effective scopes -> 200 OK
        self_check = await client.get(
            f"/api/v1/access-control/users/{ctx['student'].id}/effective-scopes",
            headers=student_headers,
        )
        assert self_check.status_code == 200
        assert self_check.json()["data"]["user_id"] == str(ctx["student"].id)

        # 3. Student attempts to view all institutional assignments -> 403 Forbidden
        list_unauth = await client.get(
            "/api/v1/access-control/assignments",
            headers=student_headers,
        )
        assert list_unauth.status_code == 403

        # 4. Student lists their OWN assignments -> 200 OK
        list_self = await client.get(
            f"/api/v1/access-control/assignments?user_id={ctx['student'].id}",
            headers=student_headers,
        )
        assert list_self.status_code == 200
        assert len(list_self.json()["data"]) == 1

        # 5. Admin holding access:assignment:read inspects student's effective scopes -> 200 OK
        admin_view = await client.get(
            f"/api/v1/access-control/users/{ctx['student'].id}/effective-scopes",
            headers=admin_headers,
        )
        assert admin_view.status_code == 200
        assert admin_view.json()["data"]["user_id"] == str(ctx["student"].id)

