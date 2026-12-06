import uuid
from datetime import datetime, timedelta, timezone
import httpx
import pytest
from sqlalchemy import text

from app.core.security import create_access_token, get_password_hash
from app.database.session import get_db_session
from app.main import app
from app.platform.access_control.models import Delegation, Role, UserRoleAssignment
from app.platform.access_control.seed import seed_access_control
from app.platform.audit.schemas import AuditLogCreate
from app.platform.audit.services import AuditService
from app.platform.identity.models import User
from app.platform.notifications.schemas import NotificationDispatchRequest
from app.platform.notifications.services import NotificationService
from app.platform.organization.models import OrganizationalUnit, University
from app.platform.workflows.models import WorkflowTask


@pytest.fixture(autouse=True)
async def ensure_seeded():
    async with get_db_session() as session:
        await seed_access_control(session)


async def _provision_test_actors():
    """
    Creates an isolated University -> School -> Dept CSE + Dept MECH hierarchy
    plus scoped institutional actors for Phase 5 tests.
    """
    suffix = uuid.uuid4().hex[:6].upper()
    async with get_db_session() as session:
        univ = University(code=f"JU5_{suffix}", name=f"Jeppiaar Univ P5 {suffix}", status="active")
        session.add(univ)
        await session.flush()

        school = OrganizationalUnit(
            university_id=univ.id, code=f"SCH5_{suffix}", name="School of Computing", unit_type="SCHOOL", status="active"
        )
        session.add(school)
        await session.flush()

        dept_cse = OrganizationalUnit(
            university_id=univ.id, parent_unit_id=school.id, code=f"CSE5_{suffix}", name="CSE", unit_type="DEPARTMENT", status="active"
        )
        dept_mech = OrganizationalUnit(
            university_id=univ.id, parent_unit_id=school.id, code=f"MECH5_{suffix}", name="MECH", unit_type="DEPARTMENT", status="active"
        )
        session.add_all([dept_cse, dept_mech])
        await session.flush()

        pwd = get_password_hash("Phase5Secure!")

        def mk_user(tag: str, utype: str = "STAFF") -> User:
            return User(
                username=f"{tag}_{suffix.lower()}",
                email=f"{tag}_{suffix.lower()}@jeppiaar.ac.in",
                password_hash=pwd,
                user_type=utype,
                account_status="ACTIVE",
                email_verified=True,
            )

        sys_admin = mk_user("sysadm5")
        dean = mk_user("dean5", "FACULTY")
        hod_cse = mk_user("hodcse5", "FACULTY")
        hod_mech = mk_user("hodmech5", "FACULTY")
        delegate_fac = mk_user("del5", "FACULTY")
        finance_officer = mk_user("fin5")
        hr_officer = mk_user("hr5")
        faculty_req = mk_user("req5", "FACULTY")
        session.add_all([sys_admin, dean, hod_cse, hod_mech, delegate_fac, finance_officer, hr_officer, faculty_req])
        await session.flush()

        # Fetch seeded roles
        from sqlalchemy import select
        roles_q = await session.execute(select(Role))
        role_map = {r.code: r for r in roles_q.scalars().all()}

        # Provision two test-isolated committee roles for Parallel Gateway tests
        fin_role = Role(
            code=f"FIN_OFFICER_{suffix}",
            name=f"Finance Officer {suffix}",
            description="Test committee finance reviewer",
            status="ACTIVE",
            is_system=False,
        )
        hr_role = Role(
            code=f"HR_MANAGER_{suffix}",
            name=f"HR Manager {suffix}",
            description="Test committee HR reviewer",
            status="ACTIVE",
            is_system=False,
        )
        session.add_all([fin_role, hr_role])
        await session.flush()

        now = datetime.now(timezone.utc)
        assignments = [
            UserRoleAssignment(
                user_id=sys_admin.id, role_id=role_map["SYSTEM_ADMIN"].id,
                scope_type="UNIVERSITY", scope_unit_id=None, status="ACTIVE",
                valid_from=now - timedelta(days=1), assigned_by_id=sys_admin.id,
            ),
            UserRoleAssignment(
                user_id=dean.id, role_id=role_map["DEAN"].id,
                scope_type="SCHOOL", scope_unit_id=school.id, status="ACTIVE",
                valid_from=now - timedelta(days=1), assigned_by_id=sys_admin.id,
            ),
            UserRoleAssignment(
                user_id=hod_cse.id, role_id=role_map["HOD"].id,
                scope_type="DEPARTMENT", scope_unit_id=dept_cse.id, status="ACTIVE",
                valid_from=now - timedelta(days=1), assigned_by_id=sys_admin.id,
            ),
            UserRoleAssignment(
                user_id=hod_mech.id, role_id=role_map["HOD"].id,
                scope_type="DEPARTMENT", scope_unit_id=dept_mech.id, status="ACTIVE",
                valid_from=now - timedelta(days=1), assigned_by_id=sys_admin.id,
            ),
            UserRoleAssignment(
                user_id=finance_officer.id, role_id=fin_role.id,
                scope_type="UNIVERSITY", scope_unit_id=None, status="ACTIVE",
                valid_from=now - timedelta(days=1), assigned_by_id=sys_admin.id,
            ),
            UserRoleAssignment(
                user_id=hr_officer.id, role_id=hr_role.id,
                scope_type="UNIVERSITY", scope_unit_id=None, status="ACTIVE",
                valid_from=now - timedelta(days=1), assigned_by_id=sys_admin.id,
            ),
            UserRoleAssignment(
                user_id=faculty_req.id, role_id=role_map["FACULTY"].id,
                scope_type="DEPARTMENT", scope_unit_id=dept_cse.id, status="ACTIVE",
                valid_from=now - timedelta(days=1), assigned_by_id=sys_admin.id,
            ),
        ]
        session.add_all(assignments)
        await session.flush()

        # Retrieve HOD CSE assignment ID for Delegation tests
        hod_cse_assign = assignments[2]
        await session.commit()

        return {
            "suffix": suffix,
            "univ_id": univ.id,
            "school_id": school.id,
            "dept_cse_id": dept_cse.id,
            "dept_mech_id": dept_mech.id,
            "sys_admin": sys_admin,
            "dean": dean,
            "hod_cse": hod_cse,
            "hod_mech": hod_mech,
            "delegate_fac": delegate_fac,
            "finance_officer": finance_officer,
            "hr_officer": hr_officer,
            "faculty_req": faculty_req,
            "dept_head_role_id": role_map["HOD"].id,
            "fin_role_code": fin_role.code,
            "hr_role_code": hr_role.code,
            "hod_cse_assignment_id": hod_cse_assign.id,
        }


