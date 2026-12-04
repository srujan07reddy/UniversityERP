import asyncio
import ipaddress
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Sequence, Tuple
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.logging import logger
from app.platform.access_control.contracts import (
    PIPResolverRegistry,
    ResourceContextFact,
    ResourceOwnershipFact,
    pip_resolver_registry,
)
from app.platform.access_control.dsl import MISSING_ATTRIBUTE
from app.platform.access_control.environment import (
    SessionAssuranceContext,
    derive_session_assurance,
    evaluate_network_zones,
)
from app.platform.access_control.models import Delegation, NetworkZone, Permission, UserRoleAssignment
from app.platform.access_control.repositories import DelegationRepository, UserRoleAssignmentRepository
from app.platform.identity.models import RevokedToken, User, UserRefreshToken
from app.domains.staff.models import Staff
from app.domains.students.models import Student


# Client-supplied attribute names that MUST be stripped to prevent spoofing (Section 11.2 / S43-10)
SPOOFABLE_CLAIM_KEYS = frozenset({
    "is_owner",
    "owner_id",
    "department_id",
    "org_unit_id",
    "university_id",
    "role",
    "roles",
    "assigned_roles",
    "scope",
    "scope_type",
    "approval",
    "approved",
    "is_campus",
    "assurance_level",
    "account_status",
    "permissions",
})


@dataclass
class SubjectFact:
    user: Optional[User]
    user_id: uuid.UUID
    account_status: str
    user_type: str
    authz_version: int
    staff_id: Optional[uuid.UUID]
    student_id: Optional[uuid.UUID]
    assigned_role_codes: List[str]
    assigned_roles_versions: List[Tuple[uuid.UUID, int]]
    active_assignments: List[UserRoleAssignment]
    active_delegations: List[Delegation]
    session_assurance: SessionAssuranceContext
    session_revoked: bool = False


