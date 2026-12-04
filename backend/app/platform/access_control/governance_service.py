import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from fastapi import status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictException, NotFoundException
from app.platform.access_control.exceptions import (
    AccessControlException,
    InvalidScopeError,
    SelfPrivilegeEscalationError,
)
from app.platform.access_control.models import (
    AccessCertificationCampaign,
    AccessCertificationItem,
    AccessControlAuditEventRecord,
    UserRoleAssignment,
)
from app.platform.access_control.schemas import (
    AuditChainVerificationResponse,
    CertificationCampaignCreate,
    CertificationCampaignResponse,
    CertificationDecisionRequest,
    CertificationItemResponse,
)
from app.platform.access_control.scope_filter import _expand_academic_descendants
from app.platform.access_control.services import RoleAssignmentService
from app.platform.identity.models import User
from app.platform.organization.models import OrganizationalUnit


# ==============================================================================
# Tamper-Evident Audit Hash-Chain Helper & Verifier
# ==============================================================================

def compute_audit_event_hash(
    *,
    prev_event_hash: str,
    decision_id: uuid.UUID,
    subject_id: Optional[uuid.UUID],
    action: str,
    resource_type: str,
    resource_id: Optional[uuid.UUID],
    decision: str,
    decision_code: str,
    correlation_id: str,
    occurred_at: datetime,
    redacted_evidence: Optional[Dict[str, Any]],
) -> str:
    ts = occurred_at.astimezone(timezone.utc).isoformat() if occurred_at.tzinfo else occurred_at.replace(tzinfo=timezone.utc).isoformat()
    ev_json = json.dumps(redacted_evidence or {}, sort_keys=True, separators=(",", ":"), default=str)
    parts = [
        prev_event_hash,
        str(decision_id),
        str(subject_id) if subject_id else "",
        action,
        resource_type,
        str(resource_id) if resource_id else "",
        decision,
        decision_code,
        correlation_id,
        ts,
        ev_json,
    ]
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()


class AuditVerificationService:
    """
    Verifies cryptographic hash-chain integrity across immutable access_control_audit_events.
    """

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def verify_audit_chain(self) -> AuditChainVerificationResponse:
        stmt = (
            select(AccessControlAuditEventRecord)
            .where(AccessControlAuditEventRecord.event_hash.is_not(None))
            .order_by(AccessControlAuditEventRecord.created_at.asc(), AccessControlAuditEventRecord.id.asc())
        )
        records = list((await self.session.execute(stmt)).scalars().all())
        if not records:
            return AuditChainVerificationResponse(
                total_checked=0,
                verified_count=0,
                chain_intact=True,
                broken_decision_ids=[],
            )

        expected_prev = "GENESIS"
        verified = 0
        broken: List[uuid.UUID] = []

        for rec in records:
            computed = compute_audit_event_hash(
                prev_event_hash=rec.prev_event_hash or "GENESIS",
                decision_id=rec.decision_id,
                subject_id=rec.subject_id,
                action=rec.action,
                resource_type=rec.resource_type,
                resource_id=rec.resource_id,
                decision=rec.decision,
                decision_code=rec.decision_code,
                correlation_id=rec.correlation_id,
                occurred_at=rec.occurred_at,
                redacted_evidence=rec.redacted_evidence,
            )
            if rec.prev_event_hash != expected_prev or rec.event_hash != computed:
                broken.append(rec.decision_id)
            else:
                verified += 1
            expected_prev = rec.event_hash or expected_prev

        return AuditChainVerificationResponse(
            total_checked=len(records),
            verified_count=verified,
            chain_intact=(len(broken) == 0),
            broken_decision_ids=broken,
        )


# ==============================================================================
# Periodic Access Certification Service (Stage 4.6)
# ==============================================================================

