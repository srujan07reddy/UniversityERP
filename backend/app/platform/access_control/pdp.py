import ipaddress
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_correlation_id, logger
from app.database.session import get_db_session
from app.platform.access_control.cache import (
    AuthzCacheManager,
    authz_cache_manager,
    build_authz_cache_key,
    compute_context_hash,
    compute_role_vector_hash,
)
from app.platform.access_control.contracts import PIPResolverRegistry, ResourceOwnershipFact, pip_resolver_registry
from app.platform.access_control.dsl import (
    ConditionEvaluatorV1,
    PolicyOutcome,
    extract_referenced_attributes,
    extract_window_names,
)
from app.platform.access_control.events import (
    AccessControlAuditEvent,
    AuthorizationAuditPayload,
    redact_audit_evidence,
)
from app.platform.access_control.governance_service import compute_audit_event_hash
from app.platform.access_control.models import AccessControlAuditEventRecord
from app.platform.access_control.pip import PolicyInformationPoint
from app.platform.access_control.repositories import PolicyRepository
from app.platform.access_control.schemas import AuthorizationEvaluationResponse
from app.platform.access_control.services import ScopeResolverService


@dataclass
class AuthorizationRequest:
    subject_id: uuid.UUID
    action: str
    resource_type: str
    resource_id: Optional[uuid.UUID] = None
    target_unit_id: Optional[uuid.UUID] = None
    target_user_id: Optional[uuid.UUID] = None
    expected_university_id: Optional[uuid.UUID] = None
    client_ip: Optional[ipaddress.IPv4Address | ipaddress.IPv6Address] = None
    jwt_claims: Optional[Dict[str, Any]] = None
    client_metadata: Optional[Dict[str, Any]] = None
    correlation_id: Optional[str] = None
    evaluation_time: Optional[datetime] = None
    verify_live_session: bool = False
    persist_audit: bool = True
    missing_attributes_override: Optional[List[str]] = None


