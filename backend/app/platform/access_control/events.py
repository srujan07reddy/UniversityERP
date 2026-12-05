import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field
from app.core.logging import logger


# Sensitive keys strictly redacted from forensic audit evidence (Section 11.11.2 / S43-24)
PROHIBITED_AUDIT_KEYS = frozenset({
    "password",
    "password_hash",
    "token",
    "access_token",
    "refresh_token",
    "bearer",
    "authorization",
    "secret",
    "counseling_notes",
    "counselling_notes",
    "medical_history",
    "psychiatric_notes",
    "disciplinary_records",
    "bank_account",
    "account_number",
    "question_paper",
    "raw_body",
    "aadhaar",
    "aadhaar_number",
    "pan",
    "pan_number",
    "ssn",
    "salary_breakdown",
    "grades_detail",
    "marks_detail",
})


def redact_audit_evidence(evidence: Dict[str, Any]) -> Dict[str, Any]:
    """Recursively strips or masks prohibited sensitive/PII keys from audit payloads."""
    if not isinstance(evidence, dict):
        return {}
    cleaned: Dict[str, Any] = {}
    for k, v in evidence.items():
        if str(k).lower() in PROHIBITED_AUDIT_KEYS:
            cleaned[k] = "[REDACTED]"
        elif isinstance(v, dict):
            cleaned[k] = redact_audit_evidence(v)
        elif isinstance(v, list):
            cleaned[k] = [redact_audit_evidence(i) if isinstance(i, dict) else i for i in v]
        else:
            cleaned[k] = v
    return cleaned


class AuthorizationAuditPayload(BaseModel):
    decision_id: uuid.UUID = Field(default_factory=uuid.uuid4)
    subject_id: Optional[uuid.UUID] = None
    action: str
    resource_type: str
    resource_id: Optional[uuid.UUID] = None
    matched_policy_ids: List[str] = Field(default_factory=list)
    decision: str
    decision_code: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    correlation_id: str
    reason: str
    redacted_evidence: Dict[str, Any] = Field(default_factory=dict)


