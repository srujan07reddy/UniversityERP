import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.logging import logger
from app.platform.access_control.models import AccessControlOutbox, AuthzSystemState

try:
    import redis.asyncio as aioredis
except ImportError:  # pragma: no cover
    aioredis = None  # type: ignore[assignment]


GLOBAL_POLICY_VERSION_KEY = "global_policy_version"


def compute_role_vector_hash(role_versions: List[Tuple[uuid.UUID, int]]) -> str:
    """
    Deterministic composite fingerprint across all active roles held by a user (Section 11.9.2).
    Mutating any role's version instantly alters this hash for every assigned user.
    """
    if not role_versions:
        return hashlib.sha256(b"NONE").hexdigest()[:16]
    parts = sorted(f"{rid}:{ver}" for rid, ver in role_versions)
    payload = "|".join(parts).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()[:16]


def compute_context_hash(context_dict: Dict[str, Any]) -> str:
    canonical = json.dumps(context_dict, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


def build_authz_cache_key(
    *,
    user_id: uuid.UUID,
    uav: int,
    role_vector_hash: str,
    gpv: int,
    action: str,
    resource_id: Optional[uuid.UUID],
    context_hash: str,
) -> str:
    res_part = str(resource_id) if resource_id else "none"
    return f"authz:u:{user_id}:v{uav}:rf:{role_vector_hash}:p:{gpv}:{action}:{res_part}:{context_hash}"


class AuthzCacheManager:
    """
    Verifiable Valkey authorization cache with PostgreSQL version fencing
    and transactional outbox synchronization (Section 11.9).
    Enters AUTHORITATIVE_DB_FALLBACK whenever cache consistency cannot be guaranteed.
    """

    def __init__(self, redis_url: Optional[str] = None) -> None:
        self.redis_url = redis_url or settings.valkey_url
        self._client: Optional[Any] = None

    def _get_client(self) -> Optional[Any]:
        if aioredis is None:
            return None
        if self._client is None:
            self._client = aioredis.from_url(
                self.redis_url,
                encoding="utf-8",
                decode_responses=True,
                socket_connect_timeout=0.5,
                socket_timeout=0.5,
            )
        return self._client

    async def close(self) -> None:
        if self._client is not None:
            try:
                await self._client.aclose()
            except Exception:
                pass
            self._client = None

    @staticmethod
    async def get_global_policy_version(session: AsyncSession) -> int:
        stmt = select(AuthzSystemState).where(AuthzSystemState.state_key == GLOBAL_POLICY_VERSION_KEY)
        state = (await session.execute(stmt)).scalars().first()
        return state.version_value if state else 1

    @staticmethod
    async def bump_global_policy_version(session: AsyncSession) -> int:
        stmt = (
            select(AuthzSystemState)
            .where(AuthzSystemState.state_key == GLOBAL_POLICY_VERSION_KEY)
            .with_for_update()
        )
        state = (await session.execute(stmt)).scalars().first()
        if not state:
            state = AuthzSystemState(state_key=GLOBAL_POLICY_VERSION_KEY, version_value=2)
            session.add(state)
            await session.flush()
            return state.version_value
        state.version_value += 1
        await session.flush()
        return state.version_value

    @staticmethod
    async def has_unprocessed_outbox(
        session: AsyncSession,
        user_id: uuid.UUID,
        role_ids: List[uuid.UUID],
    ) -> bool:
        """
        Checks if any unacknowledged outbox mutation affects this user, their roles, or global policies.
        If True, cache MUST be bypassed (AUTHORITATIVE_DB_FALLBACK).
        """
        stmt = select(AccessControlOutbox.id).where(AccessControlOutbox.processed.is_(False))
        pending_ids = list((await session.execute(stmt.limit(1))).scalars().all())
        if not pending_ids:
            return False

        # Targeted check for user, roles, or policy
        user_stmt = select(AccessControlOutbox.id).where(
            AccessControlOutbox.processed.is_(False),
            AccessControlOutbox.aggregate_type == "USER",
            AccessControlOutbox.aggregate_id == user_id,
        )
        if (await session.execute(user_stmt.limit(1))).scalars().first() is not None:
            return True

        if role_ids:
            role_stmt = select(AccessControlOutbox.id).where(
                AccessControlOutbox.processed.is_(False),
                AccessControlOutbox.aggregate_type == "ROLE",
                AccessControlOutbox.aggregate_id.in_(role_ids),
            )
            if (await session.execute(role_stmt.limit(1))).scalars().first() is not None:
                return True

        pol_stmt = select(AccessControlOutbox.id).where(
            AccessControlOutbox.processed.is_(False),
            AccessControlOutbox.aggregate_type == "POLICY",
        )
        if (await session.execute(pol_stmt.limit(1))).scalars().first() is not None:
            return True

        return False

    async def get_cached_decision(
        self,
        *,
        session: AsyncSession,
        user_id: uuid.UUID,
        uav: int,
        role_versions: List[Tuple[uuid.UUID, int]],
        gpv: int,
        cache_key: str,
        is_critical: bool,
    ) -> Tuple[Optional[Dict[str, Any]], bool]:
        """
        Returns (cached_payload_or_None, used_fallback_bool).
        CRITICAL operations unconditionally bypass cache.
        """
        if is_critical:
            return None, True

        role_ids = [rid for rid, _ in role_versions]
        if await self.has_unprocessed_outbox(session, user_id, role_ids):
            return None, True

        client = self._get_client()
        if client is None:
            return None, True

        try:
            # Verify Valkey version fencing matches PostgreSQL authoritative versions
            pipe = client.pipeline()
            pipe.get(f"authz:ver:u:{user_id}")
            pipe.get("authz:ver:gpv")
            pipe.get(cache_key)
            u_ver_raw, gpv_raw, payload_raw = await pipe.execute()

            if u_ver_raw is not None and int(u_ver_raw) > uav:
                return None, True
            if gpv_raw is not None and int(gpv_raw) > gpv:
                return None, True

            if payload_raw:
                return json.loads(payload_raw), False
            return None, False
        except Exception as exc:
            logger.debug(f"Authz cache read fallback to PostgreSQL: {exc}")
            return None, True

    async def set_cached_decision(
        self,
        *,
        user_id: uuid.UUID,
        uav: int,
        gpv: int,
        cache_key: str,
        payload: Dict[str, Any],
        is_critical: bool,
    ) -> None:
        if is_critical:
            return
        client = self._get_client()
        if client is None:
            return
        try:
            ttl = settings.AUTHZ_CACHE_TTL_SECONDS
            pipe = client.pipeline()
            pipe.set(f"authz:ver:u:{user_id}", str(uav), ex=ttl * 5)
            pipe.set("authz:ver:gpv", str(gpv), ex=ttl * 5)
            pipe.set(cache_key, json.dumps(payload), ex=ttl)
            await pipe.execute()
        except Exception as exc:
            logger.debug(f"Authz cache write skipped (Valkey unavailable): {exc}")

    async def sync_outbox_events(self, session: AsyncSession, batch_size: int = 100) -> int:
        """
        Outbox Sync Worker routine (Section 11.9.1):
        Reads unprocessed access_control_outbox records, updates Valkey authoritative version counters,
        and marks outbox records as processed.
        """
        stmt = (
            select(AccessControlOutbox)
            .where(AccessControlOutbox.processed.is_(False))
            .order_by(AccessControlOutbox.created_at.asc())
            .limit(batch_size)
            .with_for_update(skip_locked=True)
        )
        events = list((await session.execute(stmt)).scalars().all())
        if not events:
            return 0

        client = self._get_client()
        now = datetime.now(timezone.utc)
        for ev in events:
            if client is not None:
                try:
                    if ev.aggregate_type == "USER":
                        await client.set(f"authz:ver:u:{ev.aggregate_id}", str(ev.authoritative_version))
                    elif ev.aggregate_type == "ROLE":
                        await client.set(f"authz:ver:r:{ev.aggregate_id}", str(ev.authoritative_version))
                    elif ev.aggregate_type == "POLICY":
                        await client.set("authz:ver:gpv", str(ev.authoritative_version))
                except Exception as exc:
                    logger.warning(f"Outbox sync Valkey update failed for {ev.id}: {exc}")
                    # Do not mark processed if Valkey failed, unless Valkey is intentionally offline
                    # In dev/test without Valkey, allow fallback or keep unprocessed?
                    # If Valkey is unreachable, keeping unprocessed guarantees AUTHORITATIVE_DB_FALLBACK!
                    return 0
            ev.processed = True
            ev.processed_at = now

        await session.flush()
        return len(events)

    async def push_fast_path_version(
        self,
        *,
        aggregate_type: str,
        aggregate_id: uuid.UUID,
        authoritative_version: int,
    ) -> None:
        """
        Synchronous post-commit fast-path version update in Valkey (Section 11.9.1).
        """
        client = self._get_client()
        if client is None:
            return
        try:
            if aggregate_type == "USER":
                await client.set(f"authz:ver:u:{aggregate_id}", str(authoritative_version))
            elif aggregate_type == "ROLE":
                await client.set(f"authz:ver:r:{aggregate_id}", str(authoritative_version))
            elif aggregate_type == "POLICY":
                await client.set("authz:ver:gpv", str(authoritative_version))
        except Exception:
            pass


authz_cache_manager = AuthzCacheManager()