def _auth_header(user: User) -> dict:
    token = create_access_token({"sub": str(user.id), "username": user.username})
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
async def test_phase5_institutional_audit_immutability_redaction_and_chain():
    """
    Tests:
      1. InstitutionalAuditLog recording + PII/secret metadata redaction.
      2. PostgreSQL BEFORE UPDATE OR DELETE trigger blocks tampering on institutional_audit_logs.
      3. Scoped GET /api/v1/audit/logs + GET /api/v1/audit/verify-chain.
    """
    actors = await _provision_test_actors()
    cse_id = actors["dept_cse_id"]
    mech_id = actors["dept_mech_id"]

    async with get_db_session() as session:
        audit_svc = AuditService(session)
        cse_log = await audit_svc.record(
            AuditLogCreate(
                module="HR",
                action="LEAVE_APPROVED",
                entity_type="LeaveRequest",
                entity_id=uuid.uuid4(),
                actor_id=actors["hod_cse"].id,
                org_unit_id=cse_id,
                severity="INFO",
                summary=f"Approved CSE leave {actors['suffix']}",
                metadata_json={
                    "reason": "Medical checkup",
                    "password": "SuperSecretPassword123",
                    "token": "eyJhbGciOi...",
                },
            )
        )
        mech_log = await audit_svc.record(
            AuditLogCreate(
                module="FINANCE",
                action="BUDGET_APPROVED",
                entity_type="BudgetRequest",
                entity_id=uuid.uuid4(),
                actor_id=actors["hod_mech"].id,
                org_unit_id=mech_id,
                severity="WARNING",
                summary=f"Approved MECH budget {actors['suffix']}",
                metadata_json={"amount": 50000},
            )
        )
        await session.commit()

        assert cse_log.metadata_json["reason"] == "Medical checkup"
        assert cse_log.metadata_json["password"] == "[REDACTED]"
        assert cse_log.metadata_json["token"] == "[REDACTED]"
        assert cse_log.event_hash and len(cse_log.event_hash) == 64

    # Verify PostgreSQL write-once trigger rejects UPDATE & DELETE
    async with get_db_session() as session:
        with pytest.raises(Exception) as exc_update:
            await session.execute(
                text("UPDATE institutional_audit_logs SET summary = 'TAMPERED' WHERE id = :id"),
                {"id": cse_log.id},
            )
        assert "tampering" in str(exc_update.value).lower() or "immutable" in str(exc_update.value).lower()
        await session.rollback()

        with pytest.raises(Exception) as exc_delete:
            await session.execute(
                text("DELETE FROM institutional_audit_logs WHERE id = :id"),
                {"id": mech_log.id},
            )
        assert "tampering" in str(exc_delete.value).lower() or "immutable" in str(exc_delete.value).lower()
        await session.rollback()

    # Verify HTTP endpoints: SYSTEM_ADMIN verifies entire hash chain & queries logs
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        res_verify = await client.get("/api/v1/audit/verify-chain", headers=_auth_header(actors["sys_admin"]))
        assert res_verify.status_code == 200
        vdata = res_verify.json()["data"]
        assert vdata["chain_intact"] is True
        assert vdata["verified_count"] >= 2

        res_logs = await client.get("/api/v1/audit/logs?module=HR", headers=_auth_header(actors["sys_admin"]))
        assert res_logs.status_code == 200
        returned_ids = {item["id"] for item in res_logs.json()["data"]}
        assert str(cse_log.id) in returned_ids

        # Scoped HOD CSE has DEPARTMENT scope -> cannot read logs unless granted audit:log:read;
        # verify unauthorized actor without audit:log:read gets 403
        res_denied = await client.get("/api/v1/audit/logs", headers=_auth_header(actors["faculty_req"]))
        assert res_denied.status_code == 403