class PolicyInformationPoint:
    """
    Authoritative Policy Information Point (PIP) querying PostgreSQL & Domain Resolvers.
    Strictly enforces the Anti-Spoofing Invariant and fail-secure timeout handling.
    """

    def __init__(
        self,
        session: AsyncSession,
        registry: Optional[PIPResolverRegistry] = None,
    ) -> None:
        self.session = session
        self.registry = registry or pip_resolver_registry
        self.assignment_repo = UserRoleAssignmentRepository(session)
        self.delegation_repo = DelegationRepository(session)

    @staticmethod
    def sanitize_client_metadata(
        client_metadata: Optional[Dict[str, Any]],
        subject_id: Optional[uuid.UUID] = None,
    ) -> Tuple[Dict[str, Any], List[str]]:
        """
        Strips any client-asserted authorization claims (is_owner, role, dept, scope, etc.).
        Returns (sanitized_metadata, stripped_keys).
        """
        if not client_metadata:
            return {}, []
        stripped: List[str] = []
        clean: Dict[str, Any] = {}
        for k, v in client_metadata.items():
            if k.lower() in SPOOFABLE_CLAIM_KEYS:
                stripped.append(k)
            else:
                clean[k] = v
        if stripped:
            logger.warning(
                f"SECURITY_TELEMETRY: Stripped spoofable client-asserted claims {stripped} for subject {subject_id}",
                extra={
                    "event_type": "CLIENT_CLAIM_SPOOFING_STRIPPED",
                    "subject_id": str(subject_id) if subject_id else None,
                    "stripped_keys": stripped,
                },
            )
        return clean, stripped

    async def resolve_subject(
        self,
        user_id: uuid.UUID,
        jwt_claims: Optional[Dict[str, Any]] = None,
        verify_live_session: bool = False,
        now_utc: Optional[datetime] = None,
    ) -> SubjectFact:
        now = now_utc or datetime.now(timezone.utc)
        user = await self.session.get(User, user_id)
        session_assurance = derive_session_assurance(jwt_claims, now_utc=now)

        if not user:
            return SubjectFact(
                user=None,
                user_id=user_id,
                account_status="NOT_FOUND",
                user_type="UNKNOWN",
                authz_version=0,
                staff_id=None,
                student_id=None,
                assigned_role_codes=[],
                assigned_roles_versions=[],
                active_assignments=[],
                active_delegations=[],
                session_assurance=session_assurance,
                session_revoked=False,
            )

        # Live session validation (S43-45): checks token blacklist + active refresh session
        session_revoked = False
        if verify_live_session:
            if session_assurance.access_jti:
                revoked_stmt = select(RevokedToken.id).where(RevokedToken.jti == session_assurance.access_jti)
                if (await self.session.execute(revoked_stmt)).scalars().first() is not None:
                    session_revoked = True

            if not session_revoked and session_assurance.session_jti:
                rt_stmt = select(UserRefreshToken).where(
                    UserRefreshToken.jti == session_assurance.session_jti,
                    UserRefreshToken.user_id == user_id,
                )
                rt = (await self.session.execute(rt_stmt)).scalars().first()
                if not rt or rt.is_revoked or rt.expires_at <= now:
                    session_revoked = True

        # Resolve linked staff_id / student_id
        staff_id = (
            await self.session.execute(select(Staff.id).where(Staff.user_id == user_id))
        ).scalars().first()
        student_id = (
            await self.session.execute(select(Student.id).where(Student.user_id == user_id))
        ).scalars().first()

        active_assignments = await self.assignment_repo.list_active_by_user_id(user_id)
        active_delegations = await self.delegation_repo.list_active_by_delegatee(user_id, now_utc=now)
        role_codes: List[str] = []
        role_versions: Dict[uuid.UUID, int] = {}
        for assignment in active_assignments:
            if assignment.role and assignment.role.status == "ACTIVE":
                role_codes.append(assignment.role.code)
                role_versions[assignment.role.id] = assignment.role.version
        for deleg in active_delegations:
            if deleg.role and deleg.role.status == "ACTIVE":
                role_codes.append(deleg.role.code)
                role_versions[deleg.role.id] = deleg.role.version

        return SubjectFact(
            user=user,
            user_id=user.id,
            account_status=user.account_status,
            user_type=user.user_type,
            authz_version=getattr(user, "authz_version", 1),
            staff_id=staff_id,
            student_id=student_id,
            assigned_role_codes=sorted(set(role_codes)),
            assigned_roles_versions=sorted(role_versions.items(), key=lambda x: str(x[0])),
            active_assignments=active_assignments,
            active_delegations=active_delegations,
            session_assurance=session_assurance,
            session_revoked=session_revoked,
        )

    async def resolve_action_metadata(self, action_code: str) -> Tuple[str, str]:
        """Returns (domain, risk_level) from Permission catalog or derived fallback."""
        perm = (
            await self.session.execute(select(Permission).where(Permission.code == action_code))
        ).scalars().first()
        if perm:
            return perm.domain, perm.risk_level
        parts = action_code.split(":")
        domain = parts[0] if parts else "unknown"
        return domain, "STANDARD"

    async def resolve_resource_context(
        self,
        resource_type: str,
        resource_id: Optional[uuid.UUID],
        expected_university_id: Optional[uuid.UUID] = None,
    ) -> Tuple[Optional[ResourceContextFact], Optional[str]]:
        """
        Contract 1: Authoritative Resource Resolution (Section 11.6.1).
        Returns (ResourceContextFact, error_code_if_denied).
        """
        if resource_id is None:
            return None, None

        resolver = self.registry.get_context_resolver(resource_type)
        if resolver is None:
            return None, "RESOLVER_NOT_REGISTERED"

        try:
            fact = await asyncio.wait_for(
                resolver.resolve_context(self.session, resource_type, resource_id),
                timeout=settings.PIP_RESOLVER_TIMEOUT_SECONDS,
            )
        except asyncio.TimeoutError:
            logger.error(f"PIP context resolver timeout for {resource_type}:{resource_id}")
            return None, "FAIL_SECURE_DENY"
        except Exception as exc:
            logger.error(f"PIP context resolver error for {resource_type}:{resource_id}: {exc}")
            return None, "FAIL_SECURE_DENY"

        if not fact.exists:
            # Constant-time synthetic database sleep to mitigate timing side-channels (Section 11.6.3)
            try:
                await self.session.execute(text("SELECT pg_sleep(0.005)"))
            except Exception:
                pass
            return fact, "RESOURCE_NOT_FOUND"

        if fact.resource_type.upper() != resource_type.upper():
            return fact, "RESOURCE_TYPE_MISMATCH"

        if expected_university_id is not None and fact.university_id != expected_university_id:
            return fact, "INSTITUTIONAL_MISMATCH"

        return fact, None

    async def resolve_resource_ownership(
        self,
        subject_id: uuid.UUID,
        resource_type: str,
        resource_id: uuid.UUID,
    ) -> Tuple[Optional[ResourceOwnershipFact], Optional[str]]:
        """
        Contract 2: Action-Specific Ownership Authorization (Section 11.6.2).
        Invoked ONLY when matching policies reference resource.is_owner or resource.owner_id.
        """
        resolver = self.registry.get_ownership_resolver(resource_type)
        if resolver is None:
            return None, "RESOLVER_NOT_REGISTERED"

        try:
            fact = await asyncio.wait_for(
                resolver.resolve_ownership(self.session, subject_id, resource_type, resource_id),
                timeout=settings.PIP_RESOLVER_TIMEOUT_SECONDS,
            )
            return fact, None
        except asyncio.TimeoutError:
            logger.error(f"PIP ownership resolver timeout for {resource_type}:{resource_id}")
            return None, "FAIL_SECURE_DENY"
        except Exception as exc:
            logger.error(f"PIP ownership resolver error for {resource_type}:{resource_id}: {exc}")
            return None, "FAIL_SECURE_DENY"

    async def resolve_temporal_windows(
        self,
        window_names: Sequence[str],
        action: str,
        resource_type: str,
        resource_id: Optional[uuid.UUID],
        eval_time: datetime,
    ) -> Tuple[Dict[str, bool], Optional[str]]:
        results: Dict[str, bool] = {}
        if not window_names:
            return results, None

        dummy_id = resource_id or uuid.UUID("00000000-0000-0000-0000-000000000000")
        for wname in window_names:
            resolver = self.registry.get_temporal_resolver(wname)
            if resolver is None:
                return {}, "TEMPORAL_RESOLVER_NOT_REGISTERED"
            try:
                fact = await asyncio.wait_for(
                    resolver.is_window_open(
                        self.session,
                        action,
                        resource_type,
                        dummy_id,
                        eval_time,
                        window_name=wname,
                    ),
                    timeout=settings.PIP_RESOLVER_TIMEOUT_SECONDS,
                )
                results[wname] = bool(fact.is_open)
            except Exception as exc:
                logger.error(f"PIP temporal window resolver error for '{wname}': {exc}")
                return {}, "FAIL_SECURE_DENY"
        return results, None

    async def resolve_environment(
        self,
        client_ip: ipaddress.IPv4Address | ipaddress.IPv6Address,
        session_assurance: SessionAssuranceContext,
        now_utc: Optional[datetime] = None,
    ) -> Tuple[Dict[str, Any], List[str], List[str]]:
        now = now_utc or datetime.now(timezone.utc)
        zones = list((await self.session.execute(select(NetworkZone))).scalars().all())
        is_campus, verified_campus_cidrs, unverified_cidrs = evaluate_network_zones(client_ip, zones)

        env_bag: Dict[str, Any] = {
            "environment.system_time": now,
            "environment.client_ip": str(client_ip),
            "environment.is_campus": is_campus,
            "environment.session_mfa": session_assurance.session_mfa,
        }
        return env_bag, verified_campus_cidrs, unverified_cidrs

    def build_attribute_bag(
        self,
        *,
        subject: SubjectFact,
        action_code: str,
        action_domain: str,
        action_risk_level: str,
        resource_type: str,
        resource_id: Optional[uuid.UUID],
        resource_context: Optional[ResourceContextFact],
        ownership_fact: Optional[ResourceOwnershipFact],
        env_bag: Dict[str, Any],
        missing_attributes: Optional[Sequence[str]] = None,
    ) -> Dict[str, Any]:
        bag: Dict[str, Any] = {
            "subject.id": str(subject.user_id),
            "subject.user_type": subject.user_type,
            "subject.account_status": subject.account_status,
            "subject.staff_id": str(subject.staff_id) if subject.staff_id else None,
            "subject.student_id": str(subject.student_id) if subject.student_id else None,
            "subject.assigned_roles": subject.assigned_role_codes,
            "subject.mfa_freshness_seconds": subject.session_assurance.mfa_freshness_seconds,
            "subject.assurance_level": subject.session_assurance.assurance_level,
            "action.action_code": action_code,
            "action.domain": action_domain,
            "action.risk_level": action_risk_level,
            "resource.resource_type": resource_type,
        }

        if resource_id is not None:
            bag["resource.id"] = str(resource_id)
        if resource_context is not None and resource_context.exists:
            bag["resource.university_id"] = (
                str(resource_context.university_id) if resource_context.university_id else MISSING_ATTRIBUTE
            )
            bag["resource.org_unit_id"] = (
                str(resource_context.org_unit_id) if resource_context.org_unit_id else None
            )
            bag["resource.lifecycle_status"] = resource_context.lifecycle_status

        if ownership_fact is not None:
            bag["resource.is_owner"] = ownership_fact.is_owner
            bag["resource.owner_id"] = str(ownership_fact.owner_id) if ownership_fact.owner_id else None

        bag.update(env_bag)

        for missing_path in missing_attributes or ():
            bag[missing_path] = MISSING_ATTRIBUTE

        return bag
