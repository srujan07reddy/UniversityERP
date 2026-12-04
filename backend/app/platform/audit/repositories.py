import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy import Select, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.platform.audit.models import InstitutionalAuditLog


def compute_institutional_audit_hash(
    *,
    prev_event_hash: str,
    event_id: uuid.UUID,
    module: str,
    action: str,
    entity_type: str,
    entity_id: Optional[uuid.UUID],
    actor_id: Optional[uuid.UUID],
    correlation_id: str,
    occurred_at: datetime,
    metadata_json: Dict[str, Any],
) -> str:
    ts = (
        occurred_at.astimezone(timezone.utc).isoformat()
        if occurred_at.tzinfo
        else occurred_at.replace(tzinfo=timezone.utc).isoformat()
    )
    meta_str = json.dumps(metadata_json or {}, sort_keys=True, separators=(",", ":"), default=str)
    parts = [
        prev_event_hash,
        str(event_id),
        module,
        action,
        entity_type,
        str(entity_id) if entity_id else "",
        str(actor_id) if actor_id else "",
        correlation_id,
        ts,
        meta_str,
    ]
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()


class InstitutionalAuditRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def append_event(
        self,
        *,
        module: str,
        action: str,
        entity_type: str,
        entity_id: Optional[uuid.UUID],
        actor_id: Optional[uuid.UUID],
        org_unit_id: Optional[uuid.UUID],
        correlation_id: str,
        severity: str,
        summary: str,
        metadata_json: Dict[str, Any],
        occurred_at: Optional[datetime] = None,
    ) -> InstitutionalAuditLog:
        now = occurred_at or datetime.now(timezone.utc)
        event_id = uuid.uuid4()

        await self.session.execute(text("SELECT pg_advisory_xact_lock(405001)"))
        from sqlalchemy.orm import aliased
        child = aliased(InstitutionalAuditLog)
        prev_hash = (
            await self.session.execute(
                select(InstitutionalAuditLog.event_hash)
                .where(
                    ~select(child.id)
                    .where(child.prev_event_hash == InstitutionalAuditLog.event_hash)
                    .exists()
                )
                .order_by(InstitutionalAuditLog.occurred_at.desc(), InstitutionalAuditLog.id.desc())
                .limit(1)
            )
        ).scalars().first() or "GENESIS"

        ev_hash = compute_institutional_audit_hash(
            prev_event_hash=prev_hash,
            event_id=event_id,
            module=module,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            actor_id=actor_id,
            correlation_id=correlation_id,
            occurred_at=now,
            metadata_json=metadata_json,
        )

        record = InstitutionalAuditLog(
            event_id=event_id,
            module=module,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            actor_id=actor_id,
            org_unit_id=org_unit_id,
            correlation_id=correlation_id,
            severity=severity,
            summary=summary,
            metadata_json=metadata_json,
            occurred_at=now,
            prev_event_hash=prev_hash,
            event_hash=ev_hash,
        )
        self.session.add(record)
        await self.session.flush()
        return record

    async def list_events(
        self,
        *,
        module: Optional[str] = None,
        entity_type: Optional[str] = None,
        entity_id: Optional[uuid.UUID] = None,
        actor_id: Optional[uuid.UUID] = None,
        action: Optional[str] = None,
        skip: int = 0,
        limit: int = 100,
        stmt_modifier=None,
    ) -> List[InstitutionalAuditLog]:
        stmt: Select = select(InstitutionalAuditLog)
        if module:
            stmt = stmt.where(InstitutionalAuditLog.module == module)
        if entity_type:
            stmt = stmt.where(InstitutionalAuditLog.entity_type == entity_type)
        if entity_id:
            stmt = stmt.where(InstitutionalAuditLog.entity_id == entity_id)
        if actor_id:
            stmt = stmt.where(InstitutionalAuditLog.actor_id == actor_id)
        if action:
            stmt = stmt.where(InstitutionalAuditLog.action == action)
        if stmt_modifier is not None:
            stmt = stmt_modifier(stmt)
        stmt = stmt.order_by(InstitutionalAuditLog.occurred_at.desc()).offset(skip).limit(limit)
        return list((await self.session.execute(stmt)).scalars().all())