@pytest.mark.asyncio
async def test_phase5_notifications_idempotency_redaction_and_retry():
    """
    Tests:
      1. Template creation + multi-channel notification dispatch via HTTP.
      2. Idempotency key prevents duplicate notifications.
      3. Sensitive content masked on EMAIL/PUSH/SMS channels, preserved IN_APP.
      4. Resilient failure capture (FAILED + retry_count) + automated retry recovery.
      5. Inbox read-all & single read endpoints.
    """
    actors = await _provision_test_actors()
    suffix = actors["suffix"]
    recipient = actors["faculty_req"]

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        # 1. Create template
        tpl_res = await client.post(
            "/api/v1/notifications/templates",
            headers=_auth_header(actors["sys_admin"]),
            json={
                "code": f"LEAVE_NOTIF_{suffix}",
                "name": "Leave Decision Notification",
                "channel": "IN_APP",
                "subject_template": "Leave Status Update",
                "body_template": "Your leave request status changed.",
                "is_sensitive": False,
            },
        )
        assert tpl_res.status_code == 201

        # 2. Idempotent dispatch
        idem_key = f"idem-notif-{suffix}"
        d1 = await client.post(
            "/api/v1/notifications/dispatch",
            headers=_auth_header(actors["sys_admin"]),
            json={
                "recipient_id": str(recipient.id),
                "channel": "IN_APP",
                "category": "WORKFLOW",
                "title": "Leave Approved",
                "message": "Your medical leave was approved.",
                "idempotency_key": idem_key,
                "is_sensitive": False,
            },
        )
        d2 = await client.post(
            "/api/v1/notifications/dispatch",
            headers=_auth_header(actors["sys_admin"]),
            json={
                "recipient_id": str(recipient.id),
                "channel": "IN_APP",
                "category": "WORKFLOW",
                "title": "Leave Approved",
                "message": "Your medical leave was approved.",
                "idempotency_key": idem_key,
                "is_sensitive": False,
            },
        )
        assert d1.status_code == 201 and d2.status_code == 201
        assert d1.json()["data"]["id"] == d2.json()["data"]["id"]
        inapp_id = d1.json()["data"]["id"]

        # 3. Sensitive masking on external channel (EMAIL) vs IN_APP
        email_sens = await client.post(
            "/api/v1/notifications/dispatch",
            headers=_auth_header(actors["sys_admin"]),
            json={
                "recipient_id": str(recipient.id),
                "channel": "EMAIL",
                "category": "DISCIPLINARY",
                "title": "Salary Garnishment Notice 998877",
                "message": "Confidential bank account details inside.",
                "is_sensitive": True,
            },
        )
        assert email_sens.status_code == 201
        email_data = email_sens.json()["data"]
        assert email_data["title"] == "Confidential University ERP Notification"
        assert "bank account" not in email_data["message"]

        # 4. Read inbox + mark single read + mark all read
        inbox = await client.get("/api/v1/notifications/me?unread_only=true", headers=_auth_header(recipient))
        assert inbox.status_code == 200
        assert len(inbox.json()["data"]) >= 2

        mark_one = await client.post(f"/api/v1/notifications/me/{inapp_id}/read", headers=_auth_header(recipient))
        assert mark_one.status_code == 200
        assert mark_one.json()["data"]["is_read"] is True

        mark_all = await client.post("/api/v1/notifications/me/read-all", headers=_auth_header(recipient))
        assert mark_all.status_code == 200
        assert mark_all.json()["data"]["marked_read"] >= 1

    # 5. Resilient failure logging + retry recovery via NotificationService
    async with get_db_session() as session:
        def failing_sender(_ch, _n):
            raise RuntimeError("SMTP gateway timeout")

        failing_svc = NotificationService(session, external_sender=failing_sender)
        failed_notif = await failing_svc.dispatch_notification(
            NotificationDispatchRequest(
                recipient_id=recipient.id,
                channel="EMAIL",
                category="ALERT",
                title="SMTP Test",
                message="Should gracefully fail and queue retry",
            )
        )
        assert failed_notif.status == "FAILED"
        assert failed_notif.retry_count == 1
        assert len(failed_notif.delivery_logs) == 1
        assert failed_notif.delivery_logs[0].status == "FAILED"
        await session.commit()

    async with get_db_session() as session:
        recovery_svc = NotificationService(session, external_sender=lambda ch, _n: f"Delivered via {ch} 200 OK")
        recovered_count = await recovery_svc.retry_failed()
        assert recovered_count >= 1
        await session.commit()


