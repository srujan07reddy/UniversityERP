import typing
import uuid
from datetime import datetime
from typing import Any, Dict, Optional
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession


# ==============================================================================
# Authoritative Domain Fact Models (Section 11.7.1)
# ==============================================================================

class ResourceOwnershipFact(BaseModel):
    is_owner: bool
    ownership_type: str  # OWNERSHIP_SELF, INSTRUCTIONAL, MENTORSHIP, EVALUATOR, NONE
    owner_id: Optional[uuid.UUID] = None
    allocation_status: str = "ACTIVE"
    metadata: Dict[str, Any] = Field(default_factory=dict)


class ResourceContextFact(BaseModel):
    exists: bool
    resource_type: str
    resource_id: uuid.UUID
    university_id: Optional[uuid.UUID] = None
    org_unit_id: Optional[uuid.UUID] = None  # Explicitly nullable for univ-wide resources
    lifecycle_status: str = "ACTIVE"
    metadata: Dict[str, Any] = Field(default_factory=dict)


class TemporalWindowFact(BaseModel):
    is_open: bool
    window_name: str
    starts_at: Optional[datetime] = None
    ends_at: Optional[datetime] = None
    server_time: datetime
    reason: Optional[str] = None


# ==============================================================================
# Domain Integration Protocols (Section 11.7.1)
# ==============================================================================

class IResourceOwnershipResolver(typing.Protocol):
    async def resolve_ownership(
        self,
        session: AsyncSession,
        subject_id: uuid.UUID,
        resource_type: str,
        resource_id: uuid.UUID,
    ) -> ResourceOwnershipFact:
        ...

    async def check_health(self, session: AsyncSession) -> bool:
        ...


class IInstitutionalContextResolver(typing.Protocol):
    async def resolve_context(
        self,
        session: AsyncSession,
        resource_type: str,
        resource_id: uuid.UUID,
    ) -> ResourceContextFact:
        ...


class ITemporalWindowResolver(typing.Protocol):
    """
    Protocol implemented by Academic Calendar / Exam Controller modules
    to verify operational submission windows.
    """
    async def is_window_open(
        self,
        session: AsyncSession,
        action: str,
        resource_type: str,
        resource_id: uuid.UUID,
        evaluation_time: datetime,
        window_name: Optional[str] = None,
    ) -> TemporalWindowFact:
        ...


# ==============================================================================
# Default Institutional Resolvers for Phase 3 Entities
# ==============================================================================

class UserIdentityContextAndOwnershipResolver:
    """Default resolver for USER_PROFILE / USER_IDENTITY resources."""

    async def resolve_context(
        self,
        session: AsyncSession,
        resource_type: str,
        resource_id: uuid.UUID,
    ) -> ResourceContextFact:
        from app.platform.identity.models import User, UserOrganizationMembership
        from app.platform.organization.models import OrganizationalUnit, University

        user = await session.get(User, resource_id)
        if not user:
            return ResourceContextFact(
                exists=False,
                resource_type=resource_type,
                resource_id=resource_id,
                lifecycle_status="NOT_FOUND",
            )

        # Derive org unit & university from primary membership if present
        stmt = select(UserOrganizationMembership).where(
            UserOrganizationMembership.user_id == user.id,
            UserOrganizationMembership.status == "ACTIVE",
        )
        memberships = list((await session.execute(stmt)).scalars().all())
        primary = next((m for m in memberships if m.is_primary), memberships[0] if memberships else None)

        org_unit_id = primary.unit_id if primary else None
        univ_id: Optional[uuid.UUID] = None
        if org_unit_id:
            unit = await session.get(OrganizationalUnit, org_unit_id)
            if unit:
                univ_id = unit.university_id
        if univ_id is None:
            univ = (await session.execute(select(University).limit(1))).scalars().first()
            univ_id = univ.id if univ else None

        return ResourceContextFact(
            exists=True,
            resource_type=resource_type,
            resource_id=resource_id,
            university_id=univ_id,
            org_unit_id=org_unit_id,
            lifecycle_status=user.account_status,
        )

    async def resolve_ownership(
        self,
        session: AsyncSession,
        subject_id: uuid.UUID,
        resource_type: str,
        resource_id: uuid.UUID,
    ) -> ResourceOwnershipFact:
        is_self = subject_id == resource_id
        return ResourceOwnershipFact(
            is_owner=is_self,
            ownership_type="OWNERSHIP_SELF" if is_self else "NONE",
            owner_id=resource_id,
            allocation_status="ACTIVE",
        )

    async def check_health(self, session: AsyncSession) -> bool:
        return True


class StudentDomainResolver:
    """Default resolver for STUDENT_RECORD / ACADEMIC_TRANSCRIPT resources."""

    async def resolve_context(
        self,
        session: AsyncSession,
        resource_type: str,
        resource_id: uuid.UUID,
    ) -> ResourceContextFact:
        from app.domains.students.models import Student
        from app.platform.organization.models import OrganizationalUnit

        student = await session.get(Student, resource_id)
        if not student:
            return ResourceContextFact(
                exists=False,
                resource_type=resource_type,
                resource_id=resource_id,
                lifecycle_status="NOT_FOUND",
            )

        dept = await session.get(OrganizationalUnit, student.department_id)
        return ResourceContextFact(
            exists=True,
            resource_type=resource_type,
            resource_id=resource_id,
            university_id=dept.university_id if dept else None,
            org_unit_id=student.department_id,
            lifecycle_status=student.student_status,
        )

    async def resolve_ownership(
        self,
        session: AsyncSession,
        subject_id: uuid.UUID,
        resource_type: str,
        resource_id: uuid.UUID,
    ) -> ResourceOwnershipFact:
        from app.domains.students.models import Student

        student = await session.get(Student, resource_id)
        if not student:
            return ResourceOwnershipFact(
                is_owner=False,
                ownership_type="NONE",
                owner_id=None,
            )
        is_owner = student.user_id is not None and student.user_id == subject_id
        return ResourceOwnershipFact(
            is_owner=is_owner,
            ownership_type="OWNERSHIP_SELF" if is_owner else "NONE",
            owner_id=student.user_id,
            allocation_status=student.student_status,
        )

    async def check_health(self, session: AsyncSession) -> bool:
        return True


