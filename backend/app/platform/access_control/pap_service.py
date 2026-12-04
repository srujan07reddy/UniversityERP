import ipaddress
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from fastapi import status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictException, NotFoundException
from app.platform.access_control.cache import AuthzCacheManager
from app.platform.access_control.dsl import PolicyDSLSchema, compute_canonical_content_hash
from app.platform.access_control.events import AccessControlAuditEvent
from app.platform.access_control.exceptions import (
    AccessControlException,
    NetworkZoneNotFoundError,
    OptimisticLockException,
    PolicyNotFoundError,
    PolicySoDViolationError,
    PolicyValidationError,
    UnapprovedContentHashError,
)
from app.platform.access_control.models import (
    AccessControlOutbox,
    NetworkZone,
    Policy,
    PolicyVersionHistory,
)
from app.platform.access_control.repositories import (
    NetworkZoneRepository,
    PolicyRepository,
    PolicyVersionHistoryRepository,
)
from app.platform.access_control.schemas import (
    NetworkZoneCreate,
    NetworkZoneResponse,
    PolicyActivateRequest,
    PolicyApproveRequest,
    PolicyCreate,
    PolicyDeactivateRequest,
    PolicyResponse,
    PolicyRollbackRequest,
    PolicyUpdate,
    PolicyVersionHistoryResponse,
)
from app.platform.identity.models import User


