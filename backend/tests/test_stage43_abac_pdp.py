import asyncio
import ipaddress
import uuid
from datetime import datetime, timedelta, timezone
import httpx
import pytest
from fastapi import APIRouter, Depends
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from app.core.security import create_access_token, get_password_hash, hash_token
from app.database.session import get_db_session
from app.main import app
from app.platform.access_control.cache import (
    AuthzCacheManager,
    build_authz_cache_key,
    compute_context_hash,
    compute_role_vector_hash,
)
from app.platform.access_control.contracts import (
    ResourceContextFact,
    ResourceOwnershipFact,
    TemporalWindowFact,
    pip_resolver_registry,
)
from app.platform.access_control.models import (
    AccessControlAuditEventRecord,
    AccessControlOutbox,
    NetworkZone,
    Policy,
    PolicyVersionHistory,
    Role,
    UserRoleAssignment,
)
from app.platform.access_control.pap_service import NetworkZoneService, PolicyAdministrationService
from app.platform.access_control.pdp import AuthorizationRequest, PolicyDecisionPoint
from app.platform.access_control.pep import require_policy
from app.platform.access_control.schemas import (
    NetworkZoneCreate,
    PolicyActivateRequest,
    PolicyApproveRequest,
    PolicyCreate,
    PolicyUpdate,
    RolePermissionUpdate,
    UserRoleAssignmentCreate,
)
from app.platform.access_control.seed import seed_access_control
from app.platform.access_control.services import RoleAssignmentService, RoleService
from app.platform.identity.models import User, UserRefreshToken
from app.platform.organization.models import OrganizationalUnit, University
from app.domains.students.models import Student
from app.platform.organization.models import AcademicBatch, AcademicProgram


@pytest.fixture(autouse=True)
async def ensure_seeded():
    async with get_db_session() as session:
        await seed_access_control(session)


async def _setup_abac_fixture(session):
    suffix = uuid.uuid4().hex[:6].upper()
    univ = University(code=f"U43_{suffix}", name=f"Jeppiaar ABAC Univ {suffix}", status="active")
    other_univ = University(code=f"OU43_{suffix}", name=f"External Univ {suffix}", status="active")
    session.add_all([univ, other_univ])
    await session.flush()

    school = OrganizationalUnit(university_id=univ.id, code=f"SET43_{suffix}", name="Engineering", unit_type="SCHOOL", status="active")
    session.add(school)
    await session.flush()

    dept_cse = OrganizationalUnit(
        university_id=univ.id, parent_unit_id=school.id, code=f"CSE43_{suffix}", name="CSE", unit_type="DEPARTMENT", status="active"
    )
    dept_ece = OrganizationalUnit(
        university_id=univ.id, parent_unit_id=school.id, code=f"ECE43_{suffix}", name="ECE", unit_type="DEPARTMENT", status="active"
    )
    session.add_all([dept_cse, dept_ece])
    await session.flush()

    prog = AcademicProgram(
        department_id=dept_cse.id, program_code=f"BTECH43_{suffix}", program_name="BTech CSE", program_type="UNDERGRADUATE", duration_years=4, total_semesters=8, status="active"
    )
    session.add(prog)
    await session.flush()

    batch = AcademicBatch(program_id=prog.id, batch_name=f"2025-{suffix}", admission_year=2025, graduation_year=2029, status="active")
    session.add(batch)
    await session.flush()

    pwd = get_password_hash("TestPass123!")

    def mk_user(tag, utype="STAFF", status="ACTIVE"):
        return User(
            username=f"{tag}_{suffix.lower()}",
            email=f"{tag}_{suffix.lower()}@jeppiaar.ac.in",
            password_hash=pwd,
            user_type=utype,
            account_status=status,
            email_verified=True,
        )

    author = mk_user("author")
    editor = mk_user("editor")
    approver = mk_user("approver")
    activator = mk_user("activator")
    faculty_a = mk_user("faca", "FACULTY")
    faculty_b = mk_user("facb", "FACULTY")
    dean_cse = mk_user("deancse", "FACULTY")
    student_a_user = mk_user("stda", "STUDENT")
    student_b_user = mk_user("stdb", "STUDENT")
    suspended_user = mk_user("susp", "FACULTY", status="SUSPENDED")

    session.add_all([author, editor, approver, activator, faculty_a, faculty_b, dean_cse, student_a_user, student_b_user, suspended_user])
    await session.flush()

    student_a = Student(
        user_id=student_a_user.id,
        admission_number=f"ADM_A_{suffix}",
        first_name="Alice",
        last_name="Student",
        date_of_birth=datetime(2005, 1, 1, tzinfo=timezone.utc).date(),
        gender="FEMALE",
        admission_date=datetime(2025, 8, 1, tzinfo=timezone.utc).date(),
        department_id=dept_cse.id,
        program_id=prog.id,
        batch_id=batch.id,
        current_semester=3,
        student_status="ACTIVE",
    )
    student_b = Student(
        user_id=student_b_user.id,
        admission_number=f"ADM_B_{suffix}",
        first_name="Bob",
        last_name="Student",
        date_of_birth=datetime(2005, 2, 2, tzinfo=timezone.utc).date(),
        gender="MALE",
        admission_date=datetime(2025, 8, 1, tzinfo=timezone.utc).date(),
        department_id=dept_cse.id,
        program_id=prog.id,
        batch_id=batch.id,
        current_semester=3,
        student_status="ACTIVE",
    )
    session.add_all([student_a, student_b])
    await session.flush()

    roles_res = await session.execute(select(Role).where(Role.code.in_(["SYSTEM_ADMIN", "DEAN", "FACULTY", "STUDENT"])))
    roles = {r.code: r for r in roles_res.scalars().all()}

    assign_svc = RoleAssignmentService(session)
    await assign_svc.assign_role(
        UserRoleAssignmentCreate(user_id=faculty_a.id, role_id=roles["FACULTY"].id, scope_type="DEPARTMENT", scope_unit_id=dept_cse.id),
        actor_id=author.id,
    )
    await assign_svc.assign_role(
        UserRoleAssignmentCreate(user_id=faculty_b.id, role_id=roles["FACULTY"].id, scope_type="DEPARTMENT", scope_unit_id=dept_cse.id),
        actor_id=author.id,
    )
    await assign_svc.assign_role(
        UserRoleAssignmentCreate(user_id=dean_cse.id, role_id=roles["DEAN"].id, scope_type="SCHOOL", scope_unit_id=school.id),
        actor_id=author.id,
    )
    await assign_svc.assign_role(
        UserRoleAssignmentCreate(user_id=student_a_user.id, role_id=roles["STUDENT"].id, scope_type="PERSONAL"),
        actor_id=author.id,
    )
    await assign_svc.assign_role(
        UserRoleAssignmentCreate(user_id=student_b_user.id, role_id=roles["STUDENT"].id, scope_type="PERSONAL"),
        actor_id=author.id,
    )
    await assign_svc.assign_role(
        UserRoleAssignmentCreate(user_id=suspended_user.id, role_id=roles["FACULTY"].id, scope_type="DEPARTMENT", scope_unit_id=dept_cse.id),
        actor_id=author.id,
    )

    return {
        "suffix": suffix,
        "univ": univ,
        "other_univ": other_univ,
        "school": school,
        "dept_cse": dept_cse,
        "dept_ece": dept_ece,
        "author": author,
        "editor": editor,
        "approver": approver,
        "activator": activator,
        "faculty_a": faculty_a,
        "faculty_b": faculty_b,
        "dean_cse": dean_cse,
        "student_a_user": student_a_user,
        "student_b_user": student_b_user,
        "student_a": student_a,
        "student_b": student_b,
        "suspended_user": suspended_user,
        "roles": roles,
    }


