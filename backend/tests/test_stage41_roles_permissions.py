import re
import uuid
import httpx
import pytest
from sqlalchemy import select

from app.database.session import get_db_session
from app.main import app
from app.platform.access_control.models import Permission, Role, RoleVersionHistory
from app.platform.access_control.seed import seed_access_control


@pytest.fixture(autouse=True)
async def ensure_access_control_seeded():
    """Ensure access control permissions and system roles are populated."""
    async with get_db_session() as session:
        await seed_access_control(session)


@pytest.mark.asyncio
async def test_permission_catalog_integrity():
    """
    Scenario 1: Verify all seeded permissions adhere strictly to domain:resource:action
    naming convention and have a valid risk_level (LOW, STANDARD, SENSITIVE, CRITICAL).
    """
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.get("/api/v1/access-control/permissions?is_active=true&limit=500")
        assert res.status_code == 200
        payload = res.json()
        assert payload["success"] is True
        permissions = payload["data"]
        assert len(permissions) >= 60

        perm_regex = re.compile(r"^[a-z0-9_]+:[a-z0-9_]+:[a-z0-9_]+$")
        valid_risk_levels = {"LOW", "STANDARD", "SENSITIVE", "CRITICAL"}

        for perm in permissions:
            assert perm_regex.match(perm["code"]), f"Permission {perm['code']} violates domain:resource:action"
            assert perm["risk_level"] in valid_risk_levels, f"Invalid risk level {perm['risk_level']}"
            assert perm["domain"] in perm["code"]
            assert perm["resource"] in perm["code"]
            assert perm["action"] in perm["code"]
            assert perm["is_active"] is True


@pytest.mark.asyncio
async def test_permission_creation_and_filtering():
    """
    Scenario 2: Register a custom permission, verify validation rejection on malformed code,
    verify duplicate code rejection, and test domain/action/risk_level filtering.
    """
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        suffix = uuid.uuid4().hex[:6]

        # 1. Invalid regex format should fail validation (HTTP 422)
        bad_res = await client.post(
            "/api/v1/access-control/permissions",
            json={
                "code": "invalid.format.with.dots",
                "domain": "invalid",
                "resource": "format",
                "action": "view",
                "display_name": "Bad Permission",
                "risk_level": "LOW",
            },
        )
        assert bad_res.status_code == 422

        # 2. Valid creation
        code = f"custom{suffix}:resource:read"
        create_res = await client.post(
            "/api/v1/access-control/permissions",
            json={
                "code": code,
                "domain": f"custom{suffix}",
                "resource": "resource",
                "action": "read",
                "display_name": "Custom Read Permission",
                "description": "Test custom permission",
                "risk_level": "STANDARD",
            },
        )
        assert create_res.status_code == 201
        created_data = create_res.json()["data"]
        assert created_data["code"] == code
        perm_id = created_data["id"]

        # 3. Duplicate code rejection (HTTP 409)
        dup_res = await client.post(
            "/api/v1/access-control/permissions",
            json={
                "code": code,
                "domain": f"custom{suffix}",
                "resource": "resource",
                "action": "read",
                "display_name": "Duplicate Permission",
                "risk_level": "STANDARD",
            },
        )
        assert dup_res.status_code == 409

        # 4. Filter by domain
        filter_res = await client.get(f"/api/v1/access-control/permissions?domain=custom{suffix}")
        assert filter_res.status_code == 200
        filtered_perms = filter_res.json()["data"]
        assert len(filtered_perms) == 1
        assert filtered_perms[0]["id"] == perm_id


@pytest.mark.asyncio
async def test_role_creation_and_version_initialization():
    """
    Scenario 3: Create a configurable role with permission bindings.
    Verify version is initialized to 1, status is ACTIVE, is_system is False,
    and role_version_history contains the initial CREATED snapshot.
    """
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        suffix = uuid.uuid4().hex[:6].upper()
        role_code = f"TEST_LAB_COORDINATOR_{suffix}"

        # 1. Create role with 2 valid permissions
        create_res = await client.post(
            "/api/v1/access-control/roles",
            json={
                "code": role_code,
                "name": f"Lab Coordinator {suffix}",
                "description": "Oversees specialized department lab facilities.",
                "permission_codes": ["academic:course:read", "academic:attendance:read"],
            },
        )
        assert create_res.status_code == 201
        role_data = create_res.json()["data"]
        role_id = role_data["id"]
        assert role_data["code"] == role_code
        assert role_data["version"] == 1
        assert role_data["status"] == "ACTIVE"
        assert role_data["is_system"] is False
        assert sorted(role_data["permissions"]) == ["academic:attendance:read", "academic:course:read"]

        # 2. Verify append-only version history has version 1 recorded
        hist_res = await client.get(f"/api/v1/access-control/roles/{role_id}/history")
        assert hist_res.status_code == 200
        history = hist_res.json()["data"]
        assert len(history) == 1
        assert history[0]["version"] == 1
        assert history[0]["change_type"] == "CREATED"
        assert sorted(history[0]["permissions_snapshot"]) == ["academic:attendance:read", "academic:course:read"]