@pytest.mark.asyncio
async def test_phase5_workflow_conditional_parallel_delegation_sla_and_lifecycle():
    """
    Comprehensive Phase 5 Workflow Engine Integration Suite:
      1. Author Draft workflow definition with Conditional Stage + Parallel Gateway (ALL) + Execution Stage.
      2. Edit draft -> Publish & Activate -> confirm published version is immutable (PUT returns 409).
      3. Enforce Anti-Self-Approval (initiator holding target role cannot approve own stage).
      4. Conditional Routing: Low-amount request skips high-value Finance stage; high-amount executes it.
      5. Parallel Gateway (ALL): Finance + HR must BOTH approve before stage advances.
      6. Delegation Execution: Active Delegation grants delegate authority to approve HOD CSE stage (records delegation_id).
      7. Scope Enforcement: HOD MECH cannot act on HOD CSE department task (403).
      8. Changes Requested -> Resubmit -> Re-routed Approval -> Execution/Completion separation (`APPROVED` -> `/complete` -> `COMPLETED`).
      9. Suspend (ON_HOLD + SLA paused) -> Resume -> Cancel -> Reopen (`allow_reopening=True`).
     10. Optimistic Concurrency Control (stale `current_version` -> 409) & Task Decision Idempotency.
     11. SLA Warning & Level-2 Escalation trigger (`POST /api/v1/workflows/sla/process`).
     12. Scoped Analytics (`GET /api/v1/workflows/analytics`).
    """
    actors = await _provision_test_actors()
    suffix = actors["suffix"]
    cse_id = actors["dept_cse_id"]
    mech_id = actors["dept_mech_id"]

    # Create active temporary Delegation from HOD CSE -> Delegate Faculty
    async with get_db_session() as session:
        now = datetime.now(timezone.utc)
        deleg = Delegation(
            delegator_id=actors["hod_cse"].id,
            delegatee_id=actors["delegate_fac"].id,
            source_assignment_id=actors["hod_cse_assignment_id"],
            role_id=actors["dept_head_role_id"],
            delegated_permissions=["access:role:read"],
            scope_type="DEPARTMENT",
            scope_unit_id=cse_id,
            valid_from=now - timedelta(hours=1),
            valid_to=now + timedelta(days=2),
            status="ACTIVE",
            reason="HOD attending academic senate conference",
        )
        session.add(deleg)
        await session.commit()
        deleg_id = deleg.id

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        # 1. Create workflow definition (v1 DRAFT)
        def_res = await client.post(
            "/api/v1/workflows/definitions",
            headers=_auth_header(actors["sys_admin"]),
            json={
                "code": f"GRANT_APPROVAL_{suffix}",
                "name": f"Research Grant Approval {suffix}",
                "module": "FINANCE",
                "operation_type": "RESEARCH_GRANT",
                "trigger_type": "MANUAL",
                "is_sensitive": False,
                "allow_cancellation": True,
                "allow_reopening": True,
                "prevent_self_approval": True,
                "stages": [
                    {
                        "stage_code": "HOD_REVIEW",
                        "name": "Department HOD Review",
                        "stage_order": 1,
                        "stage_type": "SEQUENTIAL",
                        "approval_policy": "ANY_ONE",
                        "required_role_code": "HOD",
                        "sla_hours": 24,
                        "warning_hours": 12,
                        "escalation_role_code": "DEAN",
                    },
                    {
                        "stage_code": "EXEC_COMMIT",
                        "name": "Grant Disbursement Execution",
                        "stage_order": 2,
                        "stage_type": "EXECUTION",
                        "approval_policy": "NONE",
                    },
                ],
            },
        )
        assert def_res.status_code == 201
        wf_def = def_res.json()["data"]
        v1_id = wf_def["versions"][0]["id"]

        # Edit DRAFT v1 to add Conditional Parallel Gateway stage (amount > 25000 triggers Finance + HR ALL-join)
        upd_res = await client.put(
            f"/api/v1/workflows/versions/{v1_id}",
            headers=_auth_header(actors["sys_admin"]),
            json={
                "allow_cancellation": True,
                "allow_reopening": True,
                "prevent_self_approval": True,
                "stages": [
                    {
                        "stage_code": "HOD_REVIEW",
                        "name": "Department HOD Review",
                        "stage_order": 1,
                        "stage_type": "SEQUENTIAL",
                        "approval_policy": "ANY_ONE",
                        "required_role_code": "HOD",
                        "sla_hours": 24,
                        "warning_hours": 12,
                        "escalation_role_code": "DEAN",
                    },
                    {
                        "stage_code": "HIGH_VALUE_COMMITTEE",
                        "name": "Finance + HR Parallel Committee",
                        "stage_order": 2,
                        "stage_type": "PARALLEL_GATEWAY",
                        "approval_policy": "ALL",
                        "routing_condition": {
                            "field": "amount",
                            "operator": "GREATER_THAN",
                            "value": 25000,
                        },
                        "parallel_branches": [
                            {
                                "branch_code": "FIN_CLEAR",
                                "name": "Finance Budget Clearance",
                                "required_role_code": actors["fin_role_code"],
                                "is_mandatory": True,
                                "sla_hours": 48,
                                "warning_hours": 24,
                            },
                            {
                                "branch_code": "HR_CLEAR",
                                "name": "HR Compliance Clearance",
                                "required_role_code": actors["hr_role_code"],
                                "is_mandatory": True,
                                "sla_hours": 48,
                                "warning_hours": 24,
                            },
                        ],
                    },
                    {
                        "stage_code": "EXEC_COMMIT",
                        "name": "Grant Disbursement Execution",
                        "stage_order": 3,
                        "stage_type": "EXECUTION",
                        "approval_policy": "NONE",
                    },
                ],
            },
        )
        assert upd_res.status_code == 200
        assert len(upd_res.json()["data"]["stages"]) == 3

        # Publish & Activate v1 -> makes it immutable
        pub_res = await client.post(
            f"/api/v1/workflows/versions/{v1_id}/publish?activate=true",
            headers=_auth_header(actors["sys_admin"]),
        )
        assert pub_res.status_code == 200
        assert pub_res.json()["data"]["status"] == "ACTIVE"
        assert pub_res.json()["data"]["is_immutable"] is True

        # Editing published immutable version must fail (409)
        immut_res = await client.put(
            f"/api/v1/workflows/versions/{v1_id}",
            headers=_auth_header(actors["sys_admin"]),
            json={
                "allow_cancellation": True,
                "allow_reopening": False,
                "prevent_self_approval": True,
                "stages": [{"stage_code": "XX", "name": "XX Stage", "stage_order": 1}],
            },
        )
        assert immut_res.status_code == 409

        # 3. Anti-self-approval test: HOD CSE starts workflow and tries to approve own HOD_REVIEW task
        self_inst_res = await client.post(
            "/api/v1/workflows/instances",
            headers=_auth_header(actors["hod_cse"]),
            json={
                "definition_code": wf_def["code"],
                "entity_type": "ResearchGrant",
                "entity_id": str(uuid.uuid4()),
                "org_unit_id": str(cse_id),
                "context_data": {"amount": 10000},
                "auto_submit": True,
            },
        )
        assert self_inst_res.status_code == 201
        self_inst = self_inst_res.json()["data"]
        self_task_id = self_inst["tasks"][0]["id"]

        blocked_self = await client.post(
            f"/api/v1/workflows/tasks/{self_task_id}/approve",
            headers=_auth_header(actors["hod_cse"]),
            json={"remarks": "Trying self-approval"},
        )
        assert blocked_self.status_code == 403

        # 4. Conditional skip test (low amount = 15000 <= 25000 skips HIGH_VALUE_COMMITTEE)
        #    Also tests Scope Isolation (HOD MECH blocked) & Delegation (delegate_fac approves!)
        low_res = await client.post(
            "/api/v1/workflows/instances",
            headers=_auth_header(actors["faculty_req"]),
            json={
                "definition_code": wf_def["code"],
                "entity_type": "ResearchGrant",
                "entity_id": str(uuid.uuid4()),
                "org_unit_id": str(cse_id),
                "context_data": {"amount": 15000},
                "auto_submit": True,
                "idempotency_key": f"low-grant-{suffix}",
            },
        )
        assert low_res.status_code == 201
        low_inst = low_res.json()["data"]
        low_task_id = low_inst["tasks"][0]["id"]

        # HOD MECH (wrong department) must get 403
        wrong_dept = await client.post(
            f"/api/v1/workflows/tasks/{low_task_id}/approve",
            headers=_auth_header(actors["hod_mech"]),
            json={"remarks": "Wrong department HOD"},
        )
        assert wrong_dept.status_code == 403

        # Delegate Faculty sees the task in /my-tasks and approves using Delegation!
        del_tasks = await client.get("/api/v1/workflows/tasks/my-tasks", headers=_auth_header(actors["delegate_fac"]))
        assert del_tasks.status_code == 200
        assert any(t["id"] == low_task_id for t in del_tasks.json()["data"])

        del_approve = await client.post(
            f"/api/v1/workflows/tasks/{low_task_id}/approve",
            headers=_auth_header(actors["delegate_fac"]),
            json={"remarks": "Approved via active HOD delegation", "current_version": 1},
        )
        assert del_approve.status_code == 200
        low_after = del_approve.json()["data"]
        # Conditional stage HIGH_VALUE_COMMITTEE skipped -> advances directly to EXEC_COMMIT (APPROVED status!)
        assert low_after["status"] == "APPROVED"
        assert low_after["current_stage_code"] == "EXEC_COMMIT"
        assert any(a["delegation_id"] == str(deleg_id) for a in low_after["actions"])

        # Complete execution stage -> APPROVED transitions cleanly to COMPLETED
        comp_res = await client.post(
            f"/api/v1/workflows/instances/{low_inst['id']}/complete",
            headers=_auth_header(actors["sys_admin"]),
        )
        assert comp_res.status_code == 200
        assert comp_res.json()["data"]["status"] == "COMPLETED"

        # 5. High-value parallel gateway (amount = 80000 > 25000): Finance + HR ALL-join + OCC + Request Changes + Resubmit
        high_res = await client.post(
            "/api/v1/workflows/instances",
            headers=_auth_header(actors["faculty_req"]),
            json={
                "definition_code": wf_def["code"],
                "entity_type": "ResearchGrant",
                "entity_id": str(uuid.uuid4()),
                "org_unit_id": str(cse_id),
                "context_data": {"amount": 80000},
                "auto_submit": True,
            },
        )
        assert high_res.status_code == 201
        high_inst = high_res.json()["data"]
        hod_task_id = high_inst["tasks"][0]["id"]

        # HOD CSE requests changes -> CHANGES_REQUESTED
        chg_res = await client.post(
            f"/api/v1/workflows/tasks/{hod_task_id}/request-changes",
            headers=_auth_header(actors["hod_cse"]),
            json={"remarks": "Attach vendor quotations"},
        )
        assert chg_res.status_code == 200
        assert chg_res.json()["data"]["status"] == "CHANGES_REQUESTED"

        # Requester resubmits with updated context -> fresh PENDING_APPROVAL task
        resub_res = await client.post(
            f"/api/v1/workflows/instances/{high_inst['id']}/resubmit",
            headers=_auth_header(actors["faculty_req"]),
            json={"context_data": {"amount": 80000, "quote_attached": True}, "remarks": "Quotations attached"},
        )
        assert resub_res.status_code == 200
        resub_data = resub_res.json()["data"]
        assert resub_data["status"] == "PENDING_APPROVAL"
        new_hod_task = [t for t in resub_data["tasks"] if t["status"] == "PENDING"][0]

        # OCC check: stale version=99 fails with 409
        occ_fail = await client.post(
            f"/api/v1/workflows/tasks/{new_hod_task['id']}/approve",
            headers=_auth_header(actors["hod_cse"]),
            json={"remarks": "Stale version test", "current_version": 99},
        )
        assert occ_fail.status_code == 409

        # Idempotency + HOD approval opens Parallel Gateway (2 tasks: FIN_CLEAR & HR_CLEAR)
        hod_ok = await client.post(
            f"/api/v1/workflows/tasks/{new_hod_task['id']}/approve",
            headers=_auth_header(actors["hod_cse"]),
            json={"remarks": "HOD cleared", "idempotency_key": f"hod-ok-{suffix}"},
        )
        assert hod_ok.status_code == 200
        parallel_inst = hod_ok.json()["data"]
        assert parallel_inst["current_stage_code"] == "HIGH_VALUE_COMMITTEE"
        pending_parallel = [t for t in parallel_inst["tasks"] if t["status"] == "PENDING"]
        assert len(pending_parallel) == 2

        fin_task = next(t for t in pending_parallel if t["branch_code"] == "FIN_CLEAR")
        hr_task = next(t for t in pending_parallel if t["branch_code"] == "HR_CLEAR")

        # Finance claims & approves first -> stays IN_PROGRESS/PENDING_APPROVAL waiting for HR!
        claim_fin = await client.post(
            f"/api/v1/workflows/tasks/{fin_task['id']}/claim",
            headers=_auth_header(actors["finance_officer"]),
        )
        assert claim_fin.status_code == 200
        assert claim_fin.json()["data"]["status"] == "CLAIMED"

        fin_ok = await client.post(
            f"/api/v1/workflows/tasks/{fin_task['id']}/approve",
            headers=_auth_header(actors["finance_officer"]),
            json={"remarks": "Finance verified"},
        )
        assert fin_ok.status_code == 200
        assert fin_ok.json()["data"]["status"] == "PENDING_APPROVAL"
        assert fin_ok.json()["data"]["current_stage_code"] == "HIGH_VALUE_COMMITTEE"

        # HR approves second -> ALL join satisfied -> advances to EXEC_COMMIT (APPROVED)!
        hr_ok = await client.post(
            f"/api/v1/workflows/tasks/{hr_task['id']}/approve",
            headers=_auth_header(actors["hr_officer"]),
            json={"remarks": "HR verified"},
        )
        assert hr_ok.status_code == 200
        assert hr_ok.json()["data"]["status"] == "APPROVED"
        assert hr_ok.json()["data"]["current_stage_code"] == "EXEC_COMMIT"

        # 6. Suspend -> Resume -> Cancel -> Reopen test on another instance
        susp_inst = (
            await client.post(
                "/api/v1/workflows/instances",
                headers=_auth_header(actors["faculty_req"]),
                json={
                    "definition_code": wf_def["code"],
                    "entity_type": "ResearchGrant",
                    "entity_id": str(uuid.uuid4()),
                    "org_unit_id": str(cse_id),
                    "context_data": {"amount": 12000},
                    "auto_submit": True,
                },
            )
        ).json()["data"]

        hold_res = await client.post(
            f"/api/v1/workflows/instances/{susp_inst['id']}/suspend",
            headers=_auth_header(actors["faculty_req"]),
            json={"reason": "Awaiting external sponsor letter"},
        )
        assert hold_res.status_code == 200
        assert hold_res.json()["data"]["status"] == "ON_HOLD"
        assert all(t["sla_paused"] is True for t in hold_res.json()["data"]["tasks"] if t["status"] == "PENDING")

        res_res = await client.post(
            f"/api/v1/workflows/instances/{susp_inst['id']}/resume",
            headers=_auth_header(actors["faculty_req"]),
        )
        assert res_res.status_code == 200
        assert res_res.json()["data"]["status"] == "PENDING_APPROVAL"

        can_res = await client.post(
            f"/api/v1/workflows/instances/{susp_inst['id']}/cancel",
            headers=_auth_header(actors["faculty_req"]),
            json={"reason": "Applicant withdrew research grant proposal"},
        )
        assert can_res.status_code == 200
        assert can_res.json()["data"]["status"] == "CANCELLED"

        reopen_res = await client.post(
            f"/api/v1/workflows/instances/{susp_inst['id']}/reopen",
            headers=_auth_header(actors["sys_admin"]),
            json={"reason": "Reopened by Senate order"},
        )
        assert reopen_res.status_code == 200
        assert reopen_res.json()["data"]["reopened_count"] == 1
        assert reopen_res.json()["data"]["status"] == "PENDING_APPROVAL"

        # 7. Simulate SLA Warning + Breach on self_task_id and trigger /sla/process
        async with get_db_session() as session:
            from sqlalchemy import update
            past_due = datetime.now(timezone.utc) - timedelta(hours=2)
            await session.execute(
                update(WorkflowTask)
                .where(WorkflowTask.id == uuid.UUID(self_task_id))
                .values(warning_at=past_due - timedelta(hours=12), due_at=past_due, escalation_level=0)
            )
            await session.commit()

        sla_res = await client.post("/api/v1/workflows/sla/process", headers=_auth_header(actors["sys_admin"]))
        assert sla_res.status_code == 200
        assert sla_res.json()["data"]["escalations_triggered"] >= 1

        # 8. Analytics endpoint
        ana_res = await client.get("/api/v1/workflows/analytics", headers=_auth_header(actors["sys_admin"]))
        assert ana_res.status_code == 200
        analytics = ana_res.json()["data"]
        assert analytics["total_instances"] >= 4
        assert analytics["completed_instances"] >= 1
        assert analytics["escalated_tasks"] >= 1