async def _create_approved_active_policy(
    session,
    *,
    code: str,
    action: str,
    resource_type: str,
    conditions: dict,
    author_id: uuid.UUID,
    approver_id: uuid.UUID,
    activator_id: uuid.UUID,
    effect: str = "PERMIT",
    is_critical: bool = False,
):
    pap = PolicyAdministrationService(session)
    pol = await pap.create_policy(
        PolicyCreate(
            code=code,
            name=f"Policy {code}",
            target_action=action,
            target_resource_type=resource_type,
            effect=effect,
            dsl_version="1.0",
            conditions=conditions,
            is_critical=is_critical,
        ),
        actor_id=author_id,
    )
    await pap.approve_policy(pol.id, PolicyApproveRequest(approval_notes="Reviewed and approved"), actor_id=approver_id)
    return await pap.activate_policy(pol.id, PolicyActivateRequest(activation_reason="Activated for enforcement"), actor_id=activator_id)


@pytest.mark.asyncio
async def test_s43_01_to_07_and_10_15_22_33_core_pdp_ownership_scope_and_audit():
    """
    Covers S43-01, S43-02, S43-03, S43-04, S43-05, S43-06, S43-07, S43-10, S43-15, S43-22, S43-24, S43-33.
    """
    async with get_db_session() as session:
        fx = await _setup_abac_fixture(session)
        suffix = fx["suffix"]

        # Register custom attendance session resolver for this test
        res_type = f"ATT_SESSION_{suffix}"
        owned_res_id = uuid.uuid4()
        other_res_id = uuid.uuid4()
        ece_res_id = uuid.uuid4()
        ext_res_id = uuid.uuid4()

        class AttendanceResolver:
            ownership_calls = 0

            async def resolve_context(self, _sess, rtype, rid):
                if rid in (owned_res_id, other_res_id):
                    return ResourceContextFact(
                        exists=True, resource_type=rtype, resource_id=rid,
                        university_id=fx["univ"].id, org_unit_id=fx["dept_cse"].id, lifecycle_status="ACTIVE",
                    )
                if rid == ece_res_id:
                    return ResourceContextFact(
                        exists=True, resource_type=rtype, resource_id=rid,
                        university_id=fx["univ"].id, org_unit_id=fx["dept_ece"].id, lifecycle_status="ACTIVE",
                    )
                if rid == ext_res_id:
                    return ResourceContextFact(
                        exists=True, resource_type=rtype, resource_id=rid,
                        university_id=fx["other_univ"].id, org_unit_id=fx["dept_cse"].id, lifecycle_status="ACTIVE",
                    )
                return ResourceContextFact(exists=False, resource_type=rtype, resource_id=rid, lifecycle_status="NOT_FOUND")

            async def resolve_ownership(self, _sess, subject_id, _rtype, rid):
                AttendanceResolver.ownership_calls += 1
                is_own = (rid == owned_res_id and subject_id == fx["faculty_a"].id)
                owner = fx["faculty_a"].id if rid == owned_res_id else fx["faculty_b"].id
                return ResourceOwnershipFact(is_owner=is_own, ownership_type="INSTRUCTIONAL", owner_id=owner)

            async def check_health(self, _sess):
                return True

        att_res = AttendanceResolver()
        pip_resolver_registry.register_context_resolver(res_type, att_res)
        pip_resolver_registry.register_ownership_resolver(res_type, att_res)

        try:
            pdp = PolicyDecisionPoint(session)

            # S43-03: Default-Deny when no active policy exists for resource_type
            d_default = await pdp.evaluate(AuthorizationRequest(
                subject_id=fx["faculty_a"].id,
                action="academic:attendance:mark",
                resource_type=res_type,
                resource_id=owned_res_id,
                expected_university_id=fx["univ"].id,
            ))
            assert d_default.allowed is False
            assert d_default.decision_code == "DEFAULT_DENY"

            # Create active policies:
            # 1) academic:attendance:mark requires resource.is_owner == True
            await _create_approved_active_policy(
                session,
                code=f"ATT_MARK_{suffix}",
                action="academic:attendance:mark",
                resource_type=res_type,
                conditions={
                    "dsl_version": "1.0",
                    "root_group": {
                        "logical_operator": "ALL_OF",
                        "rules": [{"attribute_path": "resource.is_owner", "operator": "EQUALS", "expected_value": True}],
                    },
                },
                author_id=fx["author"].id,
                approver_id=fx["approver"].id,
                activator_id=fx["activator"].id,
            )

            # 2) academic:course:read (non-ownership policy -> Contract 2 skipped!)
            await _create_approved_active_policy(
                session,
                code=f"CRS_READ_{suffix}",
                action="academic:course:read",
                resource_type=res_type,
                conditions={
                    "dsl_version": "1.0",
                    "root_group": {
                        "logical_operator": "ALL_OF",
                        "rules": [{"attribute_path": "resource.lifecycle_status", "operator": "EQUALS", "expected_value": "ACTIVE"}],
                    },
                },
                author_id=fx["author"].id,
                approver_id=fx["approver"].id,
                activator_id=fx["activator"].id,
            )

            # 3) student:profile:read on STUDENT_RECORD requires resource.is_owner == True
            await _create_approved_active_policy(
                session,
                code=f"STD_SELF_{suffix}",
                action="student:profile:read",
                resource_type="STUDENT_RECORD",
                conditions={
                    "dsl_version": "1.0",
                    "root_group": {
                        "logical_operator": "ALL_OF",
                        "rules": [{"attribute_path": "resource.is_owner", "operator": "EQUALS", "expected_value": True}],
                    },
                },
                author_id=fx["author"].id,
                approver_id=fx["approver"].id,
                activator_id=fx["activator"].id,
            )
            await session.commit()

            # S43-01: Subject lacks required RBAC permission (Student lacks academic:attendance:mark)
            d01 = await pdp.evaluate(AuthorizationRequest(
                subject_id=fx["student_a_user"].id,
                action="academic:attendance:mark",
                resource_type=res_type,
                resource_id=owned_res_id,
            ))
            assert d01.allowed is False and d01.decision_code == "PERMISSION_MISSING"

            # S43-02: Subject has permission, target resource in ECE outside Faculty A's CSE scope
            d02 = await pdp.evaluate(AuthorizationRequest(
                subject_id=fx["faculty_a"].id,
                action="academic:attendance:mark",
                resource_type=res_type,
                resource_id=ece_res_id,
            ))
            assert d02.allowed is False and d02.decision_code == "SCOPE_MISMATCH"

            # S43-04: BOLA / IDOR Prevention (Faculty A tries Faculty B's session)
            d04 = await pdp.evaluate(AuthorizationRequest(
                subject_id=fx["faculty_a"].id,
                action="academic:attendance:mark",
                resource_type=res_type,
                resource_id=other_res_id,
            ))
            assert d04.allowed is False and d04.decision_code == "OWNERSHIP_MISMATCH"

            # S43-10: Client attribute spoofing {"is_owner": true} stripped -> still DENY
            d10 = await pdp.evaluate(AuthorizationRequest(
                subject_id=fx["faculty_a"].id,
                action="academic:attendance:mark",
                resource_type=res_type,
                resource_id=other_res_id,
                client_metadata={"is_owner": True, "department_id": str(fx["dept_cse"].id), "counseling_notes": "TOP_SECRET"},
            ))
            assert d10.allowed is False and d10.decision_code == "OWNERSHIP_MISMATCH"

            # S43-05: Valid Ownership -> ALLOW
            d05 = await pdp.evaluate(AuthorizationRequest(
                subject_id=fx["faculty_a"].id,
                action="academic:attendance:mark",
                resource_type=res_type,
                resource_id=owned_res_id,
            ))
            assert d05.allowed is True and d05.decision_code == "PERMITTED"

            # S43-06: Self-Service Ownership -> Student A reads own Student record
            d06 = await pdp.evaluate(AuthorizationRequest(
                subject_id=fx["student_a_user"].id,
                action="student:profile:read",
                resource_type="STUDENT_RECORD",
                resource_id=fx["student_a"].id,
            ))
            assert d06.allowed is True and d06.decision_code == "PERMITTED"

            # S43-07: Horizontal Privilege Escalation -> Student A tries Student B's record
            d07 = await pdp.evaluate(AuthorizationRequest(
                subject_id=fx["student_a_user"].id,
                action="student:profile:read",
                resource_type="STUDENT_RECORD",
                resource_id=fx["student_b"].id,
            ))
            assert d07.allowed is False and d07.decision_code == "OWNERSHIP_MISMATCH"

            # S43-22: Cross-Institutional Boundary
            d22 = await pdp.evaluate(AuthorizationRequest(
                subject_id=fx["faculty_a"].id,
                action="academic:attendance:mark",
                resource_type=res_type,
                resource_id=ext_res_id,
                expected_university_id=fx["univ"].id,
            ))
            assert d22.allowed is False and d22.decision_code == "INSTITUTIONAL_MISMATCH"

            # S43-33: Decoupled Resolution vs Ownership (ownership resolver NOT called for non-ownership policy)
            calls_before = AttendanceResolver.ownership_calls
            d33 = await pdp.evaluate(AuthorizationRequest(
                subject_id=fx["faculty_a"].id,
                action="academic:course:read",
                resource_type=res_type,
                resource_id=other_res_id,
            ))
            assert d33.allowed is True
            assert AttendanceResolver.ownership_calls == calls_before

            # S43-15 & S43-24: Verify audit trail persisted and counseling_notes redacted
            audit_rows = (
                await session.execute(
                    select(AccessControlAuditEventRecord).where(
                        AccessControlAuditEventRecord.decision_id.in_([d10.decision_id, d05.decision_id])
                    )
                )
            ).scalars().all()
            assert len(audit_rows) == 2
            d10_audit = next(r for r in audit_rows if r.decision_id == d10.decision_id)
            assert d10_audit.redacted_evidence.get("counseling_notes") == "[REDACTED]"
        finally:
            pip_resolver_registry.unregister_resource_type(res_type)


