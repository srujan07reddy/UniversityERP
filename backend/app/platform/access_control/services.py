import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from fastapi import status
from sqlalchemy import or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AuthorizationException, ConflictException, NotFoundException
from app.platform.access_control.events import AccessControlAuditEvent
from app.platform.access_control.exceptions import (
    AccessControlException,
    DuplicateAssignmentError,
    InvalidScopeError,
    LastAdministratorProtectionError,
    OptimisticLockException,
    PermissionNotFoundError,
    RoleAssignmentNotFoundError,
    RoleDeletionRestrictedError,
    RoleNotFoundError,
    ScopeAccessDeniedError,
    SoDConflictError,
    SelfPrivilegeEscalationError,
    SystemRoleProtectedError,
)
from app.platform.access_control.models import (
    AccessControlOutbox,
    Permission,
    Role,
    RoleVersionHistory,
    UserRoleAssignment,
)
from app.platform.identity.models import User
from app.platform.organization.models import AcademicBatch, AcademicProgram, OrganizationalUnit, Section
from app.platform.access_control.repositories import (
    DelegationRepository,
    PermissionRepository,
    RoleRepository,
    RoleVersionHistoryRepository,
    UserRoleAssignmentRepository,
)
from app.platform.access_control.schemas import (
    EffectivePermissionItem,
    EffectiveScopeItem,
    PermissionCreate,
    PermissionResponse,
    RoleCreate,
    RolePermissionUpdate,
    RoleResponse,
    RoleUpdate,
    RoleVersionHistoryResponse,
    ScopeCheckRequest,
    ScopeCheckResponse,
    UserEffectiveScopesResponse,
    UserRoleAssignmentCreate,
    UserRoleAssignmentResponse,
    UserRoleAssignmentRevoke,
)


# ==============================================================================
# 1. Permission Service
# ==============================================================================

class PermissionService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.perm_repo = PermissionRepository(session)

    async def create_permission(self, data: PermissionCreate) -> PermissionResponse:
        existing = await self.perm_repo.get_by_code(data.code)
        if existing:
            raise ConflictException(f"Permission with code '{data.code}' already exists")

        perm = Permission(
            code=data.code,
            domain=data.domain,
            resource=data.resource,
            action=data.action,
            display_name=data.display_name,
            description=data.description,
            risk_level=data.risk_level,
            is_active=True,
        )
        created = await self.perm_repo.create(perm)
        return PermissionResponse.model_validate(created)

    async def get_permission(self, permission_id: uuid.UUID) -> PermissionResponse:
        perm = await self.perm_repo.get_by_id(permission_id)
        if not perm:
            raise PermissionNotFoundError(f"Permission with ID '{permission_id}' not found")
        return PermissionResponse.model_validate(perm)

    async def get_permission_by_code(self, code: str) -> PermissionResponse:
        perm = await self.perm_repo.get_by_code(code)
        if not perm:
            raise PermissionNotFoundError(f"Permission with code '{code}' not found")
        return PermissionResponse.model_validate(perm)

    async def list_permissions(
        self,
        domain: Optional[str] = None,
        action: Optional[str] = None,
        risk_level: Optional[str] = None,
        is_active: Optional[bool] = None,
        skip: int = 0,
        limit: int = 100,
    ) -> List[PermissionResponse]:
        perms = await self.perm_repo.list_permissions(
            domain=domain,
            action=action,
            risk_level=risk_level,
            is_active=is_active,
            skip=skip,
            limit=limit,
        )
        return [PermissionResponse.model_validate(p) for p in perms]


# ==============================================================================
# 2. Role Service
# ==============================================================================

