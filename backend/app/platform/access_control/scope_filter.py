import uuid
from dataclasses import dataclass, field
from typing import Iterable, List, Optional, Set
from sqlalchemy import Select, false, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.platform.access_control.models import Delegation, UserRoleAssignment
from app.platform.access_control.repositories import DelegationRepository, UserRoleAssignmentRepository
from app.platform.organization.models import AcademicBatch, AcademicProgram, OrganizationalUnit, Section


_FUNCTIONAL_UNIT_TYPES = frozenset({
    "FUNCTIONAL_UNIT",
    "ADMINISTRATIVE_UNIT",
    "SUPPORT_UNIT",
    "RESEARCH_CENTRE",
})


@dataclass
class ScopeQueryFilter:
    """
    SQLAlchemy-ready database query scope filter resolved from a user's active
    UserRoleAssignments and active Delegations for a specific permission.
    """
    user_id: uuid.UUID
    permission_code: str
    is_unrestricted: bool = False
    allowed_unit_ids: Set[uuid.UUID] = field(default_factory=set)
    functional_unit_ids: Set[uuid.UUID] = field(default_factory=set)
    personal_user_id: Optional[uuid.UUID] = None

    @property
    def all_unit_ids(self) -> Set[uuid.UUID]:
        return self.allowed_unit_ids | self.functional_unit_ids

    @property
    def has_any_access(self) -> bool:
        return self.is_unrestricted or bool(self.all_unit_ids) or self.personal_user_id is not None

    def apply_to_select(
        self,
        stmt: Select,
        *,
        org_unit_column=None,
        owner_user_column=None,
    ) -> Select:
        """
        Pushes organizational scope and personal ownership filters directly into a SQLAlchemy SELECT.
        Returns an empty-result filter (WHERE false) if the user holds no matching scope.
        """
        if self.is_unrestricted:
            return stmt

        clauses = []
        if org_unit_column is not None and self.all_unit_ids:
            clauses.append(org_unit_column.in_(self.all_unit_ids))
        if owner_user_column is not None and self.personal_user_id is not None:
            clauses.append(owner_user_column == self.personal_user_id)

        if not clauses:
            return stmt.where(false())
        if len(clauses) == 1:
            return stmt.where(clauses[0])
        return stmt.where(or_(*clauses))


async def _expand_academic_descendants(
    session: AsyncSession,
    root_unit_ids: Iterable[uuid.UUID],
) -> Set[uuid.UUID]:
    """
    Expands downward along ACADEMIC_LINE (School -> Department -> Program -> Batch -> Section).
    Explicitly excludes FUNCTIONAL_UNIT / ADMINISTRATIVE_UNIT / SUPPORT_UNIT / RESEARCH_CENTRE.
    """
    expanded: Set[uuid.UUID] = set()
    frontier: List[uuid.UUID] = list(root_unit_ids)

    while frontier:
        current_batch = [uid for uid in frontier if uid not in expanded]
        if not current_batch:
            break
        expanded.update(current_batch)

        # Child OrganizationalUnits along academic line (exclude functional units)
        child_units_stmt = select(OrganizationalUnit).where(
            OrganizationalUnit.parent_unit_id.in_(current_batch),
            OrganizationalUnit.unit_type.notin_(_FUNCTIONAL_UNIT_TYPES),
        )
        child_units = list((await session.execute(child_units_stmt)).scalars().all())
        frontier = [u.id for u in child_units if u.id not in expanded]

    if not expanded:
        return expanded

    # Also collect AcademicPrograms, AcademicBatches, and Sections anchored to these units
    prog_stmt = select(AcademicProgram.id).where(AcademicProgram.department_id.in_(expanded))
    prog_ids = set((await session.execute(prog_stmt)).scalars().all())
    expanded.update(prog_ids)

    if prog_ids:
        batch_stmt = select(AcademicBatch.id).where(AcademicBatch.program_id.in_(prog_ids))
        batch_ids = set((await session.execute(batch_stmt)).scalars().all())
        expanded.update(batch_ids)

        sec_stmt = select(Section.id).where(Section.program_id.in_(prog_ids))
        sec_ids = set((await session.execute(sec_stmt)).scalars().all())
        expanded.update(sec_ids)

    return expanded


async def build_scope_query_filter(
    session: AsyncSession,
    user_id: uuid.UUID,
    permission_code: str,
) -> ScopeQueryFilter:
    """
    Resolves all active UserRoleAssignments and active Delegations conferring `permission_code`
    into an authoritative ScopeQueryFilter with academic downward expansion and functional isolation.
    """
    assign_repo = UserRoleAssignmentRepository(session)
    deleg_repo = DelegationRepository(session)

    assignments = await assign_repo.list_active_by_user_id(user_id)
    delegations = await deleg_repo.list_active_by_delegatee(user_id)

    qf = ScopeQueryFilter(user_id=user_id, permission_code=permission_code)
    academic_roots: Set[uuid.UUID] = set()

    def _process_scope(scope_type: str, scope_unit_id: Optional[uuid.UUID]) -> None:
        if scope_type == "UNIVERSITY":
            qf.is_unrestricted = True
        elif scope_type in ("PERSONAL", "SCOPE_SELF"):
            qf.personal_user_id = user_id
        elif scope_type == "FUNCTIONAL_UNIT" and scope_unit_id is not None:
            qf.functional_unit_ids.add(scope_unit_id)
        elif scope_type in ("SCHOOL", "DEPARTMENT", "PROGRAM", "BATCH", "SECTION") and scope_unit_id is not None:
            academic_roots.add(scope_unit_id)

    for assign in assignments:
        if not assign.role or assign.role.status != "ACTIVE":
            continue
        has_perm = any(
            assoc.permission and assoc.permission.is_active and assoc.permission.code == permission_code
            for assoc in assign.role.permissions_association
        )
        if has_perm:
            _process_scope(assign.scope_type, assign.scope_unit_id)

    for deleg in delegations:
        if not deleg.role or deleg.role.status != "ACTIVE":
            continue
        if permission_code not in (deleg.delegated_permissions or []):
            continue
        is_active = any(
            assoc.permission and assoc.permission.is_active and assoc.permission.code == permission_code
            for assoc in deleg.role.permissions_association
        )
        if is_active:
            _process_scope(deleg.scope_type, deleg.scope_unit_id)

    if not qf.is_unrestricted and academic_roots:
        qf.allowed_unit_ids = await _expand_academic_descendants(session, academic_roots)

    return qf