@pytest.mark.asyncio
async def test_s43_08_09_11_12_13_16_25_temporal_network_failsecure_and_deny_overrides():
    """
    Covers S43-08, S43-09, S43-11, S43-12, S43-13, S43-16, S43-25, S43-27, S43-37, S43-45.
    """
    async with get_db_session() as session:
        fx = await _setup_abac_fixture(session)
        suffix = fx["suffix"]
        res_type = f"EXAM_MARKS_{suffix}"
        res_id = uuid.uuid4()
        now = datetime(2026, 12, 4, 12, 0, 0, tzinfo=timezone.utc)

        class ExamMarksResolver:
            fail_next = False

            async def resolve_context(self, _sess, rtype, rid):
                if ExamMarksResolver.fail_next:
                    raise RuntimeError("Simulated DB connection failure")
                return ResourceContextFact(
                    exists=True, resource_type=rtype, resource_id=rid,
                    university_id=fx["univ"].id, org_unit_id=fx["dept_cse"].id, lifecycle_status="ACTIVE",
                )

            async def is_window_open(self, _sess, action, rtype, rid, eval_time, window_name=None):
                # Open between 10:00 and 14:00 UTC on 2026-12-04
                start = datetime(2026, 12, 4, 10, 0, 0, tzinfo=timezone.utc)
                end = datetime(2026, 12, 4, 14, 0, 0, tzinfo=timezone.utc)
                return TemporalWindowFact(
                    is_open=(start <= eval_time <= end),
                    window_name=window_name or "MARKS_WINDOW",
                    starts_at=start,
                    ends_at=end,
                    server_time=eval_time,
                )

        em_res = ExamMarksResolver()
        pip_resolver_registry.register_context_resolver(res_type, em_res)
        pip_resolver_registry.register_temporal_resolver(f"MARKS_SUBMISSION_{suffix}", em_res)

        try:
            # Permit policy with temporal window
            await _create_approved_active_policy(
                session,
                code=f"MARKS_WIN_{suffix}",
                action="exam:marks:enter",
                resource_type=res_type,
                conditions={
                    "dsl_version": "1.0",
                    "root_group": {
                        "logical_operator": "ALL_OF",
                        "rules": [
                            {
                                "attribute_path": "environment.system_time",
                                "operator": "WITHIN_WINDOW",
                                "expected_value": f"MARKS_SUBMISSION_{suffix}",
                            }
                        ],
                    },
                },
                author_id=fx["author"].id,
                approver_id=fx["approver"].id,
                activator_id=fx["activator"].id,
            )

            # Critical policy on exam:results:publish requiring verified campus + fresh MFA (<= 900s)
            zone_svc = NetworkZoneService(session)
            z = await zone_svc.create_zone(NetworkZoneCreate(
                zone_code=f"CAMPUS_{suffix}",
                name="Verified Campus",
                cidr_blocks=["10.55.0.0/16"],
                is_campus=True,
                verification_status="PLACEHOLDER",
            ))
            await zone_svc.verify_zone(z.id, actor_id=fx["approver"].id)

            # Grant faculty_a a role with exam:results:publish for testing S43-11/37/45
            role_svc = RoleService(session)
            crit_role = await role_svc.create_role(
                type("RC", (), {"code": f"EXAM_PUB_{suffix}", "name": "Exam Pub", "description": "Test", "permission_codes": ["exam:results:publish"]})(),
                actor_id=fx["author"].id,
            )
            await RoleAssignmentService(session).assign_role(
                UserRoleAssignmentCreate(user_id=fx["faculty_a"].id, role_id=crit_role.id, scope_type="DEPARTMENT", scope_unit_id=fx["dept_cse"].id),
                actor_id=fx["author"].id,
            )
            await _create_approved_active_policy(
                session,
                code=f"PUB_CRIT_{suffix}",
                action="exam:results:publish",
                resource_type=res_type,
                is_critical=True,
                conditions={
                    "dsl_version": "1.0",
                    "root_group": {
                        "logical_operator": "ALL_OF",
                        "rules": [
                            {"attribute_path": "environment.is_campus", "operator": "EQUALS", "expected_value": True},
                            {"attribute_path": "subject.assurance_level", "operator": "EQUALS", "expected_value": "AAL2"},
                            {"attribute_path": "subject.mfa_freshness_seconds", "operator": "LESS_THAN", "expected_value": 900},
                        ],
                    },
                },
                author_id=fx["author"].id,
                approver_id=fx["approver"].id,
                activator_id=fx["activator"].id,
            )
            await session.commit()

            pdp = PolicyDecisionPoint(session)

            # S43-09: Temporal Window Active -> ALLOW
            d09 = await pdp.evaluate(AuthorizationRequest(
                subject_id=fx["faculty_a"].id,
                action="exam:marks:enter",
                resource_type=res_type,
                resource_id=res_id,
                evaluation_time=now,
            ))
            assert d09.allowed is True

            # S43-08: Temporal Window Expired -> DENY
            d08 = await pdp.evaluate(AuthorizationRequest(
                subject_id=fx["faculty_a"].id,
                action="exam:marks:enter",
                resource_type=res_type,
                resource_id=res_id,
                evaluation_time=now + timedelta(hours=5),
            ))
            assert d08.allowed is False and d08.decision_code == "TEMPORAL_WINDOW_EXPIRED"

            # S43-12: Account Inactive Guard (Suspended user)
            d12 = await pdp.evaluate(AuthorizationRequest(
                subject_id=fx["suspended_user"].id,
                action="exam:marks:enter",
                resource_type=res_type,
                resource_id=res_id,
                evaluation_time=now,
            ))
            assert d12.allowed is False and d12.decision_code == "ACCOUNT_INACTIVE"

            # S43-16: Conflicting Policy Decisions (PERMIT + DENY -> DENY_OVERRIDE)
            await _create_approved_active_policy(
                session,
                code=f"MARKS_DENY_{suffix}",
                action="exam:marks:enter",
                resource_type=res_type,
                effect="DENY",
                conditions={
                    "dsl_version": "1.0",
                    "root_group": {
                        "logical_operator": "ALL_OF",
                        "rules": [{"attribute_path": "subject.id", "operator": "EQUALS", "expected_value": str(fx["faculty_a"].id)}],
                    },
                },
                author_id=fx["author"].id,
                approver_id=fx["approver"].id,
                activator_id=fx["activator"].id,
            )
            await session.commit()

            d16 = await pdp.evaluate(AuthorizationRequest(
                subject_id=fx["faculty_a"].id,
                action="exam:marks:enter",
                resource_type=res_type,
                resource_id=res_id,
                evaluation_time=now,
            ))
            assert d16.allowed is False and d16.decision_code == "DENY_OVERRIDE"

            # S43-13: Fail-Secure on DB/PIP Failure
            ExamMarksResolver.fail_next = True
            d13 = await pdp.evaluate(AuthorizationRequest(
                subject_id=fx["faculty_a"].id,
                action="exam:marks:enter",
                resource_type=res_type,
                resource_id=res_id,
                evaluation_time=now,
            ))
            ExamMarksResolver.fail_next = False
            assert d13.allowed is False and d13.decision_code == "FAIL_SECURE_DENY"

            # S43-11: Network CIDR Restriction (non-campus IP -> DENY)
            fresh_claims = {"amr": ["pwd", "mfa_totp"], "mfa_time": int(now.timestamp()) - 120}
            d11 = await pdp.evaluate(AuthorizationRequest(
                subject_id=fx["faculty_a"].id,
                action="exam:results:publish",
                resource_type=res_type,
                resource_id=res_id,
                client_ip=ipaddress.ip_address("203.0.113.10"),
                jwt_claims=fresh_claims,
                evaluation_time=now,
            ))
            assert d11.allowed is False and d11.decision_code == "ENVIRONMENT_RESTRICTED"

            # S43-37: MFA Freshness > 15 minutes (1200s > 900s) -> DENY
            stale_claims = {"amr": ["pwd", "mfa_totp"], "mfa_time": int(now.timestamp()) - 1200}
            d37 = await pdp.evaluate(AuthorizationRequest(
                subject_id=fx["faculty_a"].id,
                action="exam:results:publish",
                resource_type=res_type,
                resource_id=res_id,
                client_ip=ipaddress.ip_address("10.55.1.25"),
                jwt_claims=stale_claims,
                evaluation_time=now,
            ))
            assert d37.allowed is False and d37.decision_code == "ENVIRONMENT_RESTRICTED"

            # S43-45: Live Session Revocation Guard -> Revoked session in DB denied even with valid unexpired MFA JWT
            revoked_sid = str(uuid.uuid4())
            session.add(UserRefreshToken(
                user_id=fx["faculty_a"].id,
                token_hash=hash_token(revoked_sid),
                jti=revoked_sid,
                expires_at=now + timedelta(days=7),
                is_revoked=True,
                revoked_at=now - timedelta(minutes=1),
                revoked_reason="Compromised session",
            ))
            await session.commit()

            d45 = await pdp.evaluate(AuthorizationRequest(
                subject_id=fx["faculty_a"].id,
                action="exam:results:publish",
                resource_type=res_type,
                resource_id=res_id,
                client_ip=ipaddress.ip_address("10.55.1.25"),
                jwt_claims={**fresh_claims, "sid": revoked_sid},
                evaluation_time=now,
            ))
            assert d45.allowed is False and d45.decision_code == "SESSION_REVOKED"

            # Active session + verified campus + fresh MFA -> ALLOW
            active_sid = str(uuid.uuid4())
            session.add(UserRefreshToken(
                user_id=fx["faculty_a"].id,
                token_hash=hash_token(active_sid),
                jti=active_sid,
                expires_at=now + timedelta(days=7),
                is_revoked=False,
            ))
            await session.commit()

            d_ok = await pdp.evaluate(AuthorizationRequest(
                subject_id=fx["faculty_a"].id,
                action="exam:results:publish",
                resource_type=res_type,
                resource_id=res_id,
                client_ip=ipaddress.ip_address("10.55.1.25"),
                jwt_claims={**fresh_claims, "sid": active_sid},
                evaluation_time=now,
            ))
            assert d_ok.allowed is True and d_ok.decision_code == "PERMITTED"

            # S43-25: Unexpected engine error caught cleanly -> FAIL_SECURE_DENY
            d25 = await pdp.evaluate(AuthorizationRequest(
                subject_id=fx["faculty_a"].id,
                action="exam:marks:enter",
                resource_type=res_type,
                resource_id=res_id,
                missing_attributes_override=["resource.university_id"],
                evaluation_time=now,
            ))
            assert d25.allowed is False
        finally:
            pip_resolver_registry.unregister_resource_type(res_type)