class RoleService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.role_repo = RoleRepository(session)
        self.perm_repo = PermissionRepository(session)
        self.history_repo = RoleVersionHistoryRepository(session)

    def _build_role_response(self, role: Role) -> RoleResponse:
        active_perm_codes = sorted([
            assoc.permission.code
            for assoc in role.permissions_association
            if assoc.permission and assoc.permission.is_active
        ])
        return RoleResponse(
            id=role.id,
            code=role.code,
            name=role.name,
            description=role.description,
            status=role.status,
            is_system=role.is_system,
            version=role.version,
            permissions=active_perm_codes,
            created_at=role.created_at,
            updated_at=role.updated_at,
        )

    async def create_role(self, data: RoleCreate, actor_id: Optional[uuid.UUID] = None) -> RoleResponse:
        existing = await self.role_repo.get_by_code(data.code)
        if existing:
            raise ConflictException(f"Role with code '{data.code}' already exists")

        # Validate permission codes
        matched_perms: List[Permission] = []
        if data.permission_codes:
            matched_perms = await self.perm_repo.get_by_codes(data.permission_codes)
            found_codes = {p.code for p in matched_perms}
            missing_codes = set(data.permission_codes) - found_codes
            if missing_codes:
                raise PermissionNotFoundError(f"Permissions not found: {', '.join(sorted(missing_codes))}")

        # Create role entity
        role = Role(
            code=data.code,
            name=data.name,
            description=data.description,
            status="ACTIVE",
            is_system=False,
            version=1,
        )
        created_role = await self.role_repo.create(role)

        # Map permissions
        if matched_perms:
            await self.role_repo.set_permissions(created_role.id, matched_perms, granted_by_id=actor_id)

        # Record initial version in history ledger
        snapshot_codes = sorted([p.code for p in matched_perms if p.is_active])
        history_entry = RoleVersionHistory(
            role_id=created_role.id,
            version=1,
            name=created_role.name,
            description=created_role.description,
            status=created_role.status,
            permissions_snapshot=snapshot_codes,
            change_type="CREATED",
            changed_by_id=actor_id,
            changed_at=datetime.now(timezone.utc),
            change_reason="Initial role creation",
        )
        await self.history_repo.create(history_entry)

        # Audit event
        AccessControlAuditEvent.role_created(created_role.id, created_role.code, created_role.name, actor_id, snapshot_codes)

        return RoleResponse(
            id=created_role.id,
            code=created_role.code,
            name=created_role.name,
            description=created_role.description,
            status=created_role.status,
            is_system=created_role.is_system,
            version=created_role.version,
            permissions=snapshot_codes,
            created_at=created_role.created_at,
            updated_at=created_role.updated_at,
        )

    async def get_role(self, role_id: uuid.UUID) -> RoleResponse:
        role = await self.role_repo.get_by_id(role_id)
        if not role:
            raise RoleNotFoundError(f"Role with ID '{role_id}' not found")
        return self._build_role_response(role)

    async def get_role_by_code(self, code: str) -> RoleResponse:
        role = await self.role_repo.get_by_code(code)
        if not role:
            raise RoleNotFoundError(f"Role with code '{code}' not found")
        return self._build_role_response(role)

    async def list_roles(
        self,
        status: Optional[str] = None,
        is_system: Optional[bool] = None,
        skip: int = 0,
        limit: int = 100,
    ) -> List[RoleResponse]:
        roles = await self.role_repo.list_roles(status=status, is_system=is_system, skip=skip, limit=limit)
        return [self._build_role_response(r) for r in roles]

    async def update_role(
        self,
        role_id: uuid.UUID,
        data: RoleUpdate,
        actor_id: Optional[uuid.UUID] = None,
    ) -> RoleResponse:
        role = await self.role_repo.get_by_id(role_id)
        if not role:
            raise RoleNotFoundError(f"Role with ID '{role_id}' not found")

        # System role protection guard
        if role.is_system:
            raise SystemRoleProtectedError(f"System role '{role.code}' cannot be modified via standard APIs")

        # Optimistic Concurrency Control guard
        if role.version != data.current_version:
            raise OptimisticLockException(
                f"Role version conflict: expected version {data.current_version}, but current version is {role.version}"
            )

        # Snapshot current permissions before mutating
        snapshot_codes = sorted([
            assoc.permission.code
            for assoc in role.permissions_association
            if assoc.permission and assoc.permission.is_active
        ])

        # Apply updates
        if data.name is not None:
            role.name = data.name
        if data.description is not None:
            role.description = data.description
        if data.status is not None:
            role.status = data.status

        # Increment OCC version counter
        role.version += 1
        updated_role = await self.role_repo.update(role)

        # Record version history
        history_entry = RoleVersionHistory(
            role_id=role.id,
            version=role.version,
            name=role.name,
            description=role.description,
            status=role.status,
            permissions_snapshot=snapshot_codes,
            change_type="METADATA_UPDATED",
            changed_by_id=actor_id,
            changed_at=datetime.now(timezone.utc),
            change_reason=data.change_reason,
        )
        await self.history_repo.create(history_entry)

        # Write transactional outbox record for verifiable role cache invalidation (Stage 4.3)
        self.session.add(
            AccessControlOutbox(
                event_type="ROLE_MUTATED",
                aggregate_type="ROLE",
                aggregate_id=role.id,
                authoritative_version=role.version,
                payload={"role_code": role.code, "change_type": "METADATA_UPDATED"},
            )
        )
        await self.session.flush()

        # Audit event
        AccessControlAuditEvent.role_updated(role.id, role.code, role.version, actor_id, data.change_reason)

        return RoleResponse(
            id=updated_role.id,
            code=updated_role.code,
            name=updated_role.name,
            description=updated_role.description,
            status=updated_role.status,
            is_system=updated_role.is_system,
            version=updated_role.version,
            permissions=snapshot_codes,
            created_at=updated_role.created_at,
            updated_at=updated_role.updated_at,
        )

    async def update_role_permissions(
        self,
        role_id: uuid.UUID,
        data: RolePermissionUpdate,
        actor_id: Optional[uuid.UUID] = None,
    ) -> RoleResponse:
        role = await self.role_repo.get_by_id(role_id)
        if not role:
            raise RoleNotFoundError(f"Role with ID '{role_id}' not found")

        # System role protection guard
        if role.is_system:
            raise SystemRoleProtectedError(f"System role '{role.code}' cannot be modified via standard APIs")

        # Optimistic Concurrency Control guard
        if role.version != data.current_version:
            raise OptimisticLockException(
                f"Role version conflict: expected version {data.current_version}, but current version is {role.version}"
            )

        # Validate permission codes
        matched_perms: List[Permission] = []
        if data.permission_codes:
            matched_perms = await self.perm_repo.get_by_codes(data.permission_codes)
            found_codes = {p.code for p in matched_perms}
            missing_codes = set(data.permission_codes) - found_codes
            if missing_codes:
                raise PermissionNotFoundError(f"Permissions not found: {', '.join(sorted(missing_codes))}")

        # Stage 4.4 SoD Impact Check: Ensure updating this role's permissions does not create toxic combinations for active assignees
        active_holders = list(
            (
                await self.session.execute(
                    select(UserRoleAssignment).where(
                        UserRoleAssignment.role_id == role.id,
                        UserRoleAssignment.status == "ACTIVE",
                    )
                )
            ).scalars().all()
        )
        if active_holders and matched_perms:
            from app.platform.access_control.sod_delegation_service import SoDService
            sod_svc = SoDService(self.session)
            new_perm_codes = [p.code for p in matched_perms if p.is_active]
            for holder in active_holders:
                await sod_svc.assert_no_sod_conflict(
                    user_id=holder.user_id,
                    candidate_permissions=new_perm_codes,
                    scope_type=holder.scope_type,
                    scope_unit_id=holder.scope_unit_id,
                    context="ROLE_PERMISSION_UPDATE",
                    exclude_assignment_id=holder.id,
                )

        # Update mappings
        await self.role_repo.set_permissions(role.id, matched_perms, granted_by_id=actor_id)

        # Increment OCC version counter
        role.version += 1
        updated_role = await self.role_repo.update(role)

        snapshot_codes = sorted([p.code for p in matched_perms if p.is_active])
        history_entry = RoleVersionHistory(
            role_id=role.id,
            version=role.version,
            name=role.name,
            description=role.description,
            status=role.status,
            permissions_snapshot=snapshot_codes,
            change_type="PERMISSIONS_UPDATED",
            changed_by_id=actor_id,
            changed_at=datetime.now(timezone.utc),
            change_reason=data.change_reason,
        )
        await self.history_repo.create(history_entry)

        # Write transactional outbox record for verifiable role cache invalidation (Stage 4.3)
        self.session.add(
            AccessControlOutbox(
                event_type="ROLE_MUTATED",
                aggregate_type="ROLE",
                aggregate_id=role.id,
                authoritative_version=role.version,
                payload={"role_code": role.code, "change_type": "PERMISSIONS_UPDATED"},
            )
        )
        await self.session.flush()

        # Audit event
        AccessControlAuditEvent.role_permissions_updated(
            role.id, role.code, role.version, actor_id, snapshot_codes, data.change_reason
        )

        return RoleResponse(
            id=updated_role.id,
            code=updated_role.code,
            name=updated_role.name,
            description=updated_role.description,
            status=updated_role.status,
            is_system=updated_role.is_system,
            version=updated_role.version,
            permissions=snapshot_codes,
            created_at=updated_role.created_at,
            updated_at=updated_role.updated_at,
        )

    async def delete_role(self, role_id: uuid.UUID, actor_id: Optional[uuid.UUID] = None) -> None:
        role = await self.role_repo.get_by_id(role_id)
        if not role:
            raise RoleNotFoundError(f"Role with ID '{role_id}' not found")

        # System role protection guard
        if role.is_system:
            raise SystemRoleProtectedError(f"System role '{role.code}' cannot be deleted via standard APIs")

        # Check if version history exists (RESTRICT foreign key protection)
        history_entries = await self.history_repo.list_by_role_id(role.id)
        if history_entries:
            raise RoleDeletionRestrictedError(
                f"Role '{role.code}' cannot be hard-deleted because {len(history_entries)} historical version records exist. "
                f"Use status deprecation instead."
            )

        try:
            await self.role_repo.delete(role)
            AccessControlAuditEvent.role_deleted(role.id, role.code, actor_id)
        except IntegrityError as exc:
            raise RoleDeletionRestrictedError(
                f"Role '{role.code}' cannot be deleted due to dependent integrity constraints: {str(exc)}"
            )

    async def get_role_history(self, role_id: uuid.UUID) -> List[RoleVersionHistoryResponse]:
        role = await self.role_repo.get_by_id(role_id)
        if not role:
            raise RoleNotFoundError(f"Role with ID '{role_id}' not found")

        entries = await self.history_repo.list_by_role_id(role_id)
        return [RoleVersionHistoryResponse.model_validate(e) for e in entries]


