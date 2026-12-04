import uuid
from typing import Any, Dict, List, Optional
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_correlation_id
from app.platform.access_control.events import redact_audit_evidence
from app.platform.access_control.scope_filter import ScopeQueryFilter
from app.platform.audit.models import InstitutionalAuditLog
from app.platform.audit.repositories import InstitutionalAuditRepository, compute_institutional_audit_hash
from app.platform.audit.schemas import AuditChainVerifyResponse, AuditLogCreate, AuditLogResponse


class AuditService:
    """
    Centralized institutional audit service recording privacy-redacted,
    hash-chained immutable logs for workflow and domain transactions.
    """

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = InstitutionalAuditRepository(session)

    async def record(self, data: AuditLogCreate) -> AuditLogResponse:
        redacted_meta = redact_audit_evidence(data.metadata_json)
        corr_id = data.correlation_id or get_correlation_id() or str(uuid.uuid4())
        rec = await self.repo.append_event(
            module=data.module,
            action=data.action,
            entity_type=data.entity_type,
            entity_id=data.entity_id,
            actor_id=data.actor_id,
            org_unit_id=data.org_unit_id,
            correlation_id=corr_id,
            severity=data.severity,
            summary=data.summary,
            metadata_json=redacted_meta,
        )
        return AuditLogResponse.model_validate(rec)

    async def list_logs(
        self,
        *,
        module: Optional[str] = None,
        entity_type: Optional[str] = None,
        entity_id: Optional[uuid.UUID] = None,
        actor_id: Optional[uuid.UUID] = None,
        action: Optional[str] = None,
        scope_filter: Optional[ScopeQueryFilter] = None,
        skip: int = 0,
        limit: int = 100,
    ) -> List[AuditLogResponse]:
        def _apply_scope(stmt):
            if scope_filter is None:
                return stmt
            return scope_filter.apply_to_select(
                stmt,
                org_unit_column=InstitutionalAuditLog.org_unit_id,
                owner_user_column=InstitutionalAuditLog.actor_id,
            )

        rows = await self.repo.list_events(
            module=module,
            entity_type=entity_type,
            entity_id=entity_id,
            actor_id=actor_id,
            action=action,
            skip=skip,
            limit=limit,
            stmt_modifier=_apply_scope,
        )
        return [AuditLogResponse.model_validate(r) for r in rows]

    async def verify_chain(self) -> AuditChainVerifyResponse:
        stmt = select(InstitutionalAuditLog).order_by(
            InstitutionalAuditLog.created_at.asc(),
            InstitutionalAuditLog.id.asc(),
        )
        rows = list((await self.session.execute(stmt)).scalars().all())
        if not rows:
            return AuditChainVerifyResponse(total_checked=0, verified_count=0, chain_intact=True)

        # Verify every row's cryptographic digest AND walk the linear hash chain from GENESIS
        by_prev: Dict[str, List[InstitutionalAuditLog]] = {}
        broken: List[uuid.UUID] = []
        valid_hashes = set()

        for rec in rows:
            computed = compute_institutional_audit_hash(
                prev_event_hash=rec.prev_event_hash,
                event_id=rec.event_id,
                module=rec.module,
                action=rec.action,
                entity_type=rec.entity_type,
                entity_id=rec.entity_id,
                actor_id=rec.actor_id,
                correlation_id=rec.correlation_id,
                occurred_at=rec.occurred_at,
                metadata_json=rec.metadata_json,
            )
            if rec.event_hash != computed:
                broken.append(rec.event_id)
            else:
                valid_hashes.add(rec.event_hash)
            by_prev.setdefault(rec.prev_event_hash, []).append(rec)

        verified_ids = set()
        curr_hash = "GENESIS"
        visited = set()
        while curr_hash in by_prev:
            children = by_prev[curr_hash]
            if len(children) != 1:
                for ch in children:
                    broken.append(ch.event_id)
                break
            node = children[0]
            if node.event_id in visited:
                broken.append(node.event_id)
                break
            visited.add(node.event_id)
            if node.event_hash in valid_hashes:
                verified_ids.add(node.event_id)
            curr_hash = node.event_hash

        # Any unreached records indicate a broken/orphaned link in the chain
        for rec in rows:
            if rec.event_id not in visited and rec.event_id not in broken:
                broken.append(rec.event_id)

        return AuditChainVerifyResponse(
            total_checked=len(rows),
            verified_count=len(verified_ids),
            chain_intact=(len(broken) == 0 and len(verified_ids) == len(rows)),
            broken_event_ids=broken,
        )
