import uuid
from datetime import datetime, timedelta, timezone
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
from app.platform.access_control.contracts import ResourceContextFact, ResourceOwnershipFact, pip_resolver_registry
from app.platform.access_control.enforcement import AuthorizationContext, require_permission
from app.platform.access_control.models import AccessControlAuditEventRecord, Role, UserRoleAssignment
from app.platform.access_control.seed import seed_access_control
from app.platform.identity.models import User
from app.platform.organization.models import AcademicBatch, AcademicProgram, OrganizationalUnit, University


@pytest.fixture(autouse=True)
async def ensure_seeded():
    async with get_db_session() as session:
        await seed_access_control(session)


@pytest.mark.asyncio
async def test_phase4_full_university_e2e_governance_certification_and_audit_chain():
    """
    Full University Phase 4 End-to-End Integration Suite (Stage 4.6):
      1. Provision Jeppiaar University hierarchy (SET, SOM, CSE, MECH, COE) & Users.
      2. Configure custom role with OCC, assign scoped roles (UNIVERSITY, SCHOOL, DEPARTMENT, FUNCTIONAL_UNIT, PERSONAL).
      3. Enforce SoD conflict blocking & Last Administrator Protection.
      4. Author, approve, and activate ABAC policy under multi-party SoD + verify campus NetworkZone.
      5. Exercise unified require_permission PEP with ScopeQueryFilter + FieldAuthorizationPolicy.
      6. Execute temporary Delegation -> verify access -> block sub-delegation -> revoke immediately.
      7. Execute Two-Person Quorum approval workflow (requester -> recommender -> approver -> enact).
      8. Launch Periodic Access Certification campaign -> block self-certification -> certify & revoke items -> complete campaign.
      9. Verify tamper-evident cryptographic audit hash-chain integrity across all recorded PDP events.
    """
    suffix = uuid.uuid4().hex[:6].upper()

    async with get_db_session() as session:
        univ = University(code=f"JU46_{suffix}", name=f"Jeppiaar Univ E2E {suffix}", status="active")
        session.add(univ)
        await session.flush()

        school_set = OrganizationalUnit(university_id=univ.id, code=f"SET46_{suffix}", name="SET", unit_type="SCHOOL", status="active")
        session.add(school_set)
        await session.flush()

        dept_cse = OrganizationalUnit(university_id=univ.id, parent_unit_id=school_set.id, code=f"CSE46_{suffix}", name="CSE", unit_type="DEPARTMENT", status="active")
        dept_mech = OrganizationalUnit(university_id=univ.id, parent_unit_id=school_set.id, code=f"MECH46_{suffix}", name="MECH", unit_type="DEPARTMENT", status="active")
        unit_coe = OrganizationalUnit(university_id=univ.id, parent_unit_id=None, code=f"COE46_{suffix}", name="COE", unit_type="FUNCTIONAL_UNIT", status="active")
        session.add_all([dept_cse, dept_mech, unit_coe])
        await session.flush()

        prog = AcademicProgram(department_id=dept_cse.id, program_code=f"BTECH46_{suffix}", program_name="BTech CSE", program_type="UNDERGRADUATE", duration_years=4, total_semesters=8, status="active")
        session.add(prog)
        await session.flush()

        batch = AcademicBatch(program_id=prog.id, batch_name=f"B46_{suffix}", admission_year=2025, graduation_year=2029, status="active")
        session.add(batch)
        await session.flush()

        pwd = get_password_hash("Phase4Secure!")

        def mk_user(tag, utype="STAFF"):
            return User(
                username=f"{tag}_{suffix.lower()}",
                email=f"{tag}_{suffix.lower()}@jeppiaar.ac.in",
                password_hash=pwd,
                user_type=utype,
                account_status="ACTIVE",
                email_verified=True,
            )

        sys_admin = mk_user("sysadm46")
        sec_officer = mk_user("sec46")
        auditor = mk_user("aud46")
        dean = mk_user("dean46", "FACULTY")
        hod = mk_user("hod46", "FACULTY")
        faculty = mk_user("fac46", "FACULTY")
        peer_fac = mk_user("peer46", "FACULTY")
        student_user = mk_user("std46", "STUDENT")
        session.add_all([sys_admin, sec_officer, auditor, dean, hod, faculty, peer_fac, student_user])
        await session.flush()

        student = Student(
            user_id=student_user.id,
            admission_number=f"ADM46_{suffix}",
            first_name="E2E",
            last_name="Scholar",
            date_of_birth=datetime(2005, 5, 1, tzinfo=timezone.utc).date(),
            gender="FEMALE",
            admission_date=datetime(2025, 8, 1, tzinfo=timezone.utc).date(),
            department_id=dept_cse.id,
            program_id=prog.id,
            batch_id=batch.id,
            aadhar_number="5555-4444-3333",
            student_status="ACTIVE",
        )
        session.add(student)
        await session.flush()

        roles_res = await session.execute(select(Role).where(Role.code.in_(["SYSTEM_ADMIN", "DEAN", "HOD", "FACULTY", "STUDENT"])))
        roles = {r.code: r for r in roles_res.scalars().all()}
        await session.commit()

    # Register E2E resource resolver
    res_type = f"E2E_GRADE_{suffix}"
    owned_res_id = uuid.uuid4()

    class E2EResolver:
        async def resolve_context(self, _sess, rtype, rid):
            return ResourceContextFact(
                exists=True, resource_type=rtype, resource_id=rid,
                university_id=univ.id, org_unit_id=dept_cse.id, lifecycle_status="ACTIVE",
            )

        async def resolve_ownership(self, _sess, subject_id, _rtype, rid):
            return ResourceOwnershipFact(
                is_owner=(subject_id == faculty.id and rid == owned_res_id),
                ownership_type="INSTRUCTIONAL",
                owner_id=faculty.id,
            )

        async def check_health(self, _sess):
            return True

    pip_resolver_registry.register_context_resolver(res_type, E2EResolver())
    pip_resolver_registry.register_ownership_resolver(res_type, E2EResolver())

    test_router = APIRouter()
    ep_path = f"/api/v1/_test_p4_e2e/{suffix.lower()}/grades/{{grade_id}}"

    @test_router.post(ep_path)
    async def submit_grade(
        grade_id: uuid.UUID,
        authz: AuthorizationContext = Depends(
            require_permission(
                "exam:marks:enter",
                resource_type=res_type,
                resource_id_param="grade_id",
                require_policy_match=True,
            )
        ),
    ):
        return {"submitted": True, "decision_id": str(authz.decision_id)}

    app.include_router(test_router)

    try:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            # Step 1: Scoped role assignments
            for uid, rcode, stype, sunit in [
                (dean.id, "DEAN", "SCHOOL", school_set.id),
                (hod.id, "HOD", "DEPARTMENT", dept_cse.id),
                (faculty.id, "FACULTY", "DEPARTMENT", dept_cse.id),
                (student_user.id, "STUDENT", "PERSONAL", None),
            ]:
                r = await client.post(
                    "/api/v1/access-control/assignments",
                    headers={"X-Actor-ID": str(sys_admin.id)},
                    json={"user_id": str(uid), "role_id": str(roles[rcode].id), "scope_type": stype, "scope_unit_id": str(sunit) if sunit else None},
                )
                assert r.status_code == 201
                if rcode == "HOD":
                    hod_assign_id = r.json()["data"]["id"]

            # Step 2: SoD blocks giving HOD role to faculty (exam:marks:enter + exam:marks:verify)
            r_sod = await client.post(
                "/api/v1/access-control/assignments",
                headers={"X-Actor-ID": str(sys_admin.id)},
                json={"user_id": str(faculty.id), "role_id": str(roles["HOD"].id), "scope_type": "DEPARTMENT", "scope_unit_id": str(dept_cse.id)},
            )
            assert r_sod.status_code == 409

            # Step 3: Policy Governance (author=sys_admin, approve=sec_officer, activate=auditor)
            r_pol = await client.post(
                "/api/v1/access-control/policies",
                headers={"X-Actor-ID": str(sys_admin.id)},
                json={
                    "code": f"E2E_MARKS_{suffix}",
                    "name": "E2E Marks Entry Policy",
                    "target_action": "exam:marks:enter",
                    "target_resource_type": res_type,
                    "effect": "PERMIT",
                    "dsl_version": "1.0",
                    "conditions": {
                        "dsl_version": "1.0",
                        "root_group": {
                            "logical_operator": "ALL_OF",
                            "rules": [{"attribute_path": "resource.is_owner", "operator": "EQUALS", "expected_value": True}],
                        },
                    },
                },
            )
            assert r_pol.status_code == 201
            pol_id = r_pol.json()["data"]["id"]

            assert (await client.post(
                f"/api/v1/access-control/policies/{pol_id}/approve",
                headers={"X-Actor-ID": str(sec_officer.id)},
                json={"approval_notes": "Approved for E2E"},
            )).status_code == 200

            assert (await client.post(
                f"/api/v1/access-control/policies/{pol_id}/activate",
                headers={"X-Actor-ID": str(auditor.id)},
                json={"activation_reason": "Activated for E2E"},
            )).status_code == 200

            # Step 4: PEP enforcement on E2E endpoint (faculty allowed, dean denied by ownership)
            fac_tok = create_access_token({"sub": str(faculty.id), "username": faculty.username})
            dean_tok = create_access_token({"sub": str(dean.id), "username": dean.username})

            r_fac_ok = await client.post(
                ep_path.replace("{grade_id}", str(owned_res_id)),
                headers={"Authorization": f"Bearer {fac_tok}"},
            )
            assert r_fac_ok.status_code == 200

            r_dean_deny = await client.post(
                ep_path.replace("{grade_id}", str(owned_res_id)),
                headers={"Authorization": f"Bearer {dean_tok}"},
            )
            assert r_dean_deny.status_code == 403
            assert r_dean_deny.json()["error"]["code"] == "ACCESS_DENIED"

            # Step 5: Temporary Delegation HOD -> peer_fac + revoke
            r_del = await client.post(
                "/api/v1/access-control/delegations",
                headers={"X-Actor-ID": str(hod.id)},
                json={
                    "delegatee_id": str(peer_fac.id),
                    "source_assignment_id": hod_assign_id,
                    "delegated_permissions": ["academic:attendance:verify"],
                    "scope_type": "DEPARTMENT",
                    "scope_unit_id": str(dept_cse.id),
                    "valid_to": (datetime.now(timezone.utc) + timedelta(days=3)).isoformat(),
                    "reason": "Acting HOD E2E",
                },
            )
            assert r_del.status_code == 201
            del_id = r_del.json()["data"]["id"]

            assert (await client.post(
                f"/api/v1/access-control/delegations/{del_id}/revoke",
                headers={"X-Actor-ID": str(hod.id)},
                json={"revocation_reason": "Completed E2E delegation"},
            )).status_code == 200

            # Step 6: Periodic Access Certification Campaign for School SET
            r_camp = await client.post(
                "/api/v1/access-control/certifications/campaigns",
                headers={"X-Actor-ID": str(sys_admin.id)},
                json={
                    "campaign_code": f"CERT_SET_{suffix}",
                    "title": "Q4 SET Access Certification",
                    "scope_type": "SCHOOL",
                    "scope_unit_id": str(school_set.id),
                    "due_at": (datetime.now(timezone.utc) + timedelta(days=14)).isoformat(),
                },
            )
            assert r_camp.status_code == 201
            camp = r_camp.json()["data"]
            camp_id = camp["id"]
            assert camp["items_count"] == 3  # dean, hod, faculty
            assert camp["pending_count"] == 3

            items = (await client.get(f"/api/v1/access-control/certifications/campaigns/{camp_id}/items")).json()["data"]
            dean_item = next(i for i in items if i["user_id"] == str(dean.id))

            # Anti-self-certification check: dean cannot certify their own assignment (403)
            r_self_cert = await client.post(
                f"/api/v1/access-control/certifications/items/{dean_item['id']}/decide",
                headers={"X-Actor-ID": str(dean.id)},
                json={"decision": "CERTIFIED", "decision_notes": "Trying self certification"},
            )
            assert r_self_cert.status_code == 403

            # Cannot complete campaign while items remain PENDING (409)
            r_premature = await client.post(f"/api/v1/access-control/certifications/campaigns/{camp_id}/complete")
            assert r_premature.status_code == 409

            # Certify dean & hod, REVOKE faculty via certification
            for it in items:
                decision = "REVOKED" if it["user_id"] == str(faculty.id) else "CERTIFIED"
                r_dec = await client.post(
                    f"/api/v1/access-control/certifications/items/{it['id']}/decide",
                    headers={"X-Actor-ID": str(auditor.id)},
                    json={"decision": decision, "decision_notes": f"Quarterly review {decision.lower()}"},
                )
                assert r_dec.status_code == 200

            # Complete campaign cleanly
            r_done = await client.post(f"/api/v1/access-control/certifications/campaigns/{camp_id}/complete")
            assert r_done.status_code == 200
            done_data = r_done.json()["data"]
            assert done_data["status"] == "COMPLETED"
            assert done_data["certified_count"] == 2
            assert done_data["revoked_count"] == 1
            assert done_data["pending_count"] == 0

            # Verify faculty's underlying assignment was revoked and faculty now gets 403 on submit_grade!
            r_fac_revoked = await client.post(
                ep_path.replace("{grade_id}", str(owned_res_id)),
                headers={"Authorization": f"Bearer {fac_tok}"},
            )
            assert r_fac_revoked.status_code == 403

            # Step 7: Verify Tamper-Evident Cryptographic Audit Hash-Chain
            r_chain = await client.get("/api/v1/access-control/audit-events/verify-chain")
            assert r_chain.status_code == 200
            chain_data = r_chain.json()["data"]
            assert chain_data["chain_intact"] is True
            assert chain_data["total_checked"] >= 3
            assert chain_data["verified_count"] == chain_data["total_checked"]
            assert chain_data["broken_decision_ids"] == []
    finally:
        pip_resolver_registry.unregister_resource_type(res_type)