class AccessCertificationService:
    """
    Manages periodic access certification campaigns, snapshotting active UserRoleAssignments,
    enforcing anti-self-certification, and automatically revoking uncertified assignments.
    """

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.assignment_service = RoleAssignmentService(session)

    @staticmethod
    def _to_campaign_response(campaign: AccessCertificationCampaign) -> CertificationCampaignResponse:
        items = campaign.items or []
        pending = sum(1 for i in items if i.decision == "PENDING")
        certified = sum(1 for i in items if i.decision == "CERTIFIED")
        revoked = sum(1 for i in items if i.decision == "REVOKED")
        return CertificationCampaignResponse(
            id=campaign.id,
            campaign_code=campaign.campaign_code,
            title=campaign.title,
            description=campaign.description,
            scope_type=campaign.scope_type,
            scope_unit_id=campaign.scope_unit_id,
            status=campaign.status,
            due_at=campaign.due_at,
            created_by_id=campaign.created_by_id,
            completed_at=campaign.completed_at,
            items_count=len(items),
            pending_count=pending,
            certified_count=certified,
            revoked_count=revoked,
            created_at=campaign.created_at,
            updated_at=campaign.updated_at,
        )

    async def create_campaign(
        self,
        data: CertificationCampaignCreate,
        actor_id: uuid.UUID,
    ) -> CertificationCampaignResponse:
        actor = await self.session.get(User, actor_id)
        if not actor:
            raise NotFoundException(f"Actor user '{actor_id}' not found")

        existing = (
            await self.session.execute(
                select(AccessCertificationCampaign).where(
                    AccessCertificationCampaign.campaign_code == data.campaign_code
                )
            )
        ).scalars().first()
        if existing:
            raise ConflictException(f"Certification campaign '{data.campaign_code}' already exists")

        target_unit_ids: Optional[set[uuid.UUID]] = None
        if data.scope_type != "UNIVERSITY":
            if data.scope_unit_id is None:
                raise InvalidScopeError(f"scope_unit_id is required for {data.scope_type} campaign")
            unit = await self.session.get(OrganizationalUnit, data.scope_unit_id)
            if not unit:
                raise InvalidScopeError(f"Organizational unit '{data.scope_unit_id}' not found")
            if data.scope_type == "FUNCTIONAL_UNIT":
                target_unit_ids = {data.scope_unit_id}
            else:
                target_unit_ids = await _expand_academic_descendants(self.session, [data.scope_unit_id])

        campaign = AccessCertificationCampaign(
            campaign_code=data.campaign_code,
            title=data.title,
            description=data.description,
            scope_type=data.scope_type,
            scope_unit_id=data.scope_unit_id,
            status="ACTIVE",
            due_at=data.due_at,
            created_by_id=actor_id,
        )
        self.session.add(campaign)
        await self.session.flush()

        # Snapshot active assignments within campaign scope
        now = datetime.now(timezone.utc)
        assign_stmt = select(UserRoleAssignment).where(
            UserRoleAssignment.status == "ACTIVE",
            UserRoleAssignment.valid_from <= now,
            (UserRoleAssignment.valid_to.is_(None) | (UserRoleAssignment.valid_to > now)),
        )
        if target_unit_ids is not None:
            assign_stmt = assign_stmt.where(UserRoleAssignment.scope_unit_id.in_(target_unit_ids))

        assignments = list((await self.session.execute(assign_stmt)).scalars().all())
        for assign in assignments:
            item = AccessCertificationItem(
                campaign_id=campaign.id,
                assignment_id=assign.id,
                user_id=assign.user_id,
                role_id=assign.role_id,
                decision="PENDING",
            )
            self.session.add(item)

        await self.session.flush()
        await self.session.refresh(campaign)
        return self._to_campaign_response(campaign)

    async def get_campaign(self, campaign_id: uuid.UUID) -> CertificationCampaignResponse:
        campaign = await self.session.get(AccessCertificationCampaign, campaign_id)
        if not campaign:
            raise NotFoundException(f"Certification campaign '{campaign_id}' not found")
        return self._to_campaign_response(campaign)

    async def list_campaigns(self, status_filter: Optional[str] = None) -> List[CertificationCampaignResponse]:
        stmt = select(AccessCertificationCampaign)
        if status_filter:
            stmt = stmt.where(AccessCertificationCampaign.status == status_filter)
        stmt = stmt.order_by(AccessCertificationCampaign.created_at.desc())
        campaigns = list((await self.session.execute(stmt)).scalars().all())
        return [self._to_campaign_response(c) for c in campaigns]

    async def list_campaign_items(
        self,
        campaign_id: uuid.UUID,
        decision: Optional[str] = None,
    ) -> List[CertificationItemResponse]:
        campaign = await self.session.get(AccessCertificationCampaign, campaign_id)
        if not campaign:
            raise NotFoundException(f"Certification campaign '{campaign_id}' not found")
        stmt = select(AccessCertificationItem).where(AccessCertificationItem.campaign_id == campaign_id)
        if decision:
            stmt = stmt.where(AccessCertificationItem.decision == decision)
        stmt = stmt.order_by(AccessCertificationItem.created_at.asc())
        items = list((await self.session.execute(stmt)).scalars().all())
        return [CertificationItemResponse.model_validate(i) for i in items]

    async def decide_item(
        self,
        item_id: uuid.UUID,
        data: CertificationDecisionRequest,
        reviewer_id: uuid.UUID,
    ) -> CertificationItemResponse:
        item = await self.session.get(AccessCertificationItem, item_id)
        if not item:
            raise NotFoundException(f"Certification item '{item_id}' not found")

        campaign = await self.session.get(AccessCertificationCampaign, item.campaign_id)
        if not campaign or campaign.status != "ACTIVE":
            raise AccessControlException(
                "Certification campaign is not ACTIVE",
                code="CAMPAIGN_NOT_ACTIVE",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        # Anti-self-certification guard
        if reviewer_id == item.user_id:
            raise SelfPrivilegeEscalationError(
                "Users are strictly prohibited from certifying or reviewing their own role assignments."
            )

        if item.decision != "PENDING":
            raise AccessControlException(
                f"Certification item has already been decided ({item.decision})",
                code="ALREADY_DECIDED",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        item.reviewer_id = reviewer_id
        item.decision = data.decision
        item.decision_notes = data.decision_notes
        item.decided_at = datetime.now(timezone.utc)

        if data.decision == "REVOKED":
            # Automatically revoke underlying UserRoleAssignment (honoring Last Admin Protection + Outbox)
            await self.assignment_service.revoke_assignment(
                assignment_id=item.assignment_id,
                reason=f"Access certification revocation: {data.decision_notes}",
                actor_id=reviewer_id,
            )

        await self.session.flush()
        await self.session.refresh(item)
        return CertificationItemResponse.model_validate(item)

    async def complete_campaign(self, campaign_id: uuid.UUID) -> CertificationCampaignResponse:
        campaign = await self.session.get(AccessCertificationCampaign, campaign_id)
        if not campaign:
            raise NotFoundException(f"Certification campaign '{campaign_id}' not found")
        if campaign.status != "ACTIVE":
            raise AccessControlException(
                f"Campaign is already '{campaign.status}'",
                code="INVALID_CAMPAIGN_STATE",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        pending = [i for i in (campaign.items or []) if i.decision == "PENDING"]
        if pending:
            raise AccessControlException(
                f"Cannot complete campaign: {len(pending)} items remain in PENDING review state.",
                code="PENDING_ITEMS_REMAIN",
                status_code=status.HTTP_409_CONFLICT,
            )

        campaign.status = "COMPLETED"
        campaign.completed_at = datetime.now(timezone.utc)
        await self.session.flush()
        await self.session.refresh(campaign)
        return self._to_campaign_response(campaign)