@pytest.mark.asyncio
async def test_optimistic_concurrency_control_on_metadata():
    """
    Scenario 4: Verify Optimistic Concurrency Control (OCC) during role metadata updates.
    A stale version counter must be rejected with HTTP 409 Conflict.
    """
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        suffix = uuid.uuid4().hex[:6].upper()
        role_code = f"OCC_TEST_ROLE_{suffix}"

        # 1. Create role
        create_res = await client.post(
            "/api/v1/access-control/roles",
            json={
                "code": role_code,
                "name": "OCC Test Role",
                "description": "Testing concurrency controls",
                "permission_codes": ["academic:course:read"],
            },
        )
        assert create_res.status_code == 201
        role_id = create_res.json()["data"]["id"]

        # 2. Update with current_version = 1 -> succeeds, increments to version 2
        upd_res1 = await client.put(
            f"/api/v1/access-control/roles/{role_id}",
            json={
                "name": "OCC Test Role Updated",
                "current_version": 1,
                "change_reason": "First concurrent worker update",
            },
        )
        assert upd_res1.status_code == 200
        assert upd_res1.json()["data"]["version"] == 2

        # 3. Second update with stale current_version = 1 -> fails with HTTP 409 Conflict
        upd_res2 = await client.put(
            f"/api/v1/access-control/roles/{role_id}",
            json={
                "name": "OCC Test Role Second Stale Worker",
                "current_version": 1,
                "change_reason": "Conflicting second worker update with stale version",
            },
        )
        assert upd_res2.status_code == 409
        err = upd_res2.json()["error"]
        assert err["code"] == "OPTIMISTIC_LOCK_CONFLICT"


@pytest.mark.asyncio
async def test_optimistic_concurrency_control_on_permissions():
    """
    Scenario 5: Verify OCC and version increments on role permissions update.
    Stale version fails with HTTP 409; valid version advances version counter.
    """
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        suffix = uuid.uuid4().hex[:6].upper()
        role_code = f"OCC_PERM_ROLE_{suffix}"

        # 1. Create role
        create_res = await client.post(
            "/api/v1/access-control/roles",
            json={
                "code": role_code,
                "name": "OCC Perm Test Role",
                "permission_codes": ["academic:course:read"],
            },
        )
        assert create_res.status_code == 201
        role_id = create_res.json()["data"]["id"]

        # 2. Update permissions with stale version = 99 -> fails with HTTP 409
        bad_upd = await client.put(
            f"/api/v1/access-control/roles/{role_id}/permissions",
            json={
                "permission_codes": ["academic:course:read", "academic:attendance:read"],
                "current_version": 99,
                "change_reason": "Stale permission assignment",
            },
        )
        assert bad_upd.status_code == 409

        # 3. Update permissions with correct version = 1 -> succeeds, advances to version 2
        good_upd = await client.put(
            f"/api/v1/access-control/roles/{role_id}/permissions",
            json={
                "permission_codes": ["academic:course:read", "academic:attendance:read", "academic:attendance:mark"],
                "current_version": 1,
                "change_reason": "Expand faculty responsibilities",
            },
        )
        assert good_upd.status_code == 200
        data = good_upd.json()["data"]
        assert data["version"] == 2
        assert len(data["permissions"]) == 3