# ==============================================================================
# 3. Role Assignment Service (Stage 4.2)
# ==============================================================================

class RoleAssignmentService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.assignment_repo = UserRoleAssignmentRepository(session)
        self.role_repo = RoleRepository(session)

    def _to_response(self, assignment: UserRoleAssignment) -> UserRoleAssignmentResponse:
        role_code = assignment.role.code if assignment.role else None
        role_name = assignment.role.name if assignment.role else None
        scope_unit_code = assignment.scope_unit.code if assignment.scope_unit else None
        scope_unit_name = assignment.scope_unit.name if assignment.scope_unit else None
        return UserRoleAssignmentResponse(
            id=assignment.id,
            user_id=assignment.user_id,
            role_id=assignment.role_id,
            role_code=role_code,
            role_name=role_name,
            scope_type=assignment.scope_type,
            scope_unit_id=assignment.scope_unit_id,
            scope_unit_code=scope_unit_code,
            scope_unit_name=scope_unit_name,
            valid_from=assignment.valid_from,
            valid_to=assignment.valid_to,
            status=assignment.status,
            assigned_by_id=assignment.assigned_by_id,
            approved_by_id=assignment.approved_by_id,
            revoked_at=assignment.revoked_at,
            revocation_reason=assignment.revocation_reason,
            created_at=assignment.created_at,
            updated_at=assignment.updated_at,
        )

    async def assign_role(
        self,
        data: UserRoleAssignmentCreate,
        actor_id: uuid.UUID,
    ) -> UserRoleAssignmentResponse:
        # Invariant 6.1: Protection against self-privilege escalation
        if data.user_id == actor_id:
            AccessControlAuditEvent.self_escalation_blocked(actor_id, data.role_id, "ASSIGN_ROLE")
            raise SelfPrivilegeEscalationError(
                "Administrators are strictly prohibited from assigning or elevating roles for their own account."
            )

        # Validate target user exists
        target_user = await self.session.get(User, data.user_id)
        if not target_user:
            raise NotFoundException(f"User with ID '{data.user_id}' not found")

        # The actor must be a real user even though a system fallback exists in the router.
        actor_user = await self.session.get(User, actor_id)
        if not actor_user:
            raise AuthorizationException(
                "The authenticated administrator account could not be resolved. Refresh the session and try again.",
                code="ACTOR_NOT_FOUND",
            )

        # Validate role exists and is ACTIVE
        role = await self.role_repo.get_by_id(data.role_id)
        if not role:
            raise RoleNotFoundError(f"Role with ID '{data.role_id}' not found")

        if role.status != "ACTIVE":
            raise AccessControlException(
                f"Role '{role.code}' is currently '{role.status}' and cannot be assigned. Only ACTIVE roles may be assigned.",
                code="ROLE_NOT_ACTIVE",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        if role.code == "EXECUTIVE":
            now = datetime.now(timezone.utc)
            admin_assignment = await self.session.execute(
                select(UserRoleAssignment.id)
                .join(Role, Role.id == UserRoleAssignment.role_id)
                .where(
                    UserRoleAssignment.user_id == actor_id,
                    UserRoleAssignment.status == "ACTIVE",
                    UserRoleAssignment.scope_type == "UNIVERSITY",
                    UserRoleAssignment.valid_from <= now,
                    or_(
                        UserRoleAssignment.valid_to.is_(None),
                        UserRoleAssignment.valid_to >= now,
                    ),
                    Role.code == "SYSTEM_ADMIN",
                    Role.status == "ACTIVE",
                )
                .limit(1)
            )
            if admin_assignment.scalar_one_or_none() is None:
                raise AuthorizationException(
                    "Only a university-scoped System Admin can assign the Executive role."
                )

        separate_account_roles = {"SYSTEM_ADMIN", "EXECUTIVE", "DEAN", "HOD"}
        if role.code in separate_account_roles:
            now = datetime.now(timezone.utc)
            conflicting_assignment = await self.session.execute(
                select(Role.code)
                .join(UserRoleAssignment, UserRoleAssignment.role_id == Role.id)
                .where(
                    UserRoleAssignment.user_id == data.user_id,
                    UserRoleAssignment.status == "ACTIVE",
                    UserRoleAssignment.valid_from <= now,
                    or_(
                        UserRoleAssignment.valid_to.is_(None),
                        UserRoleAssignment.valid_to >= now,
                    ),
                    Role.status == "ACTIVE",
                    Role.code.in_(separate_account_roles),
                    Role.code != role.code,
                )
                .limit(1)
            )
            conflicting_role_code = conflicting_assignment.scalar_one_or_none()
            if conflicting_role_code:
                raise ConflictException(
                    f"{role.code} and {conflicting_role_code} must use separate user accounts."
                )

        if role.code == "EXECUTIVE" and (
            data.scope_type != "UNIVERSITY" or data.scope_unit_id is not None
        ):
            raise InvalidScopeError("Executive role assignments must use UNIVERSITY scope.")

        # Validate scope configuration
        if data.scope_type in ("UNIVERSITY", "PERSONAL"):
            if data.scope_unit_id is not None:
                raise InvalidScopeError(f"scope_unit_id must be None for {data.scope_type} scope")
        else:
            if data.scope_unit_id is None:
                raise InvalidScopeError(f"scope_unit_id is required for {data.scope_type} scope")

            unit = await self.session.get(OrganizationalUnit, data.scope_unit_id)
            if not unit:
                raise InvalidScopeError(f"Organizational unit with ID '{data.scope_unit_id}' not found")
            if unit.status.lower() != "active":
                raise InvalidScopeError(f"Organizational unit '{unit.code}' is inactive and cannot receive assignments")

            # Validate unit type compatibility
            if data.scope_type == "SCHOOL" and unit.unit_type != "SCHOOL":
                raise InvalidScopeError(
                    f"Scope unit '{unit.code}' is of type '{unit.unit_type}', expected 'SCHOOL'"
                )
            elif data.scope_type == "DEPARTMENT" and unit.unit_type != "DEPARTMENT":
                raise InvalidScopeError(
                    f"Scope unit '{unit.code}' is of type '{unit.unit_type}', expected 'DEPARTMENT'"
                )
            elif data.scope_type == "FUNCTIONAL_UNIT" and unit.unit_type not in (
                "FUNCTIONAL_UNIT",
                "ADMINISTRATIVE_UNIT",
                "SUPPORT_UNIT",
                "RESEARCH_CENTRE",
            ):
                raise InvalidScopeError(
                    f"Scope unit '{unit.code}' is of type '{unit.unit_type}', expected a functional or administrative unit"
                )

        replaceable_role_codes = {"FACULTY", "HOD", "DEAN", "COE"}
        for assignment_id in data.replace_assignment_ids:
            previous = await self.assignment_repo.get_by_id(assignment_id)
            if not previous:
                raise RoleAssignmentNotFoundError(f"Role assignment with ID '{assignment_id}' not found")
            if (
                previous.user_id != data.user_id
            ):
                raise InvalidScopeError("Only role assignments belonging to the target user can be replaced")
            if previous.status != "ACTIVE":
                raise AccessControlException(
                    "Only active role assignments can be replaced.",
                    code="ROLE_ASSIGNMENT_NOT_ACTIVE",
                    status_code=status.HTTP_409_CONFLICT,
                )
            previous_role_code = previous.role.code if previous.role else None
            same_target_assignment = (
                previous.role_id == data.role_id
                and previous.scope_type == data.scope_type
                and previous.scope_unit_id == data.scope_unit_id
            )
            if previous_role_code not in replaceable_role_codes or same_target_assignment:
                raise InvalidScopeError("Only a different faculty, HOD, Dean, or COE role can be replaced")

            await self.revoke_assignment(
                assignment_id=assignment_id,
                reason="Replaced by an updated role assignment",
                actor_id=actor_id,
            )

        # Check duplicate active assignment
        existing = await self.assignment_repo.get_active_assignment(
            user_id=data.user_id,
            role_id=data.role_id,
            scope_type=data.scope_type,
            scope_unit_id=data.scope_unit_id,
        )
        if existing:
            if data.replace_assignment_ids:
                return self._to_response(existing)
            raise DuplicateAssignmentError(
                f"User already holds an active assignment for role '{role.code}' with {data.scope_type} scope"
            )

        # Stage 4.4 Separation of Duties (SoD) Matrix Enforcement
        role_perm_codes = [
            assoc.permission.code
            for assoc in role.permissions_association
            if assoc.permission and assoc.permission.is_active
        ]
        if role_perm_codes:
            from app.platform.access_control.sod_delegation_service import SoDService
            try:
                await SoDService(self.session).assert_no_sod_conflict(
                    user_id=data.user_id,
                    candidate_permissions=role_perm_codes,
                    scope_type=data.scope_type,
                    scope_unit_id=data.scope_unit_id,
                    context="ASSIGN_ROLE",
                )
            except SoDConflictError as exc:
                if not data.allow_sod_override:
                    raise

                override_auth = await ScopeResolverService(self.session).is_authorized(
                    actor_id,
                    "access:role:manage",
                )
                if not override_auth.allowed:
                    raise AuthorizationException(
                        "Only an administrator with role-management authority may override a Separation of Duties conflict.",
                        code="SOD_OVERRIDE_NOT_AUTHORIZED",
                    ) from exc

                AccessControlAuditEvent.sod_conflict_overridden(
                    actor_id=actor_id,
                    user_id=data.user_id,
                    role_code=role.code,
                    scope_type=data.scope_type,
                    scope_unit_id=data.scope_unit_id,
                    conflicts=[str(item) for item in (exc.details or [])],
                    reason=data.sod_override_reason.strip(),
                )

        valid_from = data.valid_from or datetime.now(timezone.utc)
        assignment = UserRoleAssignment(
            user_id=data.user_id,
            role_id=data.role_id,
            scope_type=data.scope_type,
            scope_unit_id=data.scope_unit_id,
            valid_from=valid_from,
            valid_to=data.valid_to,
            status="ACTIVE",
            assigned_by_id=actor_id,
        )
        try:
            created = await self.assignment_repo.create(assignment)
        except IntegrityError:
            await self.session.rollback()

            existing = await self.assignment_repo.get_active_assignment(
                user_id=data.user_id,
                role_id=data.role_id,
                scope_type=data.scope_type,
                scope_unit_id=data.scope_unit_id,
            )
            if existing:
                raise DuplicateAssignmentError(
                    f"User already holds an active assignment for role '{role.code}' with {data.scope_type} scope"
                )

            raise AccessControlException(
                "Role assignment conflicted with an invalid or stale account, role, or organizational scope. Refresh the page and try again.",
                code="ROLE_ASSIGNMENT_CONFLICT",
                status_code=status.HTTP_409_CONFLICT,
            )

        # Atomically increment user's authoritative authz_version & write transactional outbox (Stage 4.3)
        uav_res = await self.session.execute(
            update(User)
            .where(User.id == data.user_id)
            .values(authz_version=User.authz_version + 1)
            .returning(User.authz_version)
        )
        new_uav = uav_res.scalar_one_or_none() or 1
        self.session.add(
            AccessControlOutbox(
                event_type="ASSIGNMENT_CREATED",
                aggregate_type="USER",
                aggregate_id=data.user_id,
                authoritative_version=new_uav,
                payload={"assignment_id": str(created.id), "role_code": role.code},
            )
        )
        await self.session.flush()

        AccessControlAuditEvent.assignment_created(
            created.id,
            data.user_id,
            role.code,
            data.scope_type,
            data.scope_unit_id,
            actor_id,
        )
        # Fetch with eager loaded associations
        reloaded = await self.assignment_repo.get_by_id(created.id)
        return self._to_response(reloaded or created)

    async def revoke_assignment(
        self,
        assignment_id: uuid.UUID,
        reason: str,
        actor_id: uuid.UUID,
    ) -> UserRoleAssignmentResponse:
        assignment = await self.assignment_repo.get_by_id(assignment_id)
        if not assignment:
            raise RoleAssignmentNotFoundError(f"Role assignment with ID '{assignment_id}' not found")

        assignment_uuid = assignment.id
        user_uuid = assignment.user_id
        role_code = assignment.role.code if assignment.role else "UNKNOWN"

        # Invariant 6.1: Protection against self-privilege escalation / modification
        if assignment.user_id == actor_id:
            AccessControlAuditEvent.self_escalation_blocked(actor_id, assignment.role_id, "REVOKE_OWN_ROLE")
            raise SelfPrivilegeEscalationError(
                "Administrators are strictly prohibited from modifying or revoking their own role assignments."
            )

        # Invariant 4.2: Last Administrator Protection (Concurrency-Safe Row Locking)
        if (
            assignment.role
            and assignment.role.code == "SYSTEM_ADMIN"
            and assignment.scope_type == "UNIVERSITY"
            and assignment.status == "ACTIVE"
        ):
            active_admin_count = await self.assignment_repo.lock_and_count_active_by_role_code_and_scope(
                "SYSTEM_ADMIN", "UNIVERSITY"
            )
            if active_admin_count <= 1:
                raise LastAdministratorProtectionError(
                    "Cannot revoke the final remaining active SYSTEM_ADMIN assignment with UNIVERSITY scope."
                )

        assignment.status = "REVOKED"
        assignment.revoked_at = datetime.now(timezone.utc)
        assignment.revocation_reason = reason
        updated = await self.assignment_repo.update(assignment)

        # Atomically increment user's authoritative authz_version & write transactional outbox (Stage 4.3)
        uav_res = await self.session.execute(
            update(User)
            .where(User.id == user_uuid)
            .values(authz_version=User.authz_version + 1)
            .returning(User.authz_version)
        )
        new_uav = uav_res.scalar_one_or_none() or 1
        self.session.add(
            AccessControlOutbox(
                event_type="ASSIGNMENT_REVOKED",
                aggregate_type="USER",
                aggregate_id=user_uuid,
                authoritative_version=new_uav,
                payload={"assignment_id": str(assignment_uuid), "role_code": role_code},
            )
        )
        await self.session.flush()

        AccessControlAuditEvent.assignment_revoked(
            assignment_uuid,
            user_uuid,
            role_code,
            reason,
            actor_id,
        )
        reloaded = await self.assignment_repo.get_by_id(assignment_uuid)
        return self._to_response(reloaded or updated)

    async def get_assignment(self, assignment_id: uuid.UUID) -> UserRoleAssignmentResponse:
        assignment = await self.assignment_repo.get_by_id(assignment_id)
        if not assignment:
            raise RoleAssignmentNotFoundError(f"Role assignment with ID '{assignment_id}' not found")

        assignment_uuid = assignment.id
        user_uuid = assignment.user_id
        role_code = assignment.role.code if assignment.role else "UNKNOWN"
        return self._to_response(assignment)

    async def list_assignments(
        self,
        user_id: Optional[uuid.UUID] = None,
        role_id: Optional[uuid.UUID] = None,
        status_filter: Optional[str] = None,
        scope_type: Optional[str] = None,
        skip: int = 0,
        limit: int = 100,
    ) -> List[UserRoleAssignmentResponse]:
        assignments = await self.assignment_repo.list_assignments(
            user_id=user_id,
            role_id=role_id,
            status=status_filter,
            scope_type=scope_type,
            skip=skip,
            limit=limit,
        )
        return [self._to_response(a) for a in assignments]


# ==============================================================================
# 4. Scope Resolver Service (Stage 4.2 Authorization Engine)
# ==============================================================================

class ScopeResolverService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.assignment_repo = UserRoleAssignmentRepository(session)
        self.delegation_repo = DelegationRepository(session)

    async def resolve_unit_parent_chain(self, unit_id: uuid.UUID) -> List[uuid.UUID]:
        """
        Traverses upward parent chain for an organizational unit or academic entity.
        Returns ordered list of ancestor unit UUIDs.
        """
        ancestors: List[uuid.UUID] = []
        # First check if unit_id is an OrganizationalUnit
        unit = await self.session.get(OrganizationalUnit, unit_id)
        if unit:
            curr = unit.parent_unit_id
            while curr is not None:
                ancestors.append(curr)
                parent_unit = await self.session.get(OrganizationalUnit, curr)
                curr = parent_unit.parent_unit_id if parent_unit else None
            return ancestors

        # Check if unit_id is AcademicProgram
        program = await self.session.get(AcademicProgram, unit_id)
        if program:
            ancestors.append(program.department_id)
            dept = await self.session.get(OrganizationalUnit, program.department_id)
            if dept:
                curr = dept.parent_unit_id
                while curr is not None:
                    ancestors.append(curr)
                    parent_unit = await self.session.get(OrganizationalUnit, curr)
                    curr = parent_unit.parent_unit_id if parent_unit else None
            return ancestors

        # Check if unit_id is AcademicBatch
        batch = await self.session.get(AcademicBatch, unit_id)
        if batch:
            prog = await self.session.get(AcademicProgram, batch.program_id)
            if prog:
                ancestors.append(prog.department_id)
                dept = await self.session.get(OrganizationalUnit, prog.department_id)
                if dept:
                    curr = dept.parent_unit_id
                    while curr is not None:
                        ancestors.append(curr)
                        parent_unit = await self.session.get(OrganizationalUnit, curr)
                        curr = parent_unit.parent_unit_id if parent_unit else None
            return ancestors

        # Check if unit_id is Section
        section = await self.session.get(Section, unit_id)
        if section:
            prog = await self.session.get(AcademicProgram, section.program_id)
            if prog:
                ancestors.append(prog.department_id)
                dept = await self.session.get(OrganizationalUnit, prog.department_id)
                if dept:
                    curr = dept.parent_unit_id
                    while curr is not None:
                        ancestors.append(curr)
                        parent_unit = await self.session.get(OrganizationalUnit, curr)
                        curr = parent_unit.parent_unit_id if parent_unit else None
            return ancestors

        return ancestors

    async def is_authorized(
        self,
        user_id: uuid.UUID,
        permission_code: str,
        target_unit_id: Optional[uuid.UUID] = None,
        target_user_id: Optional[uuid.UUID] = None,
    ) -> ScopeCheckResponse:
        active_assignments = await self.assignment_repo.list_active_by_user_id(user_id)
        active_delegations = await self.delegation_repo.list_active_by_delegatee(user_id)

        # Filter assignments that contain this permission
        matching_assignments: List[UserRoleAssignment] = []
        for assignment in active_assignments:
            if not assignment.role or assignment.role.status != "ACTIVE":
                continue
            for assoc in assignment.role.permissions_association:
                if assoc.permission and assoc.permission.is_active and assoc.permission.code == permission_code:
                    matching_assignments.append(assignment)
                    break

        # Filter active non-expired delegations that explicitly transfer this permission
        matching_delegations = []
        for deleg in active_delegations:
            if not deleg.role or deleg.role.status != "ACTIVE":
                continue
            if permission_code in (deleg.delegated_permissions or []):
                # Verify permission is still active on the underlying role
                is_perm_active = any(
                    assoc.permission and assoc.permission.is_active and assoc.permission.code == permission_code
                    for assoc in deleg.role.permissions_association
                )
                if is_perm_active:
                    matching_delegations.append(deleg)

        if not matching_assignments and not matching_delegations:
            reason = f"User has no active role or delegation conferring permission '{permission_code}'"
            AccessControlAuditEvent.scope_access_evaluated(user_id, permission_code, target_unit_id, False, reason)
            return ScopeCheckResponse(allowed=False, reason=reason)

        # Target unit details if provided
        target_unit: Optional[OrganizationalUnit] = None
        target_is_functional_unit = False
        if target_unit_id:
            target_unit = await self.session.get(OrganizationalUnit, target_unit_id)
            if target_unit and target_unit.unit_type in ("FUNCTIONAL_UNIT", "ADMINISTRATIVE_UNIT", "SUPPORT_UNIT", "RESEARCH_CENTRE"):
                target_is_functional_unit = True

        # Precompute ancestor units if target_unit_id is provided
        ancestor_unit_ids: List[uuid.UUID] = []
        if target_unit_id:
            ancestor_unit_ids = await self.resolve_unit_parent_chain(target_unit_id)

        def _evaluate_grant_scope(
            *,
            grant_id: uuid.UUID,
            scope_type: str,
            scope_unit_id: Optional[uuid.UUID],
            scope_unit_code: Optional[str],
            source_label: str,
        ) -> Optional[ScopeCheckResponse]:
            if scope_type == "UNIVERSITY":
                reason = f"Permitted by institutional UNIVERSITY scope ({source_label})"
                AccessControlAuditEvent.scope_access_evaluated(user_id, permission_code, target_unit_id, True, reason)
                return ScopeCheckResponse(
                    allowed=True,
                    reason=reason,
                    matched_assignment_id=grant_id,
                    effective_scope="UNIVERSITY",
                )

            if scope_type in ("PERSONAL", "SCOPE_SELF"):
                if target_user_id is not None and target_user_id == user_id:
                    reason = f"Permitted by {scope_type} scope for own identity records ({source_label})"
                    AccessControlAuditEvent.scope_access_evaluated(user_id, permission_code, target_unit_id, True, reason)
                    return ScopeCheckResponse(
                        allowed=True,
                        reason=reason,
                        matched_assignment_id=grant_id,
                        effective_scope=scope_type,
                    )
                return None

            if scope_type == "FUNCTIONAL_UNIT":
                if target_unit_id is not None and scope_unit_id == target_unit_id:
                    unit_label = scope_unit_code or str(scope_unit_id)
                    reason = f"Permitted by FUNCTIONAL_UNIT scope for unit '{unit_label}' ({source_label})"
                    AccessControlAuditEvent.scope_access_evaluated(user_id, permission_code, target_unit_id, True, reason)
                    return ScopeCheckResponse(
                        allowed=True,
                        reason=reason,
                        matched_assignment_id=grant_id,
                        effective_scope="FUNCTIONAL_UNIT",
                    )
                return None

            if scope_type in ("SCHOOL", "DEPARTMENT", "PROGRAM", "BATCH", "SECTION") and target_unit_id is not None:
                unit_label = scope_unit_code or str(scope_unit_id)
                if scope_unit_id == target_unit_id:
                    reason = f"Permitted by direct {scope_type} scope match on '{unit_label}' ({source_label})"
                    AccessControlAuditEvent.scope_access_evaluated(user_id, permission_code, target_unit_id, True, reason)
                    return ScopeCheckResponse(
                        allowed=True,
                        reason=reason,
                        matched_assignment_id=grant_id,
                        effective_scope=scope_type,
                    )
                if not target_is_functional_unit and scope_unit_id in ancestor_unit_ids:
                    reason = f"Permitted via downward academic inheritance from {scope_type} '{unit_label}' ({source_label})"
                    AccessControlAuditEvent.scope_access_evaluated(user_id, permission_code, target_unit_id, True, reason)
                    return ScopeCheckResponse(
                        allowed=True,
                        reason=reason,
                        matched_assignment_id=grant_id,
                        effective_scope=scope_type,
                    )
            return None

        for assignment in matching_assignments:
            res = _evaluate_grant_scope(
                grant_id=assignment.id,
                scope_type=assignment.scope_type,
                scope_unit_id=assignment.scope_unit_id,
                scope_unit_code=assignment.scope_unit.code if assignment.scope_unit else None,
                source_label="assignment",
            )
            if res is not None:
                return res

        for deleg in matching_delegations:
            res = _evaluate_grant_scope(
                grant_id=deleg.id,
                scope_type=deleg.scope_type,
                scope_unit_id=deleg.scope_unit_id,
                scope_unit_code=deleg.scope_unit.code if deleg.scope_unit else None,
                source_label="delegation",
            )
            if res is not None:
                return res

        reason = "Target organizational unit or resource is outside the user's authorized scope"
        AccessControlAuditEvent.scope_access_evaluated(user_id, permission_code, target_unit_id, False, reason)
        return ScopeCheckResponse(allowed=False, reason=reason)

    async def get_effective_user_scopes(self, user_id: uuid.UUID) -> UserEffectiveScopesResponse:
        active_assignments = await self.assignment_repo.list_active_by_user_id(user_id)

        perm_map: Dict[str, EffectivePermissionItem] = {}
        for assignment in active_assignments:
            if not assignment.role or assignment.role.status != "ACTIVE":
                continue

            scope_item = EffectiveScopeItem(
                assignment_id=assignment.id,
                role_code=assignment.role.code,
                scope_type=assignment.scope_type,
                scope_unit_id=assignment.scope_unit_id,
                scope_unit_code=assignment.scope_unit.code if assignment.scope_unit else None,
                scope_unit_name=assignment.scope_unit.name if assignment.scope_unit else None,
                valid_to=assignment.valid_to,
            )

            for assoc in assignment.role.permissions_association:
                perm = assoc.permission
                if not perm or not perm.is_active:
                    continue

                if perm.code not in perm_map:
                    perm_map[perm.code] = EffectivePermissionItem(
                        permission_code=perm.code,
                        domain=perm.domain,
                        resource=perm.resource,
                        action=perm.action,
                        risk_level=perm.risk_level,
                        scopes=[],
                    )
                perm_map[perm.code].scopes.append(scope_item)

        active_delegations = await self.delegation_repo.list_active_by_delegatee(user_id)
        for deleg in active_delegations:
            if not deleg.role or deleg.role.status != "ACTIVE":
                continue
            scope_item = EffectiveScopeItem(
                assignment_id=deleg.id,
                role_code=f"{deleg.role.code} (DELEGATED)",
                scope_type=deleg.scope_type,
                scope_unit_id=deleg.scope_unit_id,
                scope_unit_code=deleg.scope_unit.code if deleg.scope_unit else None,
                scope_unit_name=deleg.scope_unit.name if deleg.scope_unit else None,
                valid_to=deleg.valid_to,
            )
            for assoc in deleg.role.permissions_association:
                perm = assoc.permission
                if not perm or not perm.is_active or perm.code not in (deleg.delegated_permissions or []):
                    continue
                if perm.code not in perm_map:
                    perm_map[perm.code] = EffectivePermissionItem(
                        permission_code=perm.code,
                        domain=perm.domain,
                        resource=perm.resource,
                        action=perm.action,
                        risk_level=perm.risk_level,
                        scopes=[],
                    )
                perm_map[perm.code].scopes.append(scope_item)

        return UserEffectiveScopesResponse(
            user_id=user_id,
            effective_permissions=list(perm_map.values()),
        )

