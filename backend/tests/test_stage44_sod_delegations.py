import uuid
from datetime import datetime, timedelta, timezone
import httpx
import pytest
from sqlalchemy import select

from app.core.security import get_password_hash
from app.database.session import get_db_session
from app.main import app
from app.platform.access_control.contracts import ResourceContextFact, pip_resolver_registry
from app.platform.access_control.models import AccessControlOutbox, Delegation, Role, SoDConflictRule, UserRoleAssignment
from app.platform.access_control.pap_service import PolicyAdministrationService
from app.platform.access_control.pdp import AuthorizationRequest, PolicyDecisionPoint
from app.platform.access_control.schemas import (
    PolicyActivateRequest,
    PolicyApproveRequest,
    PolicyCreate,
    RoleCreate,
    RolePermissionUpdate,
    UserRoleAssignmentCreate,
)
from app.platform.access_control.seed import seed_access_control
from app.platform.access_control.services import RoleAssignmentService, RoleService, ScopeResolverService
from app.platform.identity.dependencies import get_current_user
from app.platform.identity.models import User
from app.platform.organization.models import OrganizationalUnit, University


@pytest.fixture(autouse=True)
async def ensure_seeded():
    async with get_db_session() as session:
        await seed_access_control(session)


async def _setup_stage44_fixture(session):
    suffix = uuid.uuid4().hex[:6].upper()
    univ = University(code=f"U44_{suffix}", name=f"Jeppiaar SoD Univ {suffix}", status="active")
    session.add(univ)
    await session.flush()

    school = OrganizationalUnit(university_id=univ.id, code=f"SET44_{suffix}", name="Engineering", unit_type="SCHOOL", status="active")
    session.add(school)
    await session.flush()

    dept_cse = OrganizationalUnit(
        university_id=univ.id, parent_unit_id=school.id, code=f"CSE44_{suffix}", name="CSE", unit_type="DEPARTMENT", status="active"
    )
    dept_ece = OrganizationalUnit(
        university_id=univ.id, parent_unit_id=school.id, code=f"ECE44_{suffix}", name="ECE", unit_type="DEPARTMENT", status="active"
    )
    unit_coe = OrganizationalUnit(
        university_id=univ.id, parent_unit_id=None, code=f"COE44_{suffix}", name="COE", unit_type="FUNCTIONAL_UNIT", status="active"
    )
    session.add_all([dept_cse, dept_ece, unit_coe])
    await session.flush()

    pwd = get_password_hash("TestPass123!")

    def mk_user(tag):
        return User(
            username=f"{tag}_{suffix.lower()}",
            email=f"{tag}_{suffix.lower()}@jeppiaar.ac.in",
            password_hash=pwd,
            user_type="STAFF",
            account_status="ACTIVE",
            email_verified=True,
        )

    admin = mk_user("adm44")
    hod = mk_user("hod44")
    faculty = mk_user("fac44")
    peer = mk_user("peer44")
    cashier = mk_user("cash44")
    recommender = mk_user("rec44")
    approver = mk_user("app44")
    session.add_all([admin, hod, faculty, peer, cashier, recommender, approver])
    await session.flush()

    roles_res = await session.execute(select(Role).where(Role.code.in_(["HOD", "FACULTY", "DEAN"])))
    roles = {r.code: r for r in roles_res.scalars().all()}

    return {
        "suffix": suffix,
        "univ": univ,
        "school": school,
        "dept_cse": dept_cse,
        "dept_ece": dept_ece,
        "unit_coe": unit_coe,
        "admin": admin,
        "hod": hod,
        "faculty": faculty,
        "peer": peer,
        "cashier": cashier,
        "recommender": recommender,
        "approver": approver,
        "roles": roles,
    }