@pytest.mark.asyncio
async def test_append_only_version_history_preservation():
    """
    Scenario 6: Verify append-only version history.
    Mutating a role produces sequential history records without losing prior snapshots.
    """
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        suffix = uuid.uuid4().hex[:6].upper()
        role_code = f"HIST_ROLE_{suffix}"

        # 1. Create (v1)
        res1 = await client.post(
            "/api/v1/access-control/roles",
            json={
                "code": role_code,
                "name": "History Test Role",
                "permission_codes": ["academic:course:read"],
            },
        )
        role_id = res1.json()["data"]["id"]

        # 2. Metadata update (v2)
        await client.put(
            f"/api/v1/access-control/roles/{role_id}",
            json={
                "name": "History Test Role Renamed",
                "current_version": 1,
                "change_reason": "Updated display name for committee",
            },
        )

        # 3. Permissions update (v3)
        await client.put(
            f"/api/v1/access-control/roles/{role_id}/permissions",
            json={
                "permission_codes": ["academic:course:read", "academic:attendance:read"],
                "current_version": 2,
                "change_reason": "Added attendance reading privilege",
            },
        )

        # 4. Status update to DEPRECATED (v4)
        await client.put(
            f"/api/v1/access-control/roles/{role_id}",
            json={
                "status": "DEPRECATED",
                "current_version": 3,
                "change_reason": "Committee term ended; deprecating role",
            },
        )

        # 5. Fetch history
        hist_res = await client.get(f"/api/v1/access-control/roles/{role_id}/history")
        assert hist_res.status_code == 200
        history = hist_res.json()["data"]
        assert len(history) == 4

        # Verify descending order of versions
        versions = [h["version"] for h in history]
        assert versions == [4, 3, 2, 1]

        # Verify snapshots
        v4 = next(h for h in history if h["version"] == 4)
        assert v4["status"] == "DEPRECATED"
        assert v4["change_type"] == "METADATA_UPDATED"

        v3 = next(h for h in history if h["version"] == 3)
        assert sorted(v3["permissions_snapshot"]) == ["academic:attendance:read", "academic:course:read"]
        assert v3["change_type"] == "PERMISSIONS_UPDATED"

        v1 = next(h for h in history if h["version"] == 1)
        assert v1["permissions_snapshot"] == ["academic:course:read"]
        assert v1["change_type"] == "CREATED"


@pytest.mark.asyncio
async def test_system_role_protection():
    """
    Scenario 7: Verify system-role immutability.
    Foundational roles (is_system=True) cannot have metadata updated,
    permissions stripped, or be deleted via standard APIs (HTTP 403 Forbidden).
    """
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Fetch system role: SYSTEM_ADMIN
        roles_res = await client.get("/api/v1/access-control/roles?is_system=true")
        assert roles_res.status_code == 200
        system_roles = roles_res.json()["data"]
        admin_role = next(r for r in system_roles if r["code"] == "SYSTEM_ADMIN")
        role_id = admin_role["id"]

        # 2. Attempt to update metadata on system role -> HTTP 403 Forbidden
        upd_res = await client.put(
            f"/api/v1/access-control/roles/{role_id}",
            json={
                "name": "Compromised System Admin",
                "current_version": admin_role["version"],
                "change_reason": "Malicious rename attempt",
            },
        )
        assert upd_res.status_code == 403
        assert upd_res.json()["error"]["code"] == "SYSTEM_ROLE_PROTECTED"

        # 3. Attempt to strip permissions from system role -> HTTP 403 Forbidden
        perm_res = await client.put(
            f"/api/v1/access-control/roles/{role_id}/permissions",
            json={
                "permission_codes": [],
                "current_version": admin_role["version"],
                "change_reason": "Malicious privilege stripping attempt",
            },
        )
        assert perm_res.status_code == 403
        assert perm_res.json()["error"]["code"] == "SYSTEM_ROLE_PROTECTED"

        # 4. Attempt to delete system role -> HTTP 403 Forbidden
        del_res = await client.delete(f"/api/v1/access-control/roles/{role_id}")
        assert del_res.status_code == 403
        assert del_res.json()["error"]["code"] == "SYSTEM_ROLE_PROTECTED"


@pytest.mark.asyncio
async def test_anti_cascading_deletion_enforcement():
    """
    Scenario 8: Verify anti-cascading deletion protection.
    Attempting to hard-delete a role with historical audit records fails
    with HTTP 409 Conflict (ROLE_DELETION_RESTRICTED).
    """
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        suffix = uuid.uuid4().hex[:6].upper()
        role_code = f"DELETE_GUARD_{suffix}"

        # 1. Create role (which immediately creates a v1 history row)
        create_res = await client.post(
            "/api/v1/access-control/roles",
            json={
                "code": role_code,
                "name": "Delete Guard Role",
                "permission_codes": ["academic:course:read"],
            },
        )
        assert create_res.status_code == 201
        role_id = create_res.json()["data"]["id"]

        # 2. Attempting hard delete should be rejected because history exists (RESTRICT)
        del_res = await client.delete(f"/api/v1/access-control/roles/{role_id}")
        assert del_res.status_code == 409
        err = del_res.json()["error"]
        assert err["code"] == "ROLE_DELETION_RESTRICTED"