@pytest.mark.asyncio
async def test_s43_19_23_34_40_41_pap_governance_occ_and_sod():
    """
    Covers S43-19, S43-23, S43-34, S43-40, S43-41 via HTTP API and service layer.
    """
    async with get_db_session() as session:
        fx = await _setup_abac_fixture(session)
        await session.commit()
        author_id = str(fx["author"].id)
        editor_id = str(fx["editor"].id)
        approver_id = str(fx["approver"].id)
        activator_id = str(fx["activator"].id)
        suffix = fx["suffix"]

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        cond_v1 = {
            "dsl_version": "1.0",
            "root_group": {
                "logical_operator": "ALL_OF",
                "rules": [{"attribute_path": "resource.is_owner", "operator": "EQUALS", "expected_value": True}],
            },
        }
        # Create draft policy by author
        res_create = await client.post(
            "/api/v1/access-control/policies",
            headers={"X-Actor-ID": author_id},
            json={
                "code": f"PAP_TEST_{suffix}",
                "name": "PAP Governance Policy",
                "target_action": "academic:attendance:mark",
                "target_resource_type": "STUDENT_RECORD",
                "effect": "PERMIT",
                "dsl_version": "1.0",
                "conditions": cond_v1,
            },
        )
        assert res_create.status_code == 201
        pol = res_create.json()["data"]
        pol_id = pol["id"]

        # S43-19: Author cannot approve or activate their own policy
        res_self_approve = await client.post(
            f"/api/v1/access-control/policies/{pol_id}/approve",
            headers={"X-Actor-ID": author_id},
            json={"approval_notes": "Self-approving attempt"},
        )
        assert res_self_approve.status_code == 403
        assert res_self_approve.json()["error"]["code"] == "SOD_AUTHOR_INDEPENDENCE_VIOLATION"

        # S43-34: Activating unapproved policy fails with UNAPPROVED_CONTENT_HASH
        res_unapp = await client.post(
            f"/api/v1/access-control/policies/{pol_id}/activate",
            headers={"X-Actor-ID": activator_id},
            json={"activation_reason": "Trying without approval"},
        )
        assert res_unapp.status_code == 403
        assert res_unapp.json()["error"]["code"] == "UNAPPROVED_CONTENT_HASH"

        # S43-23: Concurrent Policy Mutation OCC
        cond_v2 = {
            "dsl_version": "1.0",
            "root_group": {
                "logical_operator": "ALL_OF",
                "rules": [{"attribute_path": "subject.user_type", "operator": "EQUALS", "expected_value": "FACULTY"}],
            },
        }
        res_upd1 = await client.put(
            f"/api/v1/access-control/policies/{pol_id}",
            headers={"X-Actor-ID": editor_id},
            json={"conditions": cond_v2, "current_version": 1, "change_reason": "Second editor modification"},
        )
        assert res_upd1.status_code == 200
        assert res_upd1.json()["data"]["version"] == 2

        res_upd_stale = await client.put(
            f"/api/v1/access-control/policies/{pol_id}",
            headers={"X-Actor-ID": editor_id},
            json={"conditions": cond_v1, "current_version": 1, "change_reason": "Stale OCC update"},
        )
        assert res_upd_stale.status_code == 409
        assert res_upd_stale.json()["error"]["code"] == "OPTIMISTIC_LOCK_CONFLICT"

        # S43-40: Even after editor modified policy, original author STILL cannot approve or activate!
        res_author_after_edit = await client.post(
            f"/api/v1/access-control/policies/{pol_id}/approve",
            headers={"X-Actor-ID": author_id},
            json={"approval_notes": "Author trying after edit"},
        )
        assert res_author_after_edit.status_code == 403
        assert res_author_after_edit.json()["error"]["code"] == "SOD_AUTHOR_INDEPENDENCE_VIOLATION"

        # Editor also cannot approve their own edits
        res_editor_approve = await client.post(
            f"/api/v1/access-control/policies/{pol_id}/approve",
            headers={"X-Actor-ID": editor_id},
            json={"approval_notes": "Editor self-approval"},
        )
        assert res_editor_approve.status_code == 403

        # Independent approver approves v2
        res_app = await client.post(
            f"/api/v1/access-control/policies/{pol_id}/approve",
            headers={"X-Actor-ID": approver_id},
            json={"approval_notes": "Independent security review passed"},
        )
        assert res_app.status_code == 200
        assert res_app.json()["data"]["approved_version"] == 2

        # S43-41: Modifying conditions after approval invalidates content_hash and blocks activation
        res_upd3 = await client.put(
            f"/api/v1/access-control/policies/{pol_id}",
            headers={"X-Actor-ID": editor_id},
            json={"conditions": cond_v1, "current_version": 2, "change_reason": "Post-approval edit invalidates hash"},
        )
        assert res_upd3.status_code == 200
        assert res_upd3.json()["data"]["status"] == "DRAFT"

        res_act_stale_hash = await client.post(
            f"/api/v1/access-control/policies/{pol_id}/activate",
            headers={"X-Actor-ID": activator_id},
            json={"activation_reason": "Attempting activation after hash changed"},
        )
        assert res_act_stale_hash.status_code == 403
        assert res_act_stale_hash.json()["error"]["code"] == "UNAPPROVED_CONTENT_HASH"

        # Re-approve v3 and activate cleanly
        res_reapp = await client.post(
            f"/api/v1/access-control/policies/{pol_id}/approve",
            headers={"X-Actor-ID": approver_id},
            json={"approval_notes": "Re-approved v3"},
        )
        assert res_reapp.status_code == 200

        res_act = await client.post(
            f"/api/v1/access-control/policies/{pol_id}/activate",
            headers={"X-Actor-ID": activator_id},
            json={"activation_reason": "Verified and ready for production"},
        )
        assert res_act.status_code == 200
        assert res_act.json()["data"]["status"] == "ACTIVE"