@pytest.mark.asyncio
async def test_phase5_workflow_parallel_quorum_anyone_reject_forward_and_version_isolation():
    """
    Covers remaining workflow patterns:
      1. Parallel Gateway ANY_ONE cancels remaining open branches immediately on first approval.
      2. Parallel Gateway QUORUM (quorum_count=2 of 3) waits for 2 approvals, then advances & cancels 3rd.
      3. Task FORWARDing updates assignment and records FORWARD history.
      4. REJECT sets workflow REJECTED and cancels remaining sibling tasks.
      5. Version isolation: activating v2 keeps in-flight v1 instances bound to v1, while new instances start on v2.
    """
    actors = await _provision_test_actors()
    suffix = actors["suffix"]
    cse_id = actors["dept_cse_id"]

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        # Create v1 with QUORUM (2 of 3 branches: HOD, FIN, HR) + ANY_ONE (DEAN / FIN)
        def_res = await client.post(
            "/api/v1/workflows/definitions",
            headers=_auth_header(actors["sys_admin"]),
            json={
                "code": f"SENATE_MEMO_{suffix}",
                "name": f"Senate Quorum Memo {suffix}",
                "module": "ACADEMIC",
                "operation_type": "CURRICULUM_CHANGE",
                "allow_cancellation": True,
                "allow_reopening": False,
                "prevent_self_approval": True,
                "stages": [
                    {
                        "stage_code": "QUORUM_PANEL",
                        "name": "3-Member Quorum Panel",
                        "stage_order": 1,
                        "stage_type": "PARALLEL_GATEWAY",
                        "approval_policy": "QUORUM",
                        "quorum_count": 2,
                        "parallel_branches": [
                            {"branch_code": "BR_HOD", "name": "HOD Vote", "required_role_code": "HOD"},
                            {"branch_code": "BR_FIN", "name": "Finance Vote", "required_role_code": actors["fin_role_code"]},
                            {"branch_code": "BR_HR", "name": "HR Vote", "required_role_code": actors["hr_role_code"]},
                        ],
                    },
                    {
                        "stage_code": "FINAL_ANYONE",
                        "name": "Any Final Authority",
                        "stage_order": 2,
                        "stage_type": "PARALLEL_GATEWAY",
                        "approval_policy": "ANY_ONE",
                        "parallel_branches": [
                            {"branch_code": "BR_DEAN", "name": "Dean Signoff", "required_role_code": "DEAN"},
                            {"branch_code": "BR_SYS", "name": "Admin Signoff", "required_role_code": "SYSTEM_ADMIN"},
                        ],
                    },
                ],
            },
        )
        assert def_res.status_code == 201
        wf_def = def_res.json()["data"]
        v1_id = wf_def["versions"][0]["id"]
        assert (
            await client.post(
                f"/api/v1/workflows/versions/{v1_id}/publish?activate=true",
                headers=_auth_header(actors["sys_admin"]),
            )
        ).status_code == 200

        # Start in-flight v1 instance BEFORE creating v2
        inst1 = (
            await client.post(
                "/api/v1/workflows/instances",
                headers=_auth_header(actors["faculty_req"]),
                json={
                    "definition_code": wf_def["code"],
                    "entity_type": "CurriculumMemo",
                    "entity_id": str(uuid.uuid4()),
                    "org_unit_id": str(cse_id),
                    "auto_submit": True,
                },
            )
        ).json()["data"]
        assert inst1["version_id"] == v1_id
        t_hod = next(t for t in inst1["tasks"] if t["branch_code"] == "BR_HOD")
        t_fin = next(t for t in inst1["tasks"] if t["branch_code"] == "BR_FIN")
        t_hr = next(t for t in inst1["tasks"] if t["branch_code"] == "BR_HR")

        # Create and activate v2 (single DEAN stage) while inst1 is still in flight on v1
        v2_res = await client.post(
            f"/api/v1/workflows/definitions/{wf_def['id']}/versions",
            headers=_auth_header(actors["sys_admin"]),
            json={
                "stages": [
                    {
                        "stage_code": "V2_DEAN_ONLY",
                        "name": "Dean Fast-Track v2",
                        "stage_order": 1,
                        "stage_type": "SEQUENTIAL",
                        "approval_policy": "ANY_ONE",
                        "required_role_code": "DEAN",
                    }
                ]
            },
        )
        assert v2_res.status_code == 201
        v2_id = v2_res.json()["data"]["id"]
        assert (
            await client.post(
                f"/api/v1/workflows/versions/{v2_id}/publish?activate=true",
                headers=_auth_header(actors["sys_admin"]),
            )
        ).status_code == 200

        # New instance must bind to v2; existing inst1 must finish on v1!
        inst2 = (
            await client.post(
                "/api/v1/workflows/instances",
                headers=_auth_header(actors["faculty_req"]),
                json={
                    "definition_code": wf_def["code"],
                    "entity_type": "CurriculumMemo",
                    "entity_id": str(uuid.uuid4()),
                    "org_unit_id": str(cse_id),
                    "auto_submit": True,
                },
            )
        ).json()["data"]
        assert inst2["version_id"] == v2_id
        assert inst2["current_stage_code"] == "V2_DEAN_ONLY"

        # Forward HR task -> another user (sys_admin), approve HOD (1/2 quorum), approve FIN (2/2 quorum!)
        fwd_res = await client.post(
            f"/api/v1/workflows/tasks/{t_hr['id']}/forward",
            headers=_auth_header(actors["hr_officer"]),
            json={"target_user_id": str(actors["sys_admin"].id), "remarks": "Forwarding during leave"},
        )
        assert fwd_res.status_code == 200
        assert fwd_res.json()["data"]["assigned_user_id"] == str(actors["sys_admin"].id)

        # 1st vote of QUORUM=2 -> remains at QUORUM_PANEL
        after_1 = (
            await client.post(
                f"/api/v1/workflows/tasks/{t_hod['id']}/approve",
                headers=_auth_header(actors["hod_cse"]),
                json={"remarks": "Vote 1"},
            )
        ).json()["data"]
        assert after_1["current_stage_code"] == "QUORUM_PANEL"

        # 2nd vote of QUORUM=2 -> advances to FINAL_ANYONE and cancels 3rd branch (BR_HR)!
        after_2 = (
            await client.post(
                f"/api/v1/workflows/tasks/{t_fin['id']}/approve",
                headers=_auth_header(actors["finance_officer"]),
                json={"remarks": "Vote 2"},
            )
        ).json()["data"]
        assert after_2["current_stage_code"] == "FINAL_ANYONE"
        hr_post = next(t for t in after_2["tasks"] if t["id"] == t_hr["id"])
        assert hr_post["status"] == "CANCELLED"

        # ANY_ONE stage: DEAN approves -> workflow immediately APPROVED and BR_SYS cancelled!
        anyone_dean = next(t for t in after_2["tasks"] if t["branch_code"] == "BR_DEAN" and t["status"] == "PENDING")
        anyone_sys = next(t for t in after_2["tasks"] if t["branch_code"] == "BR_SYS" and t["status"] == "PENDING")
        final_ok = (
            await client.post(
                f"/api/v1/workflows/tasks/{anyone_dean['id']}/approve",
                headers=_auth_header(actors["dean"]),
                json={"remarks": "Dean approved ANY_ONE"},
            )
        ).json()["data"]
        assert final_ok["status"] == "APPROVED"
        assert next(t for t in final_ok["tasks"] if t["id"] == anyone_sys["id"])["status"] == "CANCELLED"

        # REJECT test on inst2 (v2)
        v2_task = inst2["tasks"][0]
        missing_reason_res = await client.post(
            f"/api/v1/workflows/tasks/{v2_task['id']}/reject",
            headers=_auth_header(actors["dean"]),
            json={"remarks": "   "},
        )
        assert missing_reason_res.status_code == 400

        rej_res = await client.post(
            f"/api/v1/workflows/tasks/{v2_task['id']}/reject",
            headers=_auth_header(actors["dean"]),
            json={"remarks": "Curriculum proposal rejected"},
        )
        assert rej_res.status_code == 200
        assert rej_res.json()["data"]["status"] == "REJECTED"