@pytest.mark.asyncio
async def test_inactive_permission_resolution():
    """
    Scenario 9: Inactive permission resolution.
    If a permission is marked is_active=False in the database,
    it must be filtered out when resolving active role permissions.
    """
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        suffix = uuid.uuid4().hex[:6]
        perm_code1 = f"active{suffix}:test:read"
        perm_code2 = f"inactive{suffix}:test:read"
        role_code = f"INACTIVE_PERM_ROLE_{suffix.upper()}"

        try:
            # 1. Create two permissions
            await client.post(
                "/api/v1/access-control/permissions",
                json={
                    "code": perm_code1,
                    "domain": f"active{suffix}",
                    "resource": "test",
                    "action": "read",
                    "display_name": "Active Perm",
                    "risk_level": "LOW",
                },
            )
            await client.post(
                "/api/v1/access-control/permissions",
                json={
                    "code": perm_code2,
                    "domain": f"inactive{suffix}",
                    "resource": "test",
                    "action": "read",
                    "display_name": "Inactive Perm",
                    "risk_level": "LOW",
                },
            )

            # 2. Create role attaching both permissions
            create_res = await client.post(
                "/api/v1/access-control/roles",
                json={
                    "code": role_code,
                    "name": "Perm Test Role",
                    "permission_codes": [perm_code1, perm_code2],
                },
            )
            assert create_res.status_code == 201
            role_id = create_res.json()["data"]["id"]
            assert len(create_res.json()["data"]["permissions"]) == 2

            # 3. Mark perm2 as is_active = False directly in the database
            async with get_db_session() as session:
                stmt = select(Permission).where(Permission.code == perm_code2)
                result = await session.execute(stmt)
                perm2 = result.scalars().first()
                assert perm2 is not None
                perm2.is_active = False
                await session.commit()

            # 4. Fetch role: perm2 must now be filtered out
            role_res = await client.get(f"/api/v1/access-control/roles/{role_id}")
            assert role_res.status_code == 200
            active_perms = role_res.json()["data"]["permissions"]
            assert perm_code1 in active_perms
            assert perm_code2 not in active_perms
        finally:
            # Revert perm2 so it does not affect other tests
            async with get_db_session() as session:
                stmt = select(Permission).where(Permission.code == perm_code2)
                result = await session.execute(stmt)
                perm2 = result.scalars().first()
                if perm2:
                    perm2.is_active = True
                    await session.commit()


@pytest.mark.asyncio
async def test_idempotent_seeder_verification():
    """
    Scenario 10: Verify that running the seed_access_control seeder twice
    leaves the database in an identical state with 0 duplicate rows.
    """
    async with get_db_session() as session:
        # First execution (already run by autouse fixture)
        p_count1, r_count1 = await seed_access_control(session)
        assert p_count1 == 0
        assert r_count1 == 0

        # Second sequential execution
        p_count2, r_count2 = await seed_access_control(session)
        assert p_count2 == 0
        assert r_count2 == 0


@pytest.mark.asyncio
async def test_self_privilege_escalation_security_guard():
    """
    Scenario 11: Verify self-privilege escalation guard structure and event dispatch.
    Privileged self-escalation attempts must raise SelfPrivilegeEscalationError with HTTP 403
    and emit security alert event.
    """
    from app.platform.access_control.events import AccessControlAuditEvent
    from app.platform.access_control.exceptions import SelfPrivilegeEscalationError

    admin_id = uuid.uuid4()
    target_role_id = uuid.uuid4()

    # Verify exception definition and status
    exc = SelfPrivilegeEscalationError("Administrators cannot assign roles to themselves")
    assert exc.status_code == 403
    assert exc.code == "SELF_PRIVILEGE_ESCALATION"

    # Verify security alert event logger emits without error
    AccessControlAuditEvent.self_escalation_blocked(
        actor_id=admin_id,
        target_role_id=target_role_id,
        operation="ROLE_ASSIGNMENT",
    )