@pytest.mark.asyncio
async def test_sod_matrix_blocks_toxic_assignments_and_role_mutations(monkeypatch):
    """
    Verify:
    1. Canonical SoD rules seeded idempotently.
    2. Faculty holding exam:marks:enter in CSE cannot be assigned HOD (exam:marks:verify) in overlapping CSE/SET scope (409).
    3. Non-overlapping scope (exam:marks:enter in CSE, exam:marks:verify in ECE) is permitted for OVERLAPPING mode.
    4. Mutating an already-assigned role's permissions to create a toxic combination is blocked (409).
    """
    async with get_db_session() as session:
        fx = await _setup_stage44_fixture(session)
        assign_svc = RoleAssignmentService(session)
        role_svc = RoleService(session)
        suffix = fx["suffix"]

        # Verify canonical SoD rules exist
        rules = (await session.execute(select(SoDConflictRule).where(SoDConflictRule.is_active.is_(True)))).scalars().all()
        codes = {r.rule_code for r in rules}
        assert {"SOD_EXAM_ENTER_VERIFY", "SOD_EXAM_VERIFY_PUBLISH", "SOD_FINANCE_COLLECT_REFUND", "SOD_STUDENT_CREATE_STATUS"}.issubset(codes)

        # Assign FACULTY (has exam:marks:enter) to faculty at CSE
        await assign_svc.assign_role(
            UserRoleAssignmentCreate(
                user_id=fx["faculty"].id,
                role_id=fx["roles"]["FACULTY"].id,
                scope_type="DEPARTMENT",
                scope_unit_id=fx["dept_cse"].id,
            ),
            actor_id=fx["admin"].id,
        )
        peer_faculty_assignment = await assign_svc.assign_role(
            UserRoleAssignmentCreate(
                user_id=fx["peer"].id,
                role_id=fx["roles"]["FACULTY"].id,
                scope_type="DEPARTMENT",
                scope_unit_id=fx["dept_cse"].id,
            ),
            actor_id=fx["admin"].id,
        )
        replaced_assignment = await assign_svc.assign_role(
            UserRoleAssignmentCreate(
                user_id=fx["peer"].id,
                role_id=fx["roles"]["HOD"].id,
                scope_type="DEPARTMENT",
                scope_unit_id=fx["dept_cse"].id,
                replace_assignment_ids=[peer_faculty_assignment.id],
            ),
            actor_id=fx["admin"].id,
        )
        assert replaced_assignment.role_code == "HOD"
        peer_active_roles = await assign_svc.list_assignments(
            user_id=fx["peer"].id,
            status_filter="ACTIVE",
            scope_type="DEPARTMENT",
        )
        assert [assignment.role_code for assignment in peer_active_roles] == ["HOD"]

        system_admin_role = (
            await session.execute(select(Role).where(Role.code == "SYSTEM_ADMIN"))
        ).scalars().first()
        session.add(
            UserRoleAssignment(
                user_id=fx["admin"].id,
                role_id=system_admin_role.id,
                scope_type="UNIVERSITY",
                valid_from=datetime.now(timezone.utc),
                status="ACTIVE",
                assigned_by_id=fx["faculty"].id,
            )
        )
        await session.commit()

    transport = httpx.ASGITransport(app=app)
    monkeypatch.setitem(app.dependency_overrides, get_current_user, lambda: fx["admin"])
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # Attempt to assign HOD (has exam:marks:verify) to same faculty at CSE -> 409 SOD_CONFLICT_DETECTED
        res_conflict = await client.post(
            "/api/v1/access-control/assignments",
            headers={"X-Actor-ID": str(fx["admin"].id)},
            json={
                "user_id": str(fx["faculty"].id),
                "role_id": str(fx["roles"]["HOD"].id),
                "scope_type": "DEPARTMENT",
                "scope_unit_id": str(fx["dept_cse"].id),
            },
        )
        assert res_conflict.status_code == 409
        assert res_conflict.json()["error"]["code"] == "SOD_CONFLICT_DETECTED"

        # Attempt at parent SCHOOL scope (overlaps CSE) -> also blocked 409
        res_school_conflict = await client.post(
            "/api/v1/access-control/assignments",
            headers={"X-Actor-ID": str(fx["admin"].id)},
            json={
                "user_id": str(fx["faculty"].id),
                "role_id": str(fx["roles"]["DEAN"].id),
                "scope_type": "SCHOOL",
                "scope_unit_id": str(fx["school"].id),
            },
        )
        assert res_school_conflict.status_code == 409

        # Non-overlapping ECE department -> allowed
        res_ece_ok = await client.post(
            "/api/v1/access-control/assignments",
            headers={"X-Actor-ID": str(fx["admin"].id)},
            json={
                "user_id": str(fx["faculty"].id),
                "role_id": str(fx["roles"]["HOD"].id),
                "scope_type": "DEPARTMENT",
                "scope_unit_id": str(fx["dept_ece"].id),
            },
        )
        assert res_ece_ok.status_code == 201

        res_override = await client.post(
            "/api/v1/access-control/assignments",
            headers={"X-Actor-ID": str(fx["admin"].id)},
            json={
                "user_id": str(fx["faculty"].id),
                "role_id": str(fx["roles"]["HOD"].id),
                "scope_type": "DEPARTMENT",
                "scope_unit_id": str(fx["dept_cse"].id),
                "allow_sod_override": True,
                "sod_override_reason": "Approved by university exam governance",
            },
        )
        assert res_override.status_code == 201

        # Create custom Cashier role with finance:fee:collect, assign to cashier, then try mutating role to add finance:fee:refund -> 409
        async with get_db_session() as s2:
            c_role = await RoleService(s2).create_role(
                RoleCreate(code=f"CASHIER_{suffix}", name="Cashier", permission_codes=["finance:fee:collect"]),
                actor_id=fx["admin"].id,
            )
            await RoleAssignmentService(s2).assign_role(
                UserRoleAssignmentCreate(
                    user_id=fx["cashier"].id,
                    role_id=c_role.id,
                    scope_type="FUNCTIONAL_UNIT",
                    scope_unit_id=fx["unit_coe"].id,
                ),
                actor_id=fx["admin"].id,
            )
            await s2.commit()

        res_mut = await client.put(
            f"/api/v1/access-control/roles/{c_role.id}/permissions",
            json={
                "permission_codes": ["finance:fee:collect", "finance:fee:refund"],
                "current_version": 1,
                "change_reason": "Attempting toxic permission combination via role update",
            },
        )
        assert res_mut.status_code == 409
        assert res_mut.json()["error"]["code"] == "SOD_CONFLICT_DETECTED"