class StaffDomainResolver:
    """Default resolver for STAFF_RECORD resources."""

    async def resolve_context(
        self,
        session: AsyncSession,
        resource_type: str,
        resource_id: uuid.UUID,
    ) -> ResourceContextFact:
        from app.domains.staff.models import Staff
        from app.platform.organization.models import OrganizationalUnit

        staff = await session.get(Staff, resource_id)
        if not staff:
            return ResourceContextFact(
                exists=False,
                resource_type=resource_type,
                resource_id=resource_id,
                lifecycle_status="NOT_FOUND",
            )
        dept = await session.get(OrganizationalUnit, staff.department_id)
        return ResourceContextFact(
            exists=True,
            resource_type=resource_type,
            resource_id=resource_id,
            university_id=dept.university_id if dept else None,
            org_unit_id=staff.department_id,
            lifecycle_status=staff.employment_status,
        )

    async def resolve_ownership(
        self,
        session: AsyncSession,
        subject_id: uuid.UUID,
        resource_type: str,
        resource_id: uuid.UUID,
    ) -> ResourceOwnershipFact:
        from app.domains.staff.models import Staff

        staff = await session.get(Staff, resource_id)
        if not staff:
            return ResourceOwnershipFact(is_owner=False, ownership_type="NONE", owner_id=None)
        is_owner = staff.user_id is not None and staff.user_id == subject_id
        return ResourceOwnershipFact(
            is_owner=is_owner,
            ownership_type="OWNERSHIP_SELF" if is_owner else "NONE",
            owner_id=staff.user_id,
            allocation_status=staff.employment_status,
        )

    async def check_health(self, session: AsyncSession) -> bool:
        return True


class OrganizationalUnitContextResolver:
    """Default resolver for ORGANIZATIONAL_UNIT resources."""

    async def resolve_context(
        self,
        session: AsyncSession,
        resource_type: str,
        resource_id: uuid.UUID,
    ) -> ResourceContextFact:
        from app.platform.organization.models import OrganizationalUnit

        unit = await session.get(OrganizationalUnit, resource_id)
        if not unit:
            return ResourceContextFact(
                exists=False,
                resource_type=resource_type,
                resource_id=resource_id,
                lifecycle_status="NOT_FOUND",
            )
        return ResourceContextFact(
            exists=True,
            resource_type=resource_type,
            resource_id=resource_id,
            university_id=unit.university_id,
            org_unit_id=unit.id,
            lifecycle_status=unit.status,
        )


# ==============================================================================
# Central PIP Resolver Registry
# ==============================================================================

class PIPResolverRegistry:
    """
    Registry mapping resource_type -> domain context & ownership resolvers,
    and temporal window resolvers.
    """

    def __init__(self) -> None:
        self._context_resolvers: Dict[str, IInstitutionalContextResolver] = {}
        self._ownership_resolvers: Dict[str, IResourceOwnershipResolver] = {}
        self._temporal_resolvers: Dict[str, ITemporalWindowResolver] = {}

    def register_context_resolver(self, resource_type: str, resolver: IInstitutionalContextResolver) -> None:
        self._context_resolvers[resource_type.upper()] = resolver

    def register_ownership_resolver(self, resource_type: str, resolver: IResourceOwnershipResolver) -> None:
        self._ownership_resolvers[resource_type.upper()] = resolver

    def register_temporal_resolver(self, window_name: str, resolver: ITemporalWindowResolver) -> None:
        self._temporal_resolvers[window_name.upper()] = resolver

    def get_context_resolver(self, resource_type: str) -> Optional[IInstitutionalContextResolver]:
        return self._context_resolvers.get(resource_type.upper())

    def get_ownership_resolver(self, resource_type: str) -> Optional[IResourceOwnershipResolver]:
        return self._ownership_resolvers.get(resource_type.upper())

    def get_temporal_resolver(self, window_name: str) -> Optional[ITemporalWindowResolver]:
        return self._temporal_resolvers.get(window_name.upper()) or self._temporal_resolvers.get("*")

    def unregister_resource_type(self, resource_type: str) -> None:
        key = resource_type.upper()
        self._context_resolvers.pop(key, None)
        self._ownership_resolvers.pop(key, None)

    def register_defaults(self) -> None:
        user_res = UserIdentityContextAndOwnershipResolver()
        self.register_context_resolver("USER_PROFILE", user_res)
        self.register_ownership_resolver("USER_PROFILE", user_res)

        student_res = StudentDomainResolver()
        self.register_context_resolver("STUDENT_RECORD", student_res)
        self.register_ownership_resolver("STUDENT_RECORD", student_res)
        self.register_context_resolver("ACADEMIC_TRANSCRIPT", student_res)
        self.register_ownership_resolver("ACADEMIC_TRANSCRIPT", student_res)

        staff_res = StaffDomainResolver()
        self.register_context_resolver("STAFF_RECORD", staff_res)
        self.register_ownership_resolver("STAFF_RECORD", staff_res)

        org_res = OrganizationalUnitContextResolver()
        self.register_context_resolver("ORGANIZATIONAL_UNIT", org_res)


pip_resolver_registry = PIPResolverRegistry()
pip_resolver_registry.register_defaults()