class AccessControlAuditEvent:
    """
    Standardized audit event dispatcher for access control and authorization modifications.
    """

    @staticmethod
    def role_created(role_id: uuid.UUID, code: str, name: str, actor_id: Optional[uuid.UUID], permissions: List[str]):
        logger.info(
            f"AUDIT_EVENT: Role created - {code} ({role_id}) with {len(permissions)} permissions by actor {actor_id}",
            extra={
                "event_type": "ROLE_CREATED",
                "role_id": str(role_id),
                "role_code": code,
                "actor_id": str(actor_id) if actor_id else None,
                "permissions_count": len(permissions),
                "timestamp": datetime.now(timezone.utc).isoformat(),
            },
        )

    @staticmethod
    def role_updated(role_id: uuid.UUID, code: str, version: int, actor_id: Optional[uuid.UUID], reason: str):
        logger.info(
            f"AUDIT_EVENT: Role updated - {code} ({role_id}) to version {version} by actor {actor_id}. Reason: {reason}",
            extra={
                "event_type": "ROLE_UPDATED",
                "role_id": str(role_id),
                "role_code": code,
                "version": version,
                "actor_id": str(actor_id) if actor_id else None,
                "reason": reason,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            },
        )

    @staticmethod
    def role_permissions_updated(role_id: uuid.UUID, code: str, version: int, actor_id: Optional[uuid.UUID], permissions: List[str], reason: str):
        logger.info(
            f"AUDIT_EVENT: Role permissions modified - {code} ({role_id}) to version {version} with {len(permissions)} permissions by actor {actor_id}",
            extra={
                "event_type": "ROLE_PERMISSIONS_MODIFIED",
                "role_id": str(role_id),
                "role_code": code,
                "version": version,
                "actor_id": str(actor_id) if actor_id else None,
                "permissions_count": len(permissions),
                "reason": reason,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            },
        )

    @staticmethod
    def role_deleted(role_id: uuid.UUID, code: str, actor_id: Optional[uuid.UUID]):
        logger.warning(
            f"AUDIT_EVENT: Role deleted - {code} ({role_id}) by actor {actor_id}",
            extra={
                "event_type": "ROLE_DELETED",
                "role_id": str(role_id),
                "role_code": code,
                "actor_id": str(actor_id) if actor_id else None,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            },
        )

    @staticmethod
    def self_escalation_blocked(actor_id: uuid.UUID, target_role_id: Optional[uuid.UUID], operation: str):
        logger.warning(
            f"SECURITY_ALERT: Self-privilege escalation attempt blocked! Actor {actor_id} attempted {operation} on role {target_role_id}",
            extra={
                "event_type": "SELF_PRIVILEGE_ESCALATION_BLOCKED",
                "actor_id": str(actor_id),
                "target_role_id": str(target_role_id) if target_role_id else None,
                "operation": operation,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            },
        )

    @staticmethod
    def assignment_created(
        assignment_id: uuid.UUID,
        user_id: uuid.UUID,
        role_code: str,
        scope_type: str,
        scope_unit_id: Optional[uuid.UUID],
        actor_id: Optional[uuid.UUID],
    ):
        logger.info(
            f"AUDIT_EVENT: Role assigned - user {user_id} granted role {role_code} with scope {scope_type}:{scope_unit_id} by actor {actor_id}",
            extra={
                "event_type": "ROLE_ASSIGNMENT_CREATED",
                "assignment_id": str(assignment_id),
                "user_id": str(user_id),
                "role_code": role_code,
                "scope_type": scope_type,
                "scope_unit_id": str(scope_unit_id) if scope_unit_id else None,
                "actor_id": str(actor_id) if actor_id else None,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            },
        )

    @staticmethod
    def assignment_revoked(
        assignment_id: uuid.UUID,
        user_id: uuid.UUID,
        role_code: str,
        reason: str,
        actor_id: Optional[uuid.UUID],
    ):
        logger.warning(
            f"AUDIT_EVENT: Role assignment revoked - assignment {assignment_id} for user {user_id} (role {role_code}) by actor {actor_id}. Reason: {reason}",
            extra={
                "event_type": "ROLE_ASSIGNMENT_REVOKED",
                "assignment_id": str(assignment_id),
                "user_id": str(user_id),
                "role_code": role_code,
                "reason": reason,
                "actor_id": str(actor_id) if actor_id else None,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            },
        )

    @staticmethod
    def scope_access_evaluated(
        user_id: uuid.UUID,
        permission_code: str,
        target_unit_id: Optional[uuid.UUID],
        allowed: bool,
        reason: str,
    ):
        logger.info(
            f"AUDIT_EVENT: Scope access evaluated - user {user_id}, permission {permission_code}, target {target_unit_id} -> {'ALLOW' if allowed else 'DENY'}. ({reason})",
            extra={
                "event_type": "SCOPE_ACCESS_EVALUATED",
                "user_id": str(user_id),
                "permission_code": permission_code,
                "target_unit_id": str(target_unit_id) if target_unit_id else None,
                "allowed": allowed,
                "reason": reason,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            },
        )

    @staticmethod
    def policy_evaluated(payload: AuthorizationAuditPayload) -> None:
        log_fn = logger.info if payload.decision == "ALLOW" else logger.warning
        log_fn(
            f"AUDIT_EVENT: PDP {payload.decision} ({payload.decision_code}) - "
            f"subject={payload.subject_id} action={payload.action} resource={payload.resource_type}:{payload.resource_id}",
            extra={
                "event_type": "PDP_POLICY_EVALUATED",
                "decision_id": str(payload.decision_id),
                "subject_id": str(payload.subject_id) if payload.subject_id else None,
                "action": payload.action,
                "resource_type": payload.resource_type,
                "resource_id": str(payload.resource_id) if payload.resource_id else None,
                "decision": payload.decision,
                "decision_code": payload.decision_code,
                "correlation_id": payload.correlation_id,
                "redacted_evidence": redact_audit_evidence(payload.redacted_evidence),
                "timestamp": payload.timestamp.isoformat(),
            },
        )

    @staticmethod
    def sod_violation_blocked(actor_id: uuid.UUID, policy_id: uuid.UUID, operation: str, reason: str) -> None:
        logger.warning(
            f"SECURITY_ALERT: Policy SoD violation blocked! Actor {actor_id} attempted {operation} on policy {policy_id}: {reason}",
            extra={
                "event_type": "POLICY_SOD_VIOLATION_BLOCKED",
                "actor_id": str(actor_id),
                "policy_id": str(policy_id),
                "operation": operation,
                "reason": reason,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            },
        )

    @staticmethod
    def sod_conflict_detected(user_id: uuid.UUID, conflicts: List[str], context: str) -> None:
        logger.warning(
            f"SECURITY_ALERT: Separation of Duties conflict for user {user_id} ({context}): {conflicts}",
            extra={
                "event_type": "SOD_CONFLICT_DETECTED",
                "user_id": str(user_id),
                "conflicts": conflicts,
                "context": context,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            },
        )

    @staticmethod
    def sod_conflict_overridden(
        actor_id: uuid.UUID,
        user_id: uuid.UUID,
        role_code: str,
        scope_type: str,
        scope_unit_id: Optional[uuid.UUID],
        conflicts: List[str],
        reason: str,
    ) -> None:
        logger.warning(
            f"SECURITY_ALERT: Administrator {actor_id} overrode a SoD conflict for user {user_id} "
            f"while assigning {role_code}. Reason: {reason}",
            extra={
                "event_type": "SOD_CONFLICT_OVERRIDDEN",
                "actor_id": str(actor_id),
                "user_id": str(user_id),
                "role_code": role_code,
                "scope_type": scope_type,
                "scope_unit_id": str(scope_unit_id) if scope_unit_id else None,
                "conflicts": conflicts,
                "reason": reason,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            },
        )

    @staticmethod
    def delegation_created(
        delegation_id: uuid.UUID,
        delegator_id: uuid.UUID,
        delegatee_id: uuid.UUID,
        permissions: List[str],
        scope_type: str,
        scope_unit_id: Optional[uuid.UUID],
    ) -> None:
        logger.info(
            f"AUDIT_EVENT: Delegation created ({delegation_id}) from {delegator_id} to {delegatee_id} "
            f"for {len(permissions)} permissions ({scope_type}:{scope_unit_id})",
            extra={
                "event_type": "DELEGATION_CREATED",
                "delegation_id": str(delegation_id),
                "delegator_id": str(delegator_id),
                "delegatee_id": str(delegatee_id),
                "permissions_count": len(permissions),
                "scope_type": scope_type,
                "scope_unit_id": str(scope_unit_id) if scope_unit_id else None,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            },
        )

    @staticmethod
    def delegation_revoked(
        delegation_id: uuid.UUID,
        delegatee_id: uuid.UUID,
        actor_id: uuid.UUID,
        reason: str,
    ) -> None:
        logger.warning(
            f"AUDIT_EVENT: Delegation revoked ({delegation_id}) for delegatee {delegatee_id} by {actor_id}: {reason}",
            extra={
                "event_type": "DELEGATION_REVOKED",
                "delegation_id": str(delegation_id),
                "delegatee_id": str(delegatee_id),
                "actor_id": str(actor_id),
                "reason": reason,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            },
        )