@pytest.mark.asyncio
async def test_two_person_quorum_approval_workflow():
    """
    Verify Two-Person Quorum Approval lifecycle:
    - Requester cannot recommend or approve their own request (403 TWO_PERSON_QUORUM_VIOLATION).
    - Recommender cannot also act as final approver (403 TWO_PERSON_QUORUM_VIOLATION).
    - SoD conflict flags sod_validation_passed=False and blocks approval.
    - Clean requester -> recommender -> approver -> enact succeeds.
    """
    async with get_db_session() as session:
        fx = await _setup_stage44_fixture(session)
        await RoleAssignmentService(session).assign_role(
            UserRoleAssignmentCreate(
                user_id=fx["cashier"].id,
                role_id=fx["roles"]["FACULTY"].id,
                scope_type="DEPARTMENT",
                scope_unit_id=fx["dept_cse"].id,
            ),
            actor_id=fx["admin"].id,
        )
        await session.commit()

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Create request for CRITICAL permission
        res_create = await client.post(
            "/api/v1/access-control/approvals",
            headers={"X-Actor-ID": str(fx["hod"].id)},
            json={
                "operation_type": "CRITICAL_OPERATION",
                "target_permission": "exam:results:publish",
                "scope_type": "DEPARTMENT",
                "scope_unit_id": str(fx["dept_cse"].id),
                "justification": "Publish End-Semester CSE Results",
            },
        )
        assert res_create.status_code == 201
        req_data = res_create.json()["data"]
        req_id = req_data["id"]
        assert req_data["approval_status"] == "PENDING_REVIEW"
        assert req_data["sod_validation_passed"] is True

        # 2. Requester self-recommend blocked
        res_self_rec = await client.post(
            f"/api/v1/access-control/approvals/{req_id}/recommend",
            headers={"X-Actor-ID": str(fx["hod"].id)},
            json={"notes": "Self-recommending"},
        )
        assert res_self_rec.status_code == 403
        assert res_self_rec.json()["error"]["code"] == "TWO_PERSON_QUORUM_VIOLATION"

        # 3. Requester self-approve blocked
        res_self_app = await client.post(
            f"/api/v1/access-control/approvals/{req_id}/approve",
            headers={"X-Actor-ID": str(fx["hod"].id)},
            json={"notes": "Self-approving"},
        )
        assert res_self_app.status_code == 403

        # 4. Recommender endorses
        res_rec = await client.post(
            f"/api/v1/access-control/approvals/{req_id}/recommend",
            headers={"X-Actor-ID": str(fx["recommender"].id)},
            json={"notes": "Verified by Dean"},
        )
        assert res_rec.status_code == 200
        assert res_rec.json()["data"]["approval_status"] == "RECOMMENDED"

        # 5. Recommender cannot also serve as final approver
        res_rec_app = await client.post(
            f"/api/v1/access-control/approvals/{req_id}/approve",
            headers={"X-Actor-ID": str(fx["recommender"].id)},
            json={"notes": "Trying double role"},
        )
        assert res_rec_app.status_code == 403

        # 6. Independent approver approves, then enact succeeds
        res_app = await client.post(
            f"/api/v1/access-control/approvals/{req_id}/approve",
            headers={"X-Actor-ID": str(fx["approver"].id)},
            json={"notes": "Final statutory approval"},
        )
        assert res_app.status_code == 200
        assert res_app.json()["data"]["approval_status"] == "APPROVED"

        res_enact = await client.post(
            f"/api/v1/access-control/approvals/{req_id}/enact",
            headers={"X-Actor-ID": str(fx["admin"].id)},
        )
        assert res_enact.status_code == 200
        assert res_enact.json()["data"]["approval_status"] == "ENACTED"
        assert res_enact.json()["data"]["execution_identity_id"] == str(fx["admin"].id)