class PolicyAdministrationService:
    """
    Policy Administration Point (PAP) enforcing:
    - Strict Pydantic Policy DSL & Attribute Registry validation
    - Optimistic Concurrency Control (OCC)
    - Canonical SHA-256 content hashing bound to approval provenance
    - Multi-party Separation of Duties (Author != Approver, Editor != Approver, Author/Editor != Activator)
    - Transactional outbox + global policy version (gpv) fencing
    """

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.policy_repo = PolicyRepository(session)
        self.history_repo = PolicyVersionHistoryRepository(session)

    @staticmethod
    def _validate_dsl(dsl_version: str, raw_conditions: Dict[str, Any]) -> Dict[str, Any]:
        payload = dict(raw_conditions)
        payload.setdefault("dsl_version", dsl_version)
        try:
            validated = PolicyDSLSchema.model_validate(payload)
        except Exception as exc:
            raise PolicyValidationError(f"Policy DSL validation failed: {exc}") from exc
        return validated.model_dump(mode="json")

    async def _append_history(
        self,
        policy: Policy,
        *,
        change_type: str,
        actor_id: uuid.UUID,
        reason: str,
        approval_evidence: Optional[Dict[str, Any]] = None,
    ) -> None:
        entry = PolicyVersionHistory(
            policy_id=policy.id,
            version=policy.version,
            code=policy.code,
            name=policy.name,
            description=policy.description,
            target_action=policy.target_action,
            target_resource_type=policy.target_resource_type,
            effect=policy.effect,
            dsl_version=policy.dsl_version,
            conditions=policy.conditions,
            content_hash=policy.content_hash,
            status=policy.status,
            is_critical=policy.is_critical,
            change_type=change_type,
            changed_by_id=actor_id,
            changed_at=datetime.now(timezone.utc),
            change_reason=reason,
            approval_evidence=approval_evidence,
        )
        await self.history_repo.create(entry)

    async def _bump_gpv_and_outbox(self, policy: Policy, event_type: str) -> int:
        new_gpv = await AuthzCacheManager.bump_global_policy_version(self.session)
        self.session.add(
            AccessControlOutbox(
                event_type=event_type,
                aggregate_type="POLICY",
                aggregate_id=policy.id,
                authoritative_version=new_gpv,
                payload={"policy_code": policy.code, "policy_version": policy.version},
            )
        )
        await self.session.flush()
        return new_gpv

    async def create_policy(self, data: PolicyCreate, actor_id: uuid.UUID) -> PolicyResponse:
        actor = await self.session.get(User, actor_id)
        if not actor:
            raise NotFoundException(f"Actor user '{actor_id}' not found")

        existing = await self.policy_repo.get_by_code(data.code)
        if existing:
            raise ConflictException(f"Policy with code '{data.code}' already exists")

        normalized_conditions = self._validate_dsl(data.dsl_version, data.conditions)
        content_hash = compute_canonical_content_hash(normalized_conditions)

        policy = Policy(
            code=data.code,
            name=data.name,
            description=data.description,
            target_action=data.target_action,
            target_resource_type=data.target_resource_type.upper(),
            effect=data.effect,
            dsl_version=data.dsl_version,
            conditions=normalized_conditions,
            content_hash=content_hash,
            status="DRAFT",
            is_critical=data.is_critical,
            version=1,
            created_by_id=actor_id,
            updated_by_id=actor_id,
        )
        created = await self.policy_repo.create(policy)
        await self._append_history(
            created,
            change_type="CREATED",
            actor_id=actor_id,
            reason="Initial policy creation in DRAFT status",
        )
        return PolicyResponse.model_validate(created)

    async def get_policy(self, policy_id: uuid.UUID) -> PolicyResponse:
        policy = await self.policy_repo.get_by_id(policy_id)
        if not policy:
            raise PolicyNotFoundError(f"Policy '{policy_id}' not found")
        return PolicyResponse.model_validate(policy)

    async def list_policies(
        self,
        *,
        status_filter: Optional[str] = None,
        target_action: Optional[str] = None,
        target_resource_type: Optional[str] = None,
        skip: int = 0,
        limit: int = 100,
    ) -> List[PolicyResponse]:
        policies = await self.policy_repo.list_policies(
            status=status_filter,
            target_action=target_action,
            target_resource_type=target_resource_type.upper() if target_resource_type else None,
            skip=skip,
            limit=limit,
        )
        return [PolicyResponse.model_validate(p) for p in policies]

    async def update_policy(
        self,
        policy_id: uuid.UUID,
        data: PolicyUpdate,
        actor_id: uuid.UUID,
    ) -> PolicyResponse:
        policy = await self.policy_repo.get_by_id(policy_id)
        if not policy:
            raise PolicyNotFoundError(f"Policy '{policy_id}' not found")

        if policy.version != data.current_version:
            raise OptimisticLockException(
                f"Policy version conflict: expected version {data.current_version}, actual is {policy.version}"
            )

        was_active = policy.status == "ACTIVE"
        new_dsl_version = data.dsl_version or policy.dsl_version
        if data.conditions is not None:
            normalized_conditions = self._validate_dsl(new_dsl_version, data.conditions)
        else:
            normalized_conditions = self._validate_dsl(new_dsl_version, policy.conditions)

        new_hash = compute_canonical_content_hash(normalized_conditions)

        if data.name is not None:
            policy.name = data.name
        if data.description is not None:
            policy.description = data.description
        if data.effect is not None:
            policy.effect = data.effect
        if data.is_critical is not None:
            policy.is_critical = data.is_critical

        policy.dsl_version = new_dsl_version
        policy.conditions = normalized_conditions
        policy.content_hash = new_hash
        policy.version += 1
        policy.updated_by_id = actor_id

        # Invalidate prior approval provenance whenever policy is modified (S43-34 / S43-41)
        policy.status = "DRAFT"
        policy.approved_by_id = None
        policy.approved_version = None
        policy.approved_content_hash = None
        policy.approval_evidence = None
        policy.activated_by_id = None
        policy.activated_at = None

        updated = await self.policy_repo.update(policy)
        await self._append_history(
            updated,
            change_type="UPDATED",
            actor_id=actor_id,
            reason=data.change_reason,
        )
        if was_active:
            await self._bump_gpv_and_outbox(updated, "POLICY_UPDATED_INACTIVATED")

        return PolicyResponse.model_validate(updated)

    async def approve_policy(
        self,
        policy_id: uuid.UUID,
        data: PolicyApproveRequest,
        actor_id: uuid.UUID,
    ) -> PolicyResponse:
        policy = await self.policy_repo.get_by_id(policy_id)
        if not policy:
            raise PolicyNotFoundError(f"Policy '{policy_id}' not found")

        # Multi-party SoD Invariant (Section 11.8.1 / S43-40): Author Independence
        if actor_id == policy.created_by_id:
            AccessControlAuditEvent.sod_violation_blocked(
                actor_id, policy.id, "APPROVE_POLICY", "Original author cannot approve their own policy"
            )
            raise PolicySoDViolationError(
                "Separation of Duties violation: the original policy author can never approve this policy.",
                code="SOD_AUTHOR_INDEPENDENCE_VIOLATION",
            )

        # Editor Independence
        if actor_id == policy.updated_by_id:
            AccessControlAuditEvent.sod_violation_blocked(
                actor_id, policy.id, "APPROVE_POLICY", "Last editor cannot approve their own edits"
            )
            raise PolicySoDViolationError(
                "Separation of Duties violation: the administrator who last modified the policy cannot approve it.",
                code="SOD_VIOLATION",
            )

        if policy.status not in ("DRAFT", "PENDING_APPROVAL"):
            raise AccessControlException(
                f"Policy '{policy.code}' cannot be approved in status '{policy.status}'",
                code="INVALID_POLICY_STATE",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        evidence = {
            "approval_notes": data.approval_notes,
            "ticket_reference": data.ticket_reference,
            "approved_version": policy.version,
            "approved_content_hash": policy.content_hash,
            "approved_at": datetime.now(timezone.utc).isoformat(),
        }
        policy.approved_by_id = actor_id
        policy.approved_version = policy.version
        policy.approved_content_hash = policy.content_hash
        policy.approval_evidence = evidence
        policy.status = "APPROVED"

        updated = await self.policy_repo.update(policy)
        await self._append_history(
            updated,
            change_type="APPROVED",
            actor_id=actor_id,
            reason=data.approval_notes,
            approval_evidence=evidence,
        )
        return PolicyResponse.model_validate(updated)

    async def activate_policy(
        self,
        policy_id: uuid.UUID,
        data: PolicyActivateRequest,
        actor_id: uuid.UUID,
    ) -> PolicyResponse:
        policy = await self.policy_repo.get_by_id(policy_id)
        if not policy:
            raise PolicyNotFoundError(f"Policy '{policy_id}' not found")

        # Activator Independence (Section 11.8.1 / S43-19 / S43-40)
        if actor_id == policy.created_by_id:
            AccessControlAuditEvent.sod_violation_blocked(
                actor_id, policy.id, "ACTIVATE_POLICY", "Original author cannot activate policy"
            )
            raise PolicySoDViolationError(
                "Separation of Duties violation: original policy author cannot activate this policy.",
                code="SOD_AUTHOR_INDEPENDENCE_VIOLATION",
            )
        if actor_id == policy.updated_by_id:
            AccessControlAuditEvent.sod_violation_blocked(
                actor_id, policy.id, "ACTIVATE_POLICY", "Last editor cannot activate policy"
            )
            raise PolicySoDViolationError(
                "Separation of Duties violation: last editor cannot activate this policy.",
                code="SOD_VIOLATION",
            )

        # Cryptographic Version & Content Hash Binding (S43-34 / S43-41)
        if (
            policy.status != "APPROVED"
            or policy.approved_by_id is None
            or policy.approved_version != policy.version
            or policy.approved_content_hash != policy.content_hash
        ):
            raise UnapprovedContentHashError(
                "Policy cannot be activated because current version and content hash have not been approved."
            )

        policy.status = "ACTIVE"
        policy.activated_by_id = actor_id
        policy.activated_at = datetime.now(timezone.utc)

        updated = await self.policy_repo.update(policy)
        await self._append_history(
            updated,
            change_type="ACTIVATED",
            actor_id=actor_id,
            reason=data.activation_reason,
            approval_evidence=policy.approval_evidence,
        )
        await self._bump_gpv_and_outbox(updated, "POLICY_ACTIVATED")
        return PolicyResponse.model_validate(updated)

    async def deactivate_policy(
        self,
        policy_id: uuid.UUID,
        data: PolicyDeactivateRequest,
        actor_id: uuid.UUID,
    ) -> PolicyResponse:
        policy = await self.policy_repo.get_by_id(policy_id)
        if not policy:
            raise PolicyNotFoundError(f"Policy '{policy_id}' not found")

        was_active = policy.status == "ACTIVE"
        policy.status = "DEPRECATED"
        updated = await self.policy_repo.update(policy)
        await self._append_history(
            updated,
            change_type="DEACTIVATED",
            actor_id=actor_id,
            reason=data.deactivation_reason,
        )
        if was_active:
            await self._bump_gpv_and_outbox(updated, "POLICY_DEACTIVATED")
        return PolicyResponse.model_validate(updated)

    async def rollback_policy(
        self,
        policy_id: uuid.UUID,
        data: PolicyRollbackRequest,
        actor_id: uuid.UUID,
    ) -> PolicyResponse:
        policy = await self.policy_repo.get_by_id(policy_id)
        if not policy:
            raise PolicyNotFoundError(f"Policy '{policy_id}' not found")

        target_hist = await self.history_repo.get_version(policy_id, data.target_version)
        if not target_hist:
            raise NotFoundException(f"Policy version {data.target_version} not found in history")

        was_active = policy.status == "ACTIVE"
        policy.conditions = target_hist.conditions
        policy.dsl_version = target_hist.dsl_version
        policy.effect = target_hist.effect
        policy.is_critical = target_hist.is_critical
        policy.content_hash = compute_canonical_content_hash(target_hist.conditions)
        policy.version += 1
        policy.updated_by_id = actor_id
        policy.status = "DRAFT"
        policy.approved_by_id = None
        policy.approved_version = None
        policy.approved_content_hash = None
        policy.approval_evidence = None
        policy.activated_by_id = None
        policy.activated_at = None

        updated = await self.policy_repo.update(policy)
        await self._append_history(
            updated,
            change_type="ROLLED_BACK",
            actor_id=actor_id,
            reason=f"Rolled back to version {data.target_version}: {data.rollback_reason}",
        )
        if was_active:
            await self._bump_gpv_and_outbox(updated, "POLICY_ROLLED_BACK")
        return PolicyResponse.model_validate(updated)

    async def get_policy_history(self, policy_id: uuid.UUID) -> List[PolicyVersionHistoryResponse]:
        policy = await self.policy_repo.get_by_id(policy_id)
        if not policy:
            raise PolicyNotFoundError(f"Policy '{policy_id}' not found")
        entries = await self.history_repo.list_by_policy_id(policy_id)
        return [PolicyVersionHistoryResponse.model_validate(e) for e in entries]


class NetworkZoneService:
    """Manages verified campus network zones (Section 11.10.1 / S43-43)."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.zone_repo = NetworkZoneRepository(session)

    async def create_zone(self, data: NetworkZoneCreate) -> NetworkZoneResponse:
        existing = await self.zone_repo.get_by_code(data.zone_code)
        if existing:
            raise ConflictException(f"Network zone '{data.zone_code}' already exists")

        for cidr in data.cidr_blocks:
            try:
                ipaddress.ip_network(cidr, strict=False)
            except ValueError as exc:
                raise PolicyValidationError(f"Invalid CIDR block '{cidr}': {exc}") from exc

        zone = NetworkZone(
            zone_code=data.zone_code,
            name=data.name,
            description=data.description,
            cidr_blocks=data.cidr_blocks,
            is_campus=data.is_campus,
            verification_status=data.verification_status,
        )
        created = await self.zone_repo.create(zone)
        return NetworkZoneResponse.model_validate(created)

    async def verify_zone(self, zone_id: uuid.UUID, actor_id: uuid.UUID) -> NetworkZoneResponse:
        zone = await self.zone_repo.get_by_id(zone_id)
        if not zone:
            raise NetworkZoneNotFoundError(f"Network zone '{zone_id}' not found")

        zone.verification_status = "VERIFIED"
        zone.approved_by_id = actor_id
        zone.effective_date = datetime.now(timezone.utc)
        updated = await self.zone_repo.update(zone)
        return NetworkZoneResponse.model_validate(updated)

    async def list_zones(self, verification_status: Optional[str] = None) -> List[NetworkZoneResponse]:
        zones = await self.zone_repo.list_zones(verification_status=verification_status)
        return [NetworkZoneResponse.model_validate(z) for z in zones]