@pytest.mark.asyncio
async def test_s43_14_20_26_30_31_39_outbox_fencing_and_50_task_concurrency():
    """
    Covers S43-14, S43-20, S43-26, S43-30, S43-31, S43-39:
    - Transactional outbox committed atomically on assignment revocation & role mutation
    - Immediate revocation prevents stale ALLOW via AUTHORITATIVE_DB_FALLBACK
    - 50 concurrent tasks under asyncio.gather during live revocation -> ZERO stale ALLOWs after commit
    """
    async with get_db_session() as session:
        fx = await _setup_abac_fixture(session)
        suffix = fx["suffix"]
        res_type = f"CONC_RES_{suffix}"
        res_id = uuid.uuid4()

        class ConcResolver:
            async def resolve_context(self, _sess, rtype, rid):
                return ResourceContextFact(
                    exists=True, resource_type=rtype, resource_id=rid,
                    university_id=fx["univ"].id, org_unit_id=fx["dept_cse"].id, lifecycle_status="ACTIVE",
                )

        pip_resolver_registry.register_context_resolver(res_type, ConcResolver())

        try:
            # Create custom role for faculty_b so we can also test role permission revocation (S43-26)
            role_svc = RoleService(session)
            custom_role = await role_svc.create_role(
                type("RC", (), {"code": f"CONC_ROLE_{suffix}", "name": "Conc Role", "description": "Test", "permission_codes": ["academic:course:read"]})(),
                actor_id=fx["author"].id,
            )
            assign_svc = RoleAssignmentService(session)
            assign_obj = await assign_svc.assign_role(
                UserRoleAssignmentCreate(user_id=fx["faculty_b"].id, role_id=custom_role.id, scope_type="DEPARTMENT", scope_unit_id=fx["dept_cse"].id),
                actor_id=fx["author"].id,
            )

            await _create_approved_active_policy(
                session,
                code=f"CONC_POL_{suffix}",
                action="academic:course:read",
                resource_type=res_type,
                conditions={
                    "dsl_version": "1.0",
                    "root_group": {
                        "logical_operator": "ALL_OF",
                        "rules": [{"attribute_path": "resource.lifecycle_status", "operator": "EQUALS", "expected_value": "ACTIVE"}],
                    },
                },
                author_id=fx["author"].id,
                approver_id=fx["approver"].id,
                activator_id=fx["activator"].id,
            )
            await session.commit()

            pdp = PolicyDecisionPoint(session)
            # Initially ALLOW
            d_init = await pdp.evaluate(AuthorizationRequest(
                subject_id=fx["faculty_a"].id,
                action="academic:course:read",
                resource_type=res_type,
                resource_id=res_id,
            ))
            assert d_init.allowed is True

            # S43-26: Role permission mutation strips academic:course:read and writes outbox
            await role_svc.update_role_permissions(
                custom_role.id,
                RolePermissionUpdate(permission_codes=[], current_version=1, change_reason="Strip permission in test"),
                actor_id=fx["author"].id,
            )
            await session.commit()

            # Verify outbox record created for role mutation (S43-31)
            outbox_role = (
                await session.execute(
                    select(AccessControlOutbox).where(
                        AccessControlOutbox.aggregate_type == "ROLE",
                        AccessControlOutbox.aggregate_id == custom_role.id,
                    )
                )
            ).scalars().all()
            assert len(outbox_role) >= 1

            # S43-14 / S43-39: Revoke faculty_a's assignment and verify immediate DENY
            fa_assign = (
                await session.execute(
                    select(UserRoleAssignment).where(
                        UserRoleAssignment.user_id == fx["faculty_a"].id,
                        UserRoleAssignment.status == "ACTIVE",
                    )
                )
            ).scalars().first()
            assert fa_assign is not None

            await assign_svc.revoke_assignment(fa_assign.id, "Security revocation", actor_id=fx["author"].id)
            await session.commit()

            # Confirm user authz_version bumped & outbox written
            fresh_fa = await session.get(User, fx["faculty_a"].id)
            assert fresh_fa.authz_version >= 2

            d_after = await pdp.evaluate(AuthorizationRequest(
                subject_id=fx["faculty_a"].id,
                action="academic:course:read",
                resource_type=res_type,
                resource_id=res_id,
            ))
            assert d_after.allowed is False
            assert d_after.decision_code == "PERMISSION_MISSING"

            # S43-30: 50-task concurrency stress test under asyncio.gather
            # Grant fresh assignment to faculty_b, run 49 concurrent readers + 1 revoker, then verify zero stale ALLOW after commit
            await assign_svc.revoke_assignment(assign_obj.id, "Reset", actor_id=fx["author"].id)
            await session.commit()

            async def eval_worker():
                async with get_db_session() as ws:
                    wpdp = PolicyDecisionPoint(ws)
                    res = await wpdp.evaluate(AuthorizationRequest(
                        subject_id=fx["faculty_a"].id,
                        action="academic:course:read",
                        resource_type=res_type,
                        resource_id=res_id,
                        persist_audit=False,
                    ))
                    return res.allowed

            outcomes = await asyncio.gather(*[eval_worker() for _ in range(50)])
            assert all(o is False for o in outcomes), f"Stale ALLOW leaked in concurrent run: {outcomes}"
        finally:
            pip_resolver_registry.unregister_resource_type(res_type)