class PolicyDecisionPoint:
    """
    Centralized XACML-aligned Policy Decision Point (PDP) for Stage 4.3.
    Implements Deny-Overrides with Default-Deny, Contract 1/Contract 2 decoupling,
    verifiable cache fencing with AUTHORITATIVE_DB_FALLBACK, and privacy-preserving audit trails.
    """

    def __init__(
        self,
        session: AsyncSession,
        *,
        registry: Optional[PIPResolverRegistry] = None,
        cache_manager: Optional[AuthzCacheManager] = None,
    ) -> None:
        self.session = session
        self.registry = registry or pip_resolver_registry
        self.cache = cache_manager or authz_cache_manager
        self.pip = PolicyInformationPoint(session, registry=self.registry)
        self.policy_repo = PolicyRepository(session)
        self.scope_service = ScopeResolverService(session)

    async def _record_audit(
        self,
        *,
        decision_id: uuid.UUID,
        req: AuthorizationRequest,
        matched_policy_ids: List[str],
        decision: str,
        decision_code: str,
        reason: str,
        evidence: Dict[str, Any],
        now: datetime,
    ) -> None:
        corr_id = req.correlation_id or get_correlation_id() or str(decision_id)
        redacted = redact_audit_evidence(evidence)
        payload = AuthorizationAuditPayload(
            decision_id=decision_id,
            subject_id=req.subject_id,
            action=req.action,
            resource_type=req.resource_type.upper(),
            resource_id=req.resource_id,
            matched_policy_ids=matched_policy_ids,
            decision=decision,
            decision_code=decision_code,
            timestamp=now,
            correlation_id=corr_id,
            reason=reason,
            redacted_evidence=redacted,
        )
        AccessControlAuditEvent.policy_evaluated(payload)

        if not req.persist_audit:
            return

        try:
            async with get_db_session() as audit_session:
                # Serialize chain tip updates with a transaction-scoped advisory lock
                await audit_session.execute(text("SELECT pg_advisory_xact_lock(406001)"))
                latest_hash = (
                    await audit_session.execute(
                        select(AccessControlAuditEventRecord.event_hash)
                        .where(AccessControlAuditEventRecord.event_hash.is_not(None))
                        .order_by(AccessControlAuditEventRecord.created_at.desc(), AccessControlAuditEventRecord.id.desc())
                        .limit(1)
                    )
                ).scalars().first()
                prev_hash = latest_hash or "GENESIS"
                ev_hash = compute_audit_event_hash(
                    prev_event_hash=prev_hash,
                    decision_id=decision_id,
                    subject_id=req.subject_id,
                    action=req.action,
                    resource_type=req.resource_type.upper(),
                    resource_id=req.resource_id,
                    decision=decision,
                    decision_code=decision_code,
                    correlation_id=corr_id,
                    occurred_at=now,
                    redacted_evidence=redacted,
                )
                record = AccessControlAuditEventRecord(
                    decision_id=decision_id,
                    subject_id=req.subject_id,
                    action=req.action,
                    resource_type=req.resource_type.upper(),
                    resource_id=req.resource_id,
                    matched_policy_ids=matched_policy_ids,
                    decision=decision,
                    decision_code=decision_code,
                    correlation_id=corr_id,
                    reason=reason,
                    redacted_evidence=redacted,
                    occurred_at=now,
                    prev_event_hash=prev_hash,
                    event_hash=ev_hash,
                )
                audit_session.add(record)
                await audit_session.commit()
        except Exception as exc:
            logger.warning(f"Independent audit session commit failed ({exc}); recording on request session")
            try:
                ev_hash = compute_audit_event_hash(
                    prev_event_hash="GENESIS",
                    decision_id=decision_id,
                    subject_id=req.subject_id,
                    action=req.action,
                    resource_type=req.resource_type.upper(),
                    resource_id=req.resource_id,
                    decision=decision,
                    decision_code=decision_code,
                    correlation_id=corr_id,
                    occurred_at=now,
                    redacted_evidence=redacted,
                )
                self.session.add(
                    AccessControlAuditEventRecord(
                        decision_id=decision_id,
                        subject_id=req.subject_id,
                        action=req.action,
                        resource_type=req.resource_type.upper(),
                        resource_id=req.resource_id,
                        matched_policy_ids=matched_policy_ids,
                        decision=decision,
                        decision_code=decision_code,
                        correlation_id=corr_id,
                        reason=reason,
                        redacted_evidence=redacted,
                        occurred_at=now,
                        prev_event_hash="GENESIS",
                        event_hash=ev_hash,
                    )
                )
                await self.session.flush()
            except Exception as inner_exc:
                logger.error(f"Failed to persist authorization audit event: {inner_exc}")

    async def evaluate(self, req: AuthorizationRequest) -> AuthorizationEvaluationResponse:
        decision_id = uuid.uuid4()
        now = req.evaluation_time or datetime.now(timezone.utc)
        resource_type_norm = req.resource_type.upper()

        try:
            return await self._evaluate_internal(decision_id=decision_id, req=req, now=now, resource_type_norm=resource_type_norm)
        except Exception as exc:
            # Fail-Secure Default (S43-13 / S43-25): Never fail open on runtime or DB error
            logger.exception(f"Unexpected PDP evaluation failure (FAIL_SECURE_DENY): {exc}")
            reason = "Authorization evaluation failed securely due to internal error"
            await self._record_audit(
                decision_id=decision_id,
                req=req,
                matched_policy_ids=[],
                decision="DENY",
                decision_code="FAIL_SECURE_DENY",
                reason=reason,
                evidence={"error_type": type(exc).__name__},
                now=now,
            )
            return AuthorizationEvaluationResponse(
                decision_id=decision_id,
                allowed=False,
                decision="DENY",
                decision_code="FAIL_SECURE_DENY",
                reason=reason,
                matched_policy_ids=[],
                used_cache=False,
                used_db_fallback=True,
            )

    async def _evaluate_internal(
        self,
        *,
        decision_id: uuid.UUID,
        req: AuthorizationRequest,
        now: datetime,
        resource_type_norm: str,
    ) -> AuthorizationEvaluationResponse:
        # 0. Sanitize client metadata (Anti-Spoofing S43-10)
        _clean_meta, stripped_keys = self.pip.sanitize_client_metadata(req.client_metadata, req.subject_id)
        action_domain, action_risk_level = await self.pip.resolve_action_metadata(req.action)
        is_critical_op = action_risk_level == "CRITICAL"

        # 1. Resolve Subject + Live Session Validation (for CRITICAL or explicit live check)
        subject = await self.pip.resolve_subject(
            req.subject_id,
            jwt_claims=req.jwt_claims,
            verify_live_session=req.verify_live_session or is_critical_op,
            now_utc=now,
        )

        # 2. Account Active Guard (S43-12)
        if subject.user is None or subject.account_status != "ACTIVE":
            reason = f"Subject account is not active (status={subject.account_status})"
            await self._record_audit(
                decision_id=decision_id,
                req=req,
                matched_policy_ids=[],
                decision="DENY",
                decision_code="ACCOUNT_INACTIVE",
                reason=reason,
                evidence={"account_status": subject.account_status, "stripped_claims": stripped_keys},
                now=now,
            )
            return AuthorizationEvaluationResponse(
                decision_id=decision_id,
                allowed=False,
                decision="DENY",
                decision_code="ACCOUNT_INACTIVE",
                reason=reason,
            )

        # 3. Live Session Revocation Guard (S43-45)
        if subject.session_revoked:
            reason = "Session has been revoked or expired; live session validation failed"
            await self._record_audit(
                decision_id=decision_id,
                req=req,
                matched_policy_ids=[],
                decision="DENY",
                decision_code="SESSION_REVOKED",
                reason=reason,
                evidence={"assurance_level": subject.session_assurance.assurance_level},
                now=now,
            )
            return AuthorizationEvaluationResponse(
                decision_id=decision_id,
                allowed=False,
                decision="DENY",
                decision_code="SESSION_REVOKED",
                reason=reason,
            )

        # 4. RBAC Permission Prerequisite (Assignments + Active Delegations) (S43-01 / Stage 4.4)
        has_rbac_perm = False
        for assignment in subject.active_assignments:
            if not assignment.role or assignment.role.status != "ACTIVE":
                continue
            for assoc in assignment.role.permissions_association:
                if assoc.permission and assoc.permission.is_active and assoc.permission.code == req.action:
                    has_rbac_perm = True
                    break
            if has_rbac_perm:
                break

        if not has_rbac_perm:
            for deleg in subject.active_delegations:
                if not deleg.role or deleg.role.status != "ACTIVE":
                    continue
                if req.action in (deleg.delegated_permissions or []):
                    is_active = any(
                        assoc.permission and assoc.permission.is_active and assoc.permission.code == req.action
                        for assoc in deleg.role.permissions_association
                    )
                    if is_active:
                        has_rbac_perm = True
                        break

        if not has_rbac_perm:
            reason = f"Subject lacks required RBAC permission '{req.action}'"
            await self._record_audit(
                decision_id=decision_id,
                req=req,
                matched_policy_ids=[],
                decision="DENY",
                decision_code="PERMISSION_MISSING",
                reason=reason,
                evidence={"assigned_roles": subject.assigned_role_codes},
                now=now,
            )
            return AuthorizationEvaluationResponse(
                decision_id=decision_id,
                allowed=False,
                decision="DENY",
                decision_code="PERMISSION_MISSING",
                reason=reason,
            )

        # 5. Contract 1: Authoritative Resource Context Resolution (Section 11.6.1)
        resource_context, res_err = await self.pip.resolve_resource_context(
            resource_type_norm,
            req.resource_id,
            expected_university_id=req.expected_university_id,
        )
        if res_err is not None:
            reason = f"Resource context resolution failed ({res_err})"
            await self._record_audit(
                decision_id=decision_id,
                req=req,
                matched_policy_ids=[],
                decision="DENY",
                decision_code=res_err,
                reason=reason,
                evidence={"resource_type": resource_type_norm},
                now=now,
            )
            return AuthorizationEvaluationResponse(
                decision_id=decision_id,
                allowed=False,
                decision="DENY",
                decision_code=res_err,
                reason=reason,
            )

        # 6. Cache Consistency & Outbox Fencing Check (Section 11.9)
        gpv = await self.cache.get_global_policy_version(self.session)
        role_vector_hash = compute_role_vector_hash(subject.assigned_roles_versions)
        client_ip = req.client_ip or ipaddress.ip_address("127.0.0.1")
        ctx_hash = compute_context_hash(
            {
                "ip": str(client_ip),
                "amr": subject.session_assurance.assurance_level,
                "unit": str(resource_context.org_unit_id if resource_context else req.target_unit_id),
                "req_meta": req.client_metadata or {},
            }
        )
        cache_key = build_authz_cache_key(
            user_id=req.subject_id,
            uav=subject.authz_version,
            role_vector_hash=role_vector_hash,
            gpv=gpv,
            action=req.action,
            resource_id=req.resource_id,
            context_hash=ctx_hash,
        )

        # Retrieve matching active policies early to know critical flag & referenced attributes
        matching_policies = await self.policy_repo.get_active_policies_for_action_resource(
            req.action, resource_type_norm
        )
        any_critical_policy = is_critical_op or any(p.is_critical for p in matching_policies)

        cached_payload, used_fallback = await self.cache.get_cached_decision(
            session=self.session,
            user_id=req.subject_id,
            uav=subject.authz_version,
            role_versions=subject.assigned_roles_versions,
            gpv=gpv,
            cache_key=cache_key,
            is_critical=any_critical_policy,
        )
        if cached_payload is not None and req.missing_attributes_override is None:
            await self._record_audit(
                decision_id=decision_id,
                req=req,
                matched_policy_ids=cached_payload.get("matched_policy_ids", []),
                decision=cached_payload["decision"],
                decision_code=cached_payload["decision_code"],
                reason=cached_payload["reason"],
                evidence={"cache_hit": True, "uav": subject.authz_version, "gpv": gpv},
                now=now,
            )
            return AuthorizationEvaluationResponse(
                decision_id=decision_id,
                allowed=cached_payload["allowed"],
                decision=cached_payload["decision"],
                decision_code=cached_payload["decision_code"],
                reason=cached_payload["reason"],
                matched_policy_ids=cached_payload.get("matched_policy_ids", []),
                used_cache=True,
                used_db_fallback=False,
            )

        # 7. Default-Deny when zero active policies match (S43-03)
        if not matching_policies:
            reason = f"No active policy configured for action '{req.action}' on '{resource_type_norm}'"
            await self._record_audit(
                decision_id=decision_id,
                req=req,
                matched_policy_ids=[],
                decision="DENY",
                decision_code="DEFAULT_DENY",
                reason=reason,
                evidence={"uav": subject.authz_version, "gpv": gpv},
                now=now,
            )
            return AuthorizationEvaluationResponse(
                decision_id=decision_id,
                allowed=False,
                decision="DENY",
                decision_code="DEFAULT_DENY",
                reason=reason,
                used_cache=False,
                used_db_fallback=used_fallback,
            )

        # 8. Inspect referenced attributes to decide whether Contract 2 Ownership & Temporal Resolvers are needed
        referenced_attrs: set[str] = set()
        window_names: set[str] = set()
        for pol in matching_policies:
            referenced_attrs |= extract_referenced_attributes(pol.conditions)
            window_names |= extract_window_names(pol.conditions)

        needs_ownership = ("resource.is_owner" in referenced_attrs or "resource.owner_id" in referenced_attrs) and (
            req.resource_id is not None
        )
        ownership_fact: Optional[ResourceOwnershipFact] = None
        if needs_ownership and req.resource_id is not None:
            ownership_fact, own_err = await self.pip.resolve_resource_ownership(
                req.subject_id, resource_type_norm, req.resource_id
            )
            if own_err is not None:
                reason = f"Resource ownership resolution failed ({own_err})"
                await self._record_audit(
                    decision_id=decision_id,
                    req=req,
                    matched_policy_ids=[str(p.id) for p in matching_policies],
                    decision="DENY",
                    decision_code=own_err,
                    reason=reason,
                    evidence={"resource_type": resource_type_norm},
                    now=now,
                )
                return AuthorizationEvaluationResponse(
                    decision_id=decision_id,
                    allowed=False,
                    decision="DENY",
                    decision_code=own_err,
                    reason=reason,
                    matched_policy_ids=[str(p.id) for p in matching_policies],
                    used_cache=False,
                    used_db_fallback=True,
                )

        # 9. Resolve Temporal Windows & Environment
        temporal_windows, temp_err = await self.pip.resolve_temporal_windows(
            sorted(window_names), req.action, resource_type_norm, req.resource_id, now
        )
        if temp_err is not None:
            reason = f"Temporal window resolution failed ({temp_err})"
            await self._record_audit(
                decision_id=decision_id,
                req=req,
                matched_policy_ids=[str(p.id) for p in matching_policies],
                decision="DENY",
                decision_code=temp_err,
                reason=reason,
                evidence={"windows": sorted(window_names)},
                now=now,
            )
            return AuthorizationEvaluationResponse(
                decision_id=decision_id,
                allowed=False,
                decision="DENY",
                decision_code=temp_err,
                reason=reason,
                matched_policy_ids=[str(p.id) for p in matching_policies],
                used_cache=False,
                used_db_fallback=True,
            )

        env_bag, verified_campus_cidrs, unverified_cidrs = await self.pip.resolve_environment(
            client_ip=client_ip,
            session_assurance=subject.session_assurance,
            now_utc=now,
        )

        # 10. Organizational Scope Prerequisite Check (S43-02)
        target_unit_id = (
            resource_context.org_unit_id
            if (resource_context is not None and resource_context.org_unit_id is not None)
            else req.target_unit_id
        )
        effective_target_user_id = (
            req.target_user_id
            or (ownership_fact.owner_id if ownership_fact and ownership_fact.owner_id else None)
            or (req.resource_id if resource_type_norm == "USER_PROFILE" else None)
        )
        scope_check = await self.scope_service.is_authorized(
            user_id=req.subject_id,
            permission_code=req.action,
            target_unit_id=target_unit_id,
            target_user_id=effective_target_user_id,
        )

        # Distinguish OWNERSHIP_MISMATCH (when only PERSONAL scope applies and ownership failed) from SCOPE_MISMATCH
        only_personal_scope = (
            all(a.scope_type in ("PERSONAL", "SCOPE_SELF") for a in subject.active_assignments)
            and all(d.scope_type in ("PERSONAL", "SCOPE_SELF") for d in subject.active_delegations)
        )
        if not scope_check.allowed and not (only_personal_scope and ownership_fact is not None and not ownership_fact.is_owner):
            reason = f"Organizational scope boundary check failed: {scope_check.reason}"
            await self._record_audit(
                decision_id=decision_id,
                req=req,
                matched_policy_ids=[str(p.id) for p in matching_policies],
                decision="DENY",
                decision_code="SCOPE_MISMATCH",
                reason=reason,
                evidence={
                    "target_unit_id": str(target_unit_id) if target_unit_id else None,
                    "uav": subject.authz_version,
                },
                now=now,
            )
            return AuthorizationEvaluationResponse(
                decision_id=decision_id,
                allowed=False,
                decision="DENY",
                decision_code="SCOPE_MISMATCH",
                reason=reason,
                matched_policy_ids=[str(p.id) for p in matching_policies],
                used_cache=False,
                used_db_fallback=used_fallback,
            )

        # 11. Assemble Authoritative Attribute Bag & Evaluate Policies (Deny-Overrides + Default-Deny)
        attribute_bag = self.pip.build_attribute_bag(
            subject=subject,
            action_code=req.action,
            action_domain=action_domain,
            action_risk_level=action_risk_level,
            resource_type=resource_type_norm,
            resource_id=req.resource_id,
            resource_context=resource_context,
            ownership_fact=ownership_fact,
            env_bag=env_bag,
            missing_attributes=req.missing_attributes_override,
        )

        permit_ids: List[str] = []
        matched_ids = [str(p.id) for p in matching_policies]
        all_failed_attrs: List[str] = []

        for pol in matching_policies:
            eval_res = ConditionEvaluatorV1.evaluate_policy(
                dsl_version=pol.dsl_version,
                effect=pol.effect,
                raw_conditions=pol.conditions,
                attribute_bag=attribute_bag,
                temporal_windows=temporal_windows,
                verified_campus_cidrs=verified_campus_cidrs,
                unverified_cidrs=unverified_cidrs,
            )
            all_failed_attrs.extend(eval_res.failed_attributes)

            if eval_res.outcome == PolicyOutcome.DENY:
                reason = f"Explicit DENY policy '{pol.code}' matched"
                await self._record_audit(
                    decision_id=decision_id,
                    req=req,
                    matched_policy_ids=matched_ids,
                    decision="DENY",
                    decision_code="DENY_OVERRIDE",
                    reason=reason,
                    evidence={"denying_policy": pol.code, "is_campus": env_bag["environment.is_campus"]},
                    now=now,
                )
                return AuthorizationEvaluationResponse(
                    decision_id=decision_id,
                    allowed=False,
                    decision="DENY",
                    decision_code="DENY_OVERRIDE",
                    reason=reason,
                    matched_policy_ids=matched_ids,
                    used_cache=False,
                    used_db_fallback=used_fallback,
                )

            if eval_res.outcome == PolicyOutcome.INDETERMINATE:
                code = eval_res.reason_code or "EVALUATION_INDETERMINATE"
                reason = f"Policy '{pol.code}' evaluated to INDETERMINATE ({code}); fail-secure DENY"
                await self._record_audit(
                    decision_id=decision_id,
                    req=req,
                    matched_policy_ids=matched_ids,
                    decision="DENY",
                    decision_code=code,
                    reason=reason,
                    evidence={"indeterminate_policy": pol.code, "failed_attributes": eval_res.failed_attributes},
                    now=now,
                )
                return AuthorizationEvaluationResponse(
                    decision_id=decision_id,
                    allowed=False,
                    decision="DENY",
                    decision_code=code,
                    reason=reason,
                    matched_policy_ids=matched_ids,
                    used_cache=False,
                    used_db_fallback=used_fallback,
                )

            if eval_res.outcome == PolicyOutcome.PERMIT:
                permit_ids.append(str(pol.id))

        # 12. Combining Result: Require >= 1 PERMIT
        if not permit_ids:
            # Determine specific informative internal decision_code
            denial_code = self._classify_non_permit_reason(all_failed_attrs, ownership_fact)
            reason = f"No matching PERMIT policy satisfied ({denial_code})"
            evidence = {
                "failed_attributes": sorted(set(all_failed_attrs)),
                "is_campus": env_bag["environment.is_campus"],
                "assurance_level": subject.session_assurance.assurance_level,
                "stripped_claims": stripped_keys,
                **(req.client_metadata or {}),
            }
            await self._record_audit(
                decision_id=decision_id,
                req=req,
                matched_policy_ids=matched_ids,
                decision="DENY",
                decision_code=denial_code,
                reason=reason,
                evidence=evidence,
                now=now,
            )
            return AuthorizationEvaluationResponse(
                decision_id=decision_id,
                allowed=False,
                decision="DENY",
                decision_code=denial_code,
                reason=reason,
                matched_policy_ids=matched_ids,
                used_cache=False,
                used_db_fallback=used_fallback,
            )

        # Final safeguard: confirm scope_check passed
        if not scope_check.allowed:
            reason = f"Organizational scope boundary check failed: {scope_check.reason}"
            await self._record_audit(
                decision_id=decision_id,
                req=req,
                matched_policy_ids=matched_ids,
                decision="DENY",
                decision_code="SCOPE_MISMATCH",
                reason=reason,
                evidence={"target_unit_id": str(target_unit_id) if target_unit_id else None},
                now=now,
            )
            return AuthorizationEvaluationResponse(
                decision_id=decision_id,
                allowed=False,
                decision="DENY",
                decision_code="SCOPE_MISMATCH",
                reason=reason,
                matched_policy_ids=matched_ids,
                used_cache=False,
                used_db_fallback=used_fallback,
            )

        # 13. ALLOW! Cache decision (if non-critical) & record audit
        reason = f"Permitted by {len(permit_ids)} active ABAC policy/policies and verified scope"
        result_payload = {
            "allowed": True,
            "decision": "ALLOW",
            "decision_code": "PERMITTED",
            "reason": reason,
            "matched_policy_ids": permit_ids,
        }
        await self.cache.set_cached_decision(
            user_id=req.subject_id,
            uav=subject.authz_version,
            gpv=gpv,
            cache_key=cache_key,
            payload=result_payload,
            is_critical=any_critical_policy,
        )
        await self._record_audit(
            decision_id=decision_id,
            req=req,
            matched_policy_ids=permit_ids,
            decision="ALLOW",
            decision_code="PERMITTED",
            reason=reason,
            evidence={
                "effective_scope": scope_check.effective_scope,
                "is_campus": env_bag["environment.is_campus"],
                "assurance_level": subject.session_assurance.assurance_level,
                "uav": subject.authz_version,
                "gpv": gpv,
                **(req.client_metadata or {}),
            },
            now=now,
        )
        return AuthorizationEvaluationResponse(
            decision_id=decision_id,
            allowed=True,
            decision="ALLOW",
            decision_code="PERMITTED",
            reason=reason,
            matched_policy_ids=permit_ids,
            used_cache=False,
            used_db_fallback=used_fallback,
        )

    @staticmethod
    def _classify_non_permit_reason(
        failed_attrs: List[str],
        ownership_fact: Optional[ResourceOwnershipFact],
    ) -> str:
        failed_set = set(failed_attrs)
        if ownership_fact is not None and not ownership_fact.is_owner and (
            "resource.is_owner" in failed_set or "resource.owner_id" in failed_set
        ):
            return "OWNERSHIP_MISMATCH"
        if "environment.system_time" in failed_set:
            return "TEMPORAL_WINDOW_EXPIRED"
        if failed_set & {
            "environment.client_ip",
            "environment.is_campus",
            "environment.session_mfa",
            "subject.mfa_freshness_seconds",
            "subject.assurance_level",
        }:
            return "ENVIRONMENT_RESTRICTED"
        if failed_set & {"resource.is_owner", "resource.owner_id"}:
            return "OWNERSHIP_MISMATCH"
        return "NO_APPLICABLE_PERMIT"
