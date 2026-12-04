import uuid
from datetime import datetime, timezone
from typing import List, Optional
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.platform.access_control.models import (
    AccessControlAuditEventRecord,
    ApprovalRequest,
    Delegation,
    NetworkZone,
    Permission,
    Policy,
    PolicyVersionHistory,
    Role,
    RolePermission,
    RoleVersionHistory,
    SoDConflictRule,
    UserRoleAssignment,
)


# ==============================================================================
# 1. Permission Repository
# ==============================================================================

class PermissionRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_by_id(self, permission_id: uuid.UUID) -> Optional[Permission]:
        stmt = select(Permission).where(Permission.id == permission_id)
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def get_by_code(self, code: str) -> Optional[Permission]:
        stmt = select(Permission).where(Permission.code == code)
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def get_by_codes(self, codes: List[str]) -> List[Permission]:
        if not codes:
            return []
        stmt = select(Permission).where(Permission.code.in_(codes))
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def list_permissions(
        self,
        domain: Optional[str] = None,
        action: Optional[str] = None,
        risk_level: Optional[str] = None,
        is_active: Optional[bool] = None,
        skip: int = 0,
        limit: int = 100,
    ) -> List[Permission]:
        stmt = select(Permission)
        if domain:
            stmt = stmt.where(Permission.domain == domain)
        if action:
            stmt = stmt.where(Permission.action == action)
        if risk_level:
            stmt = stmt.where(Permission.risk_level == risk_level)
        if is_active is not None:
            stmt = stmt.where(Permission.is_active == is_active)

        stmt = stmt.order_by(Permission.code.asc()).offset(skip).limit(limit)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def create(self, permission: Permission) -> Permission:
        self.session.add(permission)
        await self.session.flush()
        await self.session.refresh(permission)
        return permission

    async def update(self, permission: Permission) -> Permission:
        await self.session.flush()
        await self.session.refresh(permission)
        return permission


# ==============================================================================
# 2. Role Repository
# ==============================================================================

class RoleRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_by_id(self, role_id: uuid.UUID) -> Optional[Role]:
        stmt = (
            select(Role)
            .options(
                selectinload(Role.permissions_association).selectinload(RolePermission.permission)
            )
            .where(Role.id == role_id)
        )
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def get_by_code(self, code: str) -> Optional[Role]:
        stmt = (
            select(Role)
            .options(
                selectinload(Role.permissions_association).selectinload(RolePermission.permission)
            )
            .where(Role.code == code)
        )
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def list_roles(
        self,
        status: Optional[str] = None,
        is_system: Optional[bool] = None,
        skip: int = 0,
        limit: int = 100,
    ) -> List[Role]:
        stmt = select(Role).options(
            selectinload(Role.permissions_association).selectinload(RolePermission.permission)
        )
        if status:
            stmt = stmt.where(Role.status == status)
        if is_system is not None:
            stmt = stmt.where(Role.is_system == is_system)

        stmt = stmt.order_by(Role.code.asc()).offset(skip).limit(limit)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def create(self, role: Role) -> Role:
        self.session.add(role)
        await self.session.flush()
        await self.session.refresh(role)
        return role

    async def update(self, role: Role) -> Role:
        await self.session.flush()
        await self.session.refresh(role)
        return role

    async def delete(self, role: Role) -> None:
        await self.session.delete(role)
        await self.session.flush()

    async def set_permissions(
        self,
        role_id: uuid.UUID,
        permissions: List[Permission],
        granted_by_id: Optional[uuid.UUID] = None,
    ) -> None:
        stmt = delete(RolePermission).where(RolePermission.role_id == role_id)
        await self.session.execute(stmt)

        for perm in permissions:
            mapping = RolePermission(
                role_id=role_id,
                permission_id=perm.id,
                granted_by_id=granted_by_id,
            )
            self.session.add(mapping)
        await self.session.flush()


# ==============================================================================
# 3. Role Version History Repository
# ==============================================================================

class RoleVersionHistoryRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(self, history: RoleVersionHistory) -> RoleVersionHistory:
        self.session.add(history)
        await self.session.flush()
        await self.session.refresh(history)
        return history

    async def list_by_role_id(self, role_id: uuid.UUID) -> List[RoleVersionHistory]:
        stmt = (
            select(RoleVersionHistory)
            .where(RoleVersionHistory.role_id == role_id)
            .order_by(RoleVersionHistory.version.desc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())


# ==============================================================================
# 4. User Role Assignment Repository (Stage 4.2)
# ==============================================================================

class UserRoleAssignmentRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_by_id(self, assignment_id: uuid.UUID) -> Optional[UserRoleAssignment]:
        stmt = (
            select(UserRoleAssignment)
            .options(
                selectinload(UserRoleAssignment.role)
                .selectinload(Role.permissions_association)
                .selectinload(RolePermission.permission),
                selectinload(UserRoleAssignment.user),
                selectinload(UserRoleAssignment.scope_unit),
            )
            .where(UserRoleAssignment.id == assignment_id)
        )
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def get_active_assignment(
        self,
        user_id: uuid.UUID,
        role_id: uuid.UUID,
        scope_type: str,
        scope_unit_id: Optional[uuid.UUID],
    ) -> Optional[UserRoleAssignment]:
        stmt = select(UserRoleAssignment).where(
            UserRoleAssignment.user_id == user_id,
            UserRoleAssignment.role_id == role_id,
            UserRoleAssignment.scope_type == scope_type,
            UserRoleAssignment.status == "ACTIVE",
        )
        if scope_unit_id is None:
            stmt = stmt.where(UserRoleAssignment.scope_unit_id.is_(None))
        else:
            stmt = stmt.where(UserRoleAssignment.scope_unit_id == scope_unit_id)

        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def list_active_by_user_id(self, user_id: uuid.UUID) -> List[UserRoleAssignment]:
        now = datetime.now(timezone.utc)
        stmt = (
            select(UserRoleAssignment)
            .options(
                selectinload(UserRoleAssignment.role)
                .selectinload(Role.permissions_association)
                .selectinload(RolePermission.permission),
                selectinload(UserRoleAssignment.user),
                selectinload(UserRoleAssignment.scope_unit),
            )
            .where(
                UserRoleAssignment.user_id == user_id,
                UserRoleAssignment.status == "ACTIVE",
                UserRoleAssignment.valid_from <= now,
                (UserRoleAssignment.valid_to.is_(None) | (UserRoleAssignment.valid_to >= now)),
            )
            .order_by(UserRoleAssignment.created_at.desc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def list_assignments(
        self,
        user_id: Optional[uuid.UUID] = None,
        role_id: Optional[uuid.UUID] = None,
        status: Optional[str] = None,
        scope_type: Optional[str] = None,
        skip: int = 0,
        limit: int = 100,
    ) -> List[UserRoleAssignment]:
        stmt = (
            select(UserRoleAssignment)
            .options(
                selectinload(UserRoleAssignment.role)
                .selectinload(Role.permissions_association)
                .selectinload(RolePermission.permission),
                selectinload(UserRoleAssignment.user),
                selectinload(UserRoleAssignment.scope_unit),
            )
        )
        if user_id:
            stmt = stmt.where(UserRoleAssignment.user_id == user_id)
        if role_id:
            stmt = stmt.where(UserRoleAssignment.role_id == role_id)
        if status:
            stmt = stmt.where(UserRoleAssignment.status == status)
        if scope_type:
            stmt = stmt.where(UserRoleAssignment.scope_type == scope_type)

        stmt = stmt.order_by(UserRoleAssignment.created_at.desc()).offset(skip).limit(limit)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def create(self, assignment: UserRoleAssignment) -> UserRoleAssignment:
        self.session.add(assignment)
        await self.session.flush()
        await self.session.refresh(assignment)
        return assignment

    async def update(self, assignment: UserRoleAssignment) -> UserRoleAssignment:
        await self.session.flush()
        await self.session.refresh(assignment)
        return assignment

    async def count_active_by_role_code_and_scope(
        self,
        role_code: str,
        scope_type: str,
    ) -> int:
        now = datetime.now(timezone.utc)
        stmt = (
            select(func.count(UserRoleAssignment.id))
            .join(Role, UserRoleAssignment.role_id == Role.id)
            .where(
                Role.code == role_code,
                UserRoleAssignment.scope_type == scope_type,
                UserRoleAssignment.status == "ACTIVE",
                UserRoleAssignment.valid_from <= now,
                (UserRoleAssignment.valid_to.is_(None) | (UserRoleAssignment.valid_to >= now)),
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar() or 0

    async def lock_and_count_active_by_role_code_and_scope(
        self,
        role_code: str,
        scope_type: str,
    ) -> int:
        """
        Concurrency-safe row-level locking for critical role governance (Last Administrator Protection).
        Acquires exclusive FOR UPDATE row locks on the Role template and all active assignments
        to serialize concurrent revocation transactions and eliminate race conditions.
        """
        now = datetime.now(timezone.utc)
        # 1. Lock the Role row to serialize concurrent operations on this role
        role_lock_stmt = select(Role.id).where(Role.code == role_code).with_for_update()
        await self.session.execute(role_lock_stmt)

        # 2. Lock and count the active assignments
        stmt = (
            select(UserRoleAssignment.id)
            .join(Role, UserRoleAssignment.role_id == Role.id)
            .where(
                Role.code == role_code,
                UserRoleAssignment.scope_type == scope_type,
                UserRoleAssignment.status == "ACTIVE",
                UserRoleAssignment.valid_from <= now,
                (UserRoleAssignment.valid_to.is_(None) | (UserRoleAssignment.valid_to >= now)),
            )
            .with_for_update()
        )
        result = await self.session.execute(stmt)
        locked_ids = result.scalars().all()
        return len(locked_ids)


# ==============================================================================
# 5. Policy, Policy History, NetworkZone & Audit Repositories (Stage 4.3)
# ==============================================================================

class PolicyRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_by_id(self, policy_id: uuid.UUID) -> Optional[Policy]:
        stmt = select(Policy).where(Policy.id == policy_id)
        return (await self.session.execute(stmt)).scalars().first()

    async def get_by_code(self, code: str) -> Optional[Policy]:
        stmt = select(Policy).where(Policy.code == code)
        return (await self.session.execute(stmt)).scalars().first()

    async def list_policies(
        self,
        *,
        status: Optional[str] = None,
        target_action: Optional[str] = None,
        target_resource_type: Optional[str] = None,
        skip: int = 0,
        limit: int = 100,
    ) -> List[Policy]:
        stmt = select(Policy)
        if status:
            stmt = stmt.where(Policy.status == status)
        if target_action:
            stmt = stmt.where(Policy.target_action == target_action)
        if target_resource_type:
            stmt = stmt.where(Policy.target_resource_type == target_resource_type)
        stmt = stmt.order_by(Policy.code.asc()).offset(skip).limit(limit)
        return list((await self.session.execute(stmt)).scalars().all())

    async def get_active_policies_for_action_resource(
        self,
        action: str,
        resource_type: str,
    ) -> List[Policy]:
        stmt = (
            select(Policy)
            .where(
                Policy.status == "ACTIVE",
                Policy.target_action == action,
                Policy.target_resource_type == resource_type.upper(),
            )
            .order_by(Policy.code.asc())
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def create(self, policy: Policy) -> Policy:
        self.session.add(policy)
        await self.session.flush()
        await self.session.refresh(policy)
        return policy

    async def update(self, policy: Policy) -> Policy:
        await self.session.flush()
        await self.session.refresh(policy)
        return policy


class PolicyVersionHistoryRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(self, entry: PolicyVersionHistory) -> PolicyVersionHistory:
        self.session.add(entry)
        await self.session.flush()
        await self.session.refresh(entry)
        return entry

    async def list_by_policy_id(self, policy_id: uuid.UUID) -> List[PolicyVersionHistory]:
        stmt = (
            select(PolicyVersionHistory)
            .where(PolicyVersionHistory.policy_id == policy_id)
            .order_by(PolicyVersionHistory.version.desc())
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def get_version(self, policy_id: uuid.UUID, version: int) -> Optional[PolicyVersionHistory]:
        stmt = select(PolicyVersionHistory).where(
            PolicyVersionHistory.policy_id == policy_id,
            PolicyVersionHistory.version == version,
        )
        return (await self.session.execute(stmt)).scalars().first()


class NetworkZoneRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_by_id(self, zone_id: uuid.UUID) -> Optional[NetworkZone]:
        stmt = select(NetworkZone).where(NetworkZone.id == zone_id)
        return (await self.session.execute(stmt)).scalars().first()

    async def get_by_code(self, zone_code: str) -> Optional[NetworkZone]:
        stmt = select(NetworkZone).where(NetworkZone.zone_code == zone_code)
        return (await self.session.execute(stmt)).scalars().first()

    async def list_zones(self, verification_status: Optional[str] = None) -> List[NetworkZone]:
        stmt = select(NetworkZone)
        if verification_status:
            stmt = stmt.where(NetworkZone.verification_status == verification_status)
        stmt = stmt.order_by(NetworkZone.zone_code.asc())
        return list((await self.session.execute(stmt)).scalars().all())

    async def create(self, zone: NetworkZone) -> NetworkZone:
        self.session.add(zone)
        await self.session.flush()
        await self.session.refresh(zone)
        return zone

    async def update(self, zone: NetworkZone) -> NetworkZone:
        await self.session.flush()
        await self.session.refresh(zone)
        return zone


class AccessControlAuditRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(self, record: AccessControlAuditEventRecord) -> AccessControlAuditEventRecord:
        self.session.add(record)
        await self.session.flush()
        return record

    async def list_events(
        self,
        *,
        subject_id: Optional[uuid.UUID] = None,
        decision: Optional[str] = None,
        action: Optional[str] = None,
        skip: int = 0,
        limit: int = 100,
    ) -> List[AccessControlAuditEventRecord]:
        stmt = select(AccessControlAuditEventRecord)
        if subject_id:
            stmt = stmt.where(AccessControlAuditEventRecord.subject_id == subject_id)
        if decision:
            stmt = stmt.where(AccessControlAuditEventRecord.decision == decision)
        if action:
            stmt = stmt.where(AccessControlAuditEventRecord.action == action)
        stmt = stmt.order_by(AccessControlAuditEventRecord.occurred_at.desc()).offset(skip).limit(limit)
        return list((await self.session.execute(stmt)).scalars().all())


# ==============================================================================
# 6. SoD Rules, Approval Requests & Delegations Repositories (Stage 4.4)
# ==============================================================================

class SoDConflictRuleRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_by_code(self, rule_code: str) -> Optional[SoDConflictRule]:
        stmt = select(SoDConflictRule).where(SoDConflictRule.rule_code == rule_code)
        return (await self.session.execute(stmt)).scalars().first()

    async def list_rules(self, is_active: Optional[bool] = None) -> List[SoDConflictRule]:
        stmt = select(SoDConflictRule)
        if is_active is not None:
            stmt = stmt.where(SoDConflictRule.is_active == is_active)
        stmt = stmt.order_by(SoDConflictRule.rule_code.asc())
        return list((await self.session.execute(stmt)).scalars().all())

    async def create(self, rule: SoDConflictRule) -> SoDConflictRule:
        self.session.add(rule)
        await self.session.flush()
        await self.session.refresh(rule)
        return rule


class ApprovalRequestRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_by_id(self, request_id: uuid.UUID) -> Optional[ApprovalRequest]:
        stmt = select(ApprovalRequest).where(ApprovalRequest.id == request_id)
        return (await self.session.execute(stmt)).scalars().first()

    async def list_requests(
        self,
        *,
        requester_id: Optional[uuid.UUID] = None,
        approval_status: Optional[str] = None,
        skip: int = 0,
        limit: int = 100,
    ) -> List[ApprovalRequest]:
        stmt = select(ApprovalRequest)
        if requester_id:
            stmt = stmt.where(ApprovalRequest.requester_id == requester_id)
        if approval_status:
            stmt = stmt.where(ApprovalRequest.approval_status == approval_status)
        stmt = stmt.order_by(ApprovalRequest.requested_at.desc()).offset(skip).limit(limit)
        return list((await self.session.execute(stmt)).scalars().all())

    async def create(self, req: ApprovalRequest) -> ApprovalRequest:
        self.session.add(req)
        await self.session.flush()
        await self.session.refresh(req)
        return req

    async def update(self, req: ApprovalRequest) -> ApprovalRequest:
        await self.session.flush()
        await self.session.refresh(req)
        return req


class DelegationRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_by_id(self, delegation_id: uuid.UUID) -> Optional[Delegation]:
        stmt = (
            select(Delegation)
            .options(
                selectinload(Delegation.role)
                .selectinload(Role.permissions_association)
                .selectinload(RolePermission.permission),
                selectinload(Delegation.scope_unit),
            )
            .where(Delegation.id == delegation_id)
        )
        return (await self.session.execute(stmt)).scalars().first()

    async def list_active_by_delegatee(
        self,
        delegatee_id: uuid.UUID,
        now_utc: Optional[datetime] = None,
    ) -> List[Delegation]:
        now = now_utc or datetime.now(timezone.utc)
        stmt = (
            select(Delegation)
            .options(
                selectinload(Delegation.role)
                .selectinload(Role.permissions_association)
                .selectinload(RolePermission.permission),
                selectinload(Delegation.scope_unit),
            )
            .where(
                Delegation.delegatee_id == delegatee_id,
                Delegation.status == "ACTIVE",
                Delegation.valid_from <= now,
                Delegation.valid_to > now,
            )
            .order_by(Delegation.created_at.desc())
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def list_delegations(
        self,
        *,
        delegator_id: Optional[uuid.UUID] = None,
        delegatee_id: Optional[uuid.UUID] = None,
        status: Optional[str] = None,
        skip: int = 0,
        limit: int = 100,
    ) -> List[Delegation]:
        stmt = select(Delegation).options(
            selectinload(Delegation.role),
            selectinload(Delegation.scope_unit),
        )
        if delegator_id:
            stmt = stmt.where(Delegation.delegator_id == delegator_id)
        if delegatee_id:
            stmt = stmt.where(Delegation.delegatee_id == delegatee_id)
        if status:
            stmt = stmt.where(Delegation.status == status)
        stmt = stmt.order_by(Delegation.created_at.desc()).offset(skip).limit(limit)
        return list((await self.session.execute(stmt)).scalars().all())

    async def create(self, delegation: Delegation) -> Delegation:
        self.session.add(delegation)
        await self.session.flush()
        await self.session.refresh(delegation)
        return delegation

    async def update(self, delegation: Delegation) -> Delegation:
        await self.session.flush()
        await self.session.refresh(delegation)
        return delegation