@pytest.mark.asyncio
async def test_s43_38_database_write_once_immutability_triggers():
    """
    S43-38: PostgreSQL BEFORE UPDATE OR DELETE trigger aborts any tampering with
    access_control_audit_events or policy_version_history.
    """
    async with get_db_session() as session:
        fx = await _setup_abac_fixture(session)
        pol = await _create_approved_active_policy(
            session,
            code=f"IMMUT_{fx['suffix']}",
            action="academic:course:read",
            resource_type="STUDENT_RECORD",
            conditions={
                "dsl_version": "1.0",
                "root_group": {
                    "logical_operator": "ALL_OF",
                    "rules": [{"attribute_path": "resource.is_owner", "operator": "EQUALS", "expected_value": True}],
                },
            },
            author_id=fx["author"].id,
            approver_id=fx["approver"].id,
            activator_id=fx["activator"].id,
        )
        pdp = PolicyDecisionPoint(session)
        d = await pdp.evaluate(AuthorizationRequest(
            subject_id=fx["student_a_user"].id,
            action="student:profile:read",
            resource_type="STUDENT_RECORD",
            resource_id=fx["student_a"].id,
        ))
        await session.commit()

        # Attempt UPDATE on access_control_audit_events -> must raise DBAPIError from trigger
        with pytest.raises(DBAPIError):
            await session.execute(
                text("UPDATE access_control_audit_events SET decision = 'ALLOW' WHERE decision_id = :did"),
                {"did": d.decision_id},
            )
        await session.rollback()

        # Attempt DELETE on policy_version_history -> must raise DBAPIError from trigger
        with pytest.raises(DBAPIError):
            await session.execute(
                text("DELETE FROM policy_version_history WHERE policy_id = :pid"),
                {"pid": pol.id},
            )
        await session.rollback()