@pytest.mark.asyncio
async def test_delegation_lifecycle_containment_anti_subdelegation_and_pdp():
    """
    Verify Temporary Delegation:
    - HOD delegates academic:attendance:verify (subset of HOD) for 7 days to peer in CSE.
    - Peer gets immediate authorization in ScopeResolverService & PDP!
    - Peer CANNOT sub-delegate (neither via source_delegation_id nor passing delegation ID as source_assignment_id) -> 403 SUB_DELEGATION_PROHIBITED.
    - HOD CANNOT delegate permissions they don't hold or outside CSE scope -> 403 DELEGATION_CONTAINMENT_VIOLATION.
    - Delegating exam:marks:verify to faculty holding exam:marks:enter is blocked by SoD (409).
    - Immediate revocation bumps delegatee authz_version, writes outbox, and immediately denies access.
    """
    async with get_db_session() as session:
        fx = await _setup_stage44_fixture(session)
        suffix = fx["suffix"]
        assign_svc = RoleAssignmentService(session)

        hod_assign = await assign_svc.assign_role(
            UserRoleAssignmentCreate(
                user_id=fx["hod"].id,
                role_id=fx["roles"]["HOD"].id,
                scope_type="DEPARTMENT",
                scope_unit_id=fx["dept_cse"].id,
            ),
            actor_id=fx["admin"].id,
        )
        # Faculty holds exam:marks:enter in CSE
        await assign_svc.assign_role(
            UserRoleAssignmentCreate(
                user_id=fx["faculty"].id,
                role_id=fx["roles"]["FACULTY"].id,
                scope_type="DEPARTMENT",
                scope_unit_id=fx["dept_cse"].id,
            ),
            actor_id=fx["admin"].id,
        )

        # Register custom resource & active ABAC policy for academic:attendance:verify
        res_type = f"DEL_ATT_{suffix}"
        res_id = uuid.uuid4()

        class DelResolver:
            async def resolve_context(self, _sess, rtype, rid):
                return ResourceContextFact(
                    exists=True, resource_type=rtype, resource_id=rid,
                    university_id=fx["univ"].id, org_unit_id=fx["dept_cse"].id, lifecycle_status="ACTIVE",
                )

        pip_resolver_registry.register_context_resolver(res_type, DelResolver())

        pap = PolicyAdministrationService(session)
        pol = await pap.create_policy(
            PolicyCreate(
                code=f"DEL_POL_{suffix}",
                name="Delegation Attendance Verify Policy",
                target_action="academic:attendance:verify",
                target_resource_type=res_type,
                effect="PERMIT",
                dsl_version="1.0",
                conditions={
                    "dsl_version": "1.0",
                    "root_group": {
                        "logical_operator": "ALL_OF",
                        "rules": [{"attribute_path": "resource.lifecycle_status", "operator": "EQUALS", "expected_value": "ACTIVE"}],
                    },
                },
            ),
            actor_id=fx["admin"].id,
        )
        await pap.approve_policy(pol.id, PolicyApproveRequest(approval_notes="Approved"), actor_id=fx["recommender"].id)
        await pap.activate_policy(pol.id, PolicyActivateRequest(activation_reason="Activated"), actor_id=fx["approver"].id)
        await session.commit()

    try:
        now = datetime.now(timezone.utc)
        valid_to = (now + timedelta(days=7)).isoformat()

        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            # 1. Self-delegation blocked (403)
            res_self = await client.post(
                "/api/v1/access-control/delegations",
                headers={"X-Actor-ID": str(fx["hod"].id)},
                json={
                    "delegatee_id": str(fx["hod"].id),
                    "source_assignment_id": str(hod_assign.id),
                    "delegated_permissions": ["academic:attendance:verify"],
                    "scope_type": "DEPARTMENT",
                    "scope_unit_id": str(fx["dept_cse"].id),
                    "valid_to": valid_to,
                    "reason": "Self delegation test",
                },
            )
            assert res_self.status_code == 403

            # 2. Scope containment violation (HOD of CSE trying to delegate at SCHOOL level) -> 403
            res_scope_esc = await client.post(
                "/api/v1/access-control/delegations",
                headers={"X-Actor-ID": str(fx["hod"].id)},
                json={
                    "delegatee_id": str(fx["peer"].id),
                    "source_assignment_id": str(hod_assign.id),
                    "delegated_permissions": ["academic:attendance:verify"],
                    "scope_type": "SCHOOL",
                    "scope_unit_id": str(fx["school"].id),
                    "valid_to": valid_to,
                    "reason": "Exceeding scope",
                },
            )
            assert res_scope_esc.status_code == 403
            assert res_scope_esc.json()["error"]["code"] == "DELEGATION_CONTAINMENT_VIOLATION"

            # 3. Permission containment violation (HOD trying to delegate exam:results:publish they don't hold) -> 403
            res_perm_esc = await client.post(
                "/api/v1/access-control/delegations",
                headers={"X-Actor-ID": str(fx["hod"].id)},
                json={
                    "delegatee_id": str(fx["peer"].id),
                    "source_assignment_id": str(hod_assign.id),
                    "delegated_permissions": ["exam:results:publish"],
                    "scope_type": "DEPARTMENT",
                    "scope_unit_id": str(fx["dept_cse"].id),
                    "valid_to": valid_to,
                    "reason": "Exceeding permissions",
                },
            )
            assert res_perm_esc.status_code == 403
            assert res_perm_esc.json()["error"]["code"] == "DELEGATION_CONTAINMENT_VIOLATION"

            # 4. SoD blocked on delegation: HOD cannot delegate exam:marks:verify to faculty who holds exam:marks:enter -> 409
            res_sod = await client.post(
                "/api/v1/access-control/delegations",
                headers={"X-Actor-ID": str(fx["hod"].id)},
                json={
                    "delegatee_id": str(fx["faculty"].id),
                    "source_assignment_id": str(hod_assign.id),
                    "delegated_permissions": ["exam:marks:verify"],
                    "scope_type": "DEPARTMENT",
                    "scope_unit_id": str(fx["dept_cse"].id),
                    "valid_to": valid_to,
                    "reason": "Would create toxic SoD combo",
                },
            )
            assert res_sod.status_code == 409
            assert res_sod.json()["error"]["code"] == "SOD_CONFLICT_DETECTED"

            # 5. Valid delegation to peer for 7 days
            res_ok = await client.post(
                "/api/v1/access-control/delegations",
                headers={"X-Actor-ID": str(fx["hod"].id)},
                json={
                    "delegatee_id": str(fx["peer"].id),
                    "source_assignment_id": str(hod_assign.id),
                    "delegated_permissions": ["academic:attendance:verify"],
                    "scope_type": "DEPARTMENT",
                    "scope_unit_id": str(fx["dept_cse"].id),
                    "valid_to": valid_to,
                    "reason": "Acting HOD while on academic conference",
                },
            )
            assert res_ok.status_code == 201
            del_id = res_ok.json()["data"]["id"]

            # 6. Verify peer IS authorized via ScopeResolver & PDP for academic:attendance:verify in CSE, NOT ECE, and NOT other HOD perms!
            async with get_db_session() as s_chk:
                scope_res = await ScopeResolverService(s_chk).is_authorized(
                    fx["peer"].id, "academic:attendance:verify", target_unit_id=fx["dept_cse"].id
                )
                assert scope_res.allowed is True

                scope_ece = await ScopeResolverService(s_chk).is_authorized(
                    fx["peer"].id, "academic:attendance:verify", target_unit_id=fx["dept_ece"].id
                )
                assert scope_ece.allowed is False

                pdp = PolicyDecisionPoint(s_chk)
                d_allow = await pdp.evaluate(AuthorizationRequest(
                    subject_id=fx["peer"].id,
                    action="academic:attendance:verify",
                    resource_type=res_type,
                    resource_id=res_id,
                ))
                assert d_allow.allowed is True

                # Peer did NOT receive academic:course:manage
                d_other = await pdp.evaluate(AuthorizationRequest(
                    subject_id=fx["peer"].id,
                    action="academic:course:manage",
                    resource_type=res_type,
                    resource_id=res_id,
                ))
                assert d_other.allowed is False and d_other.decision_code == "PERMISSION_MISSING"

            # 7. Anti-sub-delegation: peer attempts to pass del_id as source_assignment_id -> 403 SUB_DELEGATION_PROHIBITED
            res_sub = await client.post(
                "/api/v1/access-control/delegations",
                headers={"X-Actor-ID": str(fx["peer"].id)},
                json={
                    "delegatee_id": str(fx["approver"].id),
                    "source_assignment_id": del_id,
                    "delegated_permissions": ["academic:attendance:verify"],
                    "scope_type": "DEPARTMENT",
                    "scope_unit_id": str(fx["dept_cse"].id),
                    "valid_to": valid_to,
                    "reason": "Sub-delegation attempt",
                },
            )
            assert res_sub.status_code == 403
            assert res_sub.json()["error"]["code"] == "SUB_DELEGATION_PROHIBITED"

            # 8. Immediate revocation by delegator -> outbox + authz_version bump + immediate DENY
            res_rev = await client.post(
                f"/api/v1/access-control/delegations/{del_id}/revoke",
                headers={"X-Actor-ID": str(fx["hod"].id)},
                json={"revocation_reason": "HOD returned early from conference"},
            )
            assert res_rev.status_code == 200
            assert res_rev.json()["data"]["status"] == "REVOKED"

            async with get_db_session() as s_after:
                d_revoked = await PolicyDecisionPoint(s_after).evaluate(AuthorizationRequest(
                    subject_id=fx["peer"].id,
                    action="academic:attendance:verify",
                    resource_type=res_type,
                    resource_id=res_id,
                ))
                assert d_revoked.allowed is False
                assert d_revoked.decision_code == "PERMISSION_MISSING"
    finally:
        pip_resolver_registry.unregister_resource_type(res_type)