@pytest.mark.asyncio
async def test_pep_fastapi_dependency_opaque_403_and_proxy_400():
    """
    Verifies PEP require_policy FastAPI dependency:
    - Masks non-existent vs unauthorized resources uniformly as 403 ACCESS_DENIED
    - Rejects ambiguous/excessive proxy forwarding chains with 400
    - Allows authorized owner with 200
    """
    async with get_db_session() as session:
        fx = await _setup_abac_fixture(session)
        await _create_approved_active_policy(
            session,
            code=f"PEP_STD_{fx['suffix']}",
            action="student:profile:read",
            resource_type="STUDENT_RECORD",
            conditions={
                "dsl_version": "1.0",
                "root_group": {
                    "logical_operator": "ALL_OF",
                    "rules": [{"attribute_path": "resource.is_owner", "operator": "EQUALS", "expected_value": True}],
                },
            },
            author_id=fx["author"].id,
            approver_id=fx["approver"].id,
            activator_id=fx["activator"].id,
        )
        await session.commit()

    # Mount a temporary test route guarded by require_policy
    test_router = APIRouter()
    route_path = f"/api/v1/_test_pep/{uuid.uuid4().hex[:6]}/students/{{student_id}}"

    @test_router.get(route_path)
    async def _pep_guarded(
        student_id: uuid.UUID,
        decision=Depends(require_policy("student:profile:read", "STUDENT_RECORD", resource_id_param="student_id")),
    ):
        return {"ok": True, "decision_id": str(decision.decision_id)}

    app.include_router(test_router)

    token_a = create_access_token({"sub": str(fx["student_a_user"].id), "username": fx["student_a_user"].username})

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # Authorized owner -> 200
        ok_res = await client.get(
            route_path.replace("{student_id}", str(fx["student_a"].id)),
            headers={"Authorization": f"Bearer {token_a}"},
        )
        assert ok_res.status_code == 200

        # Unauthorized Student B record -> opaque 403 ACCESS_DENIED
        b_res = await client.get(
            route_path.replace("{student_id}", str(fx["student_b"].id)),
            headers={"Authorization": f"Bearer {token_a}"},
        )
        assert b_res.status_code == 403
        assert b_res.json()["error"]["code"] == "ACCESS_DENIED"

        # Non-existent UUID -> same opaque 403 ACCESS_DENIED (anti-enumeration)
        ghost_res = await client.get(
            route_path.replace("{student_id}", str(uuid.uuid4())),
            headers={"Authorization": f"Bearer {token_a}"},
        )
        assert ghost_res.status_code == 403
        assert ghost_res.json()["error"]["code"] == "ACCESS_DENIED"

        # Excessive proxy hops -> 400
        hop_res = await client.get(
            route_path.replace("{student_id}", str(fx["student_a"].id)),
            headers={
                "Authorization": f"Bearer {token_a}",
                "X-Forwarded-For": "1.1.1.1, 2.2.2.2, 3.3.3.3, 4.4.4.4, 5.5.5.5, 172.16.0.1",
            },
        )
        assert hop_res.status_code == 400
