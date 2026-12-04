import uuid
from datetime import datetime, timezone
from typing import Dict, Iterable, List, Optional, Set, Tuple
from fastapi import status
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictException, NotFoundException
from app.platform.access_control.events import AccessControlAuditEvent
from app.platform.access_control.exceptions import (
    AccessControlException,
    ApprovalRequestNotFoundError,
    DelegationContainmentError,
    DelegationNotFoundError,
    InvalidScopeError,
    PermissionNotFoundError,
    RoleAssignmentNotFoundError,
    SelfPrivilegeEscalationError,
    SoDConflictError,
    SubDelegationProhibitedError,
    TwoPersonQuorumViolationError,
)
from app.platform.access_control.models import (
    AccessControlOutbox,
    ApprovalRequest,
    Delegation,
    SoDConflictRule,
    UserRoleAssignment,
)
from app.platform.access_control.repositories import (
    ApprovalRequestRepository,
    DelegationRepository,
    SoDConflictRuleRepository,
    UserRoleAssignmentRepository,
)
from app.platform.access_control.schemas import (
    ApprovalActionRequest,
    ApprovalRequestCreate,
    ApprovalRequestResponse,
    DelegationCreate,
    DelegationResponse,
    SoDCheckResponse,
    SoDConflictRuleCreate,
    SoDConflictRuleResponse,
)
from app.platform.identity.models import User
from app.platform.organization.models import OrganizationalUnit


# ==============================================================================
# Scope Containment & Overlap Helpers
# ==============================================================================

async def get_ancestor_chain(session: AsyncSession, unit_id: Optional[uuid.UUID]) -> List[uuid.UUID]:
    if unit_id is None:
        return []
    ancestors: List[uuid.UUID] = []
    unit = await session.get(OrganizationalUnit, unit_id)
    if not unit:
        return ancestors
    curr = unit.parent_unit_id
    while curr is not None:
        ancestors.append(curr)
        parent = await session.get(OrganizationalUnit, curr)
        curr = parent.parent_unit_id if parent else None
    return ancestors


async def scopes_overlap(
    session: AsyncSession,
    scope_a_type: str,
    scope_a_unit_id: Optional[uuid.UUID],
    scope_b_type: str,
    scope_b_unit_id: Optional[uuid.UUID],
) -> bool:
    """
    Returns True if two scopes can apply to at least one common organizational resource.
    - UNIVERSITY overlaps with everything except PERSONAL-only isolation (Wait: UNIVERSITY can touch all units).
    - PERSONAL overlaps with PERSONAL.
    - FUNCTIONAL_UNIT overlaps only with exact same FUNCTIONAL_UNIT or UNIVERSITY.
    - Academic line scopes overlap if same unit or one is an ancestor of the other.
    """
    if scope_a_type == "UNIVERSITY" or scope_b_type == "UNIVERSITY":
        return True
    if scope_a_type == "PERSONAL" and scope_b_type == "PERSONAL":
        return True
    if scope_a_type == "PERSONAL" or scope_b_type == "PERSONAL":
        return False
    if scope_a_unit_id is None or scope_b_unit_id is None:
        return False
    if scope_a_unit_id == scope_b_unit_id:
        return True
    if scope_a_type == "FUNCTIONAL_UNIT" or scope_b_type == "FUNCTIONAL_UNIT":
        return False
    ancestors_a = await get_ancestor_chain(session, scope_a_unit_id)
    if scope_b_unit_id in ancestors_a:
        return True
    ancestors_b = await get_ancestor_chain(session, scope_b_unit_id)
    if scope_a_unit_id in ancestors_b:
        return True
    return False


async def scope_contains(
    session: AsyncSession,
    parent_type: str,
    parent_unit_id: Optional[uuid.UUID],
    child_type: str,
    child_unit_id: Optional[uuid.UUID],
) -> bool:
    """
    Verifies whether (parent_type, parent_unit_id) strictly contains (child_type, child_unit_id).
    Used for privilege & delegation containment enforcement.
    """
    if parent_type == "UNIVERSITY":
        return True
    if parent_type == "PERSONAL":
        return child_type == "PERSONAL"
    if child_type == "UNIVERSITY":
        return False
    if parent_type == "FUNCTIONAL_UNIT":
        return child_type == "FUNCTIONAL_UNIT" and parent_unit_id == child_unit_id
    if child_type == "FUNCTIONAL_UNIT" or child_type == "PERSONAL":
        return False
    if parent_unit_id is None or child_unit_id is None:
        return False
    if parent_unit_id == child_unit_id:
        return True

    # Check if child_unit is a functional unit (academic line never contains functional units)
    child_unit = await session.get(OrganizationalUnit, child_unit_id)
    if child_unit and child_unit.unit_type in ("FUNCTIONAL_UNIT", "ADMINISTRATIVE_UNIT", "SUPPORT_UNIT", "RESEARCH_CENTRE"):
        return False

    ancestors = await get_ancestor_chain(session, child_unit_id)
    return parent_unit_id in ancestors


# ==============================================================================
# 1. Separation of Duties (SoD) Service (Stage 4.4)
# ==============================================================================

class SoDService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.rule_repo = SoDConflictRuleRepository(session)
        self.assignment_repo = UserRoleAssignmentRepository(session)
        self.delegation_repo = DelegationRepository(session)

    async def create_rule(self, data: SoDConflictRuleCreate) -> SoDConflictRuleResponse:
        existing = await self.rule_repo.get_by_code(data.rule_code)
        if existing:
            raise ConflictException(f"SoD rule '{data.rule_code}' already exists")
        if data.primary_permission == data.incompatible_permission:
            raise AccessControlException(
                "primary_permission and incompatible_permission cannot be identical",
                code="INVALID_SOD_RULE",
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )
        rule = SoDConflictRule(
            rule_code=data.rule_code,
            name=data.name,
            primary_permission=data.primary_permission,
            incompatible_permission=data.incompatible_permission,
            scope_mode=data.scope_mode,
            severity=data.severity,
            rationale=data.rationale,
            is_active=True,
        )
        created = await self.rule_repo.create(rule)
        return SoDConflictRuleResponse.model_validate(created)

    async def list_rules(self, is_active: Optional[bool] = None) -> List[SoDConflictRuleResponse]:
        rules = await self.rule_repo.list_rules(is_active=is_active)
        return [SoDConflictRuleResponse.model_validate(r) for r in rules]

    async def check_user_sod_conflicts(
        self,
        *,
        user_id: uuid.UUID,
        candidate_permissions: Iterable[str],
        scope_type: str,
        scope_unit_id: Optional[uuid.UUID],
        exclude_assignment_id: Optional[uuid.UUID] = None,
    ) -> SoDCheckResponse:
        rules = await self.rule_repo.list_rules(is_active=True)
        if not rules:
            return SoDCheckResponse(passed=True, conflicts=[])

        candidate_set = set(candidate_permissions)
        if not candidate_set:
            return SoDCheckResponse(passed=True, conflicts=[])

        # Collect existing scoped permission buckets from active assignments + active delegations
        scoped_buckets: List[Tuple[str, Optional[uuid.UUID], Set[str]]] = [
            (scope_type, scope_unit_id, candidate_set)
        ]

        assignments = await self.assignment_repo.list_active_by_user_id(user_id)
        for assign in assignments:
            if exclude_assignment_id and assign.id == exclude_assignment_id:
                continue
            if not assign.role or assign.role.status != "ACTIVE":
                continue
            perms = {
                assoc.permission.code
                for assoc in assign.role.permissions_association
                if assoc.permission and assoc.permission.is_active
            }
            if perms:
                scoped_buckets.append((assign.scope_type, assign.scope_unit_id, perms))

        delegations = await self.delegation_repo.list_active_by_delegatee(user_id)
        for deleg in delegations:
            if deleg.delegated_permissions:
                scoped_buckets.append((deleg.scope_type, deleg.scope_unit_id, set(deleg.delegated_permissions)))

        conflicts: List[str] = []
        for rule in rules:
            p1 = rule.primary_permission
            p2 = rule.incompatible_permission
            # Check if candidate permissions participate in either side (or two candidate perms conflict with each other)
            for idx_a, (st_a, su_a, perms_a) in enumerate(scoped_buckets):
                for idx_b, (st_b, su_b, perms_b) in enumerate(scoped_buckets):
                    if idx_a > idx_b:
                        continue
                    has_pair = (p1 in perms_a and p2 in perms_b) or (p2 in perms_a and p1 in perms_b)
                    if not has_pair:
                        continue
                    if rule.scope_mode == "GLOBAL" or await scopes_overlap(self.session, st_a, su_a, st_b, su_b):
                        msg = f"[{rule.rule_code}] Toxic SoD combination '{p1}' + '{p2}': {rule.rationale}"
                        if msg not in conflicts:
                            conflicts.append(msg)

        return SoDCheckResponse(passed=(len(conflicts) == 0), conflicts=conflicts)

    async def assert_no_sod_conflict(
        self,
        *,
        user_id: uuid.UUID,
        candidate_permissions: Iterable[str],
        scope_type: str,
        scope_unit_id: Optional[uuid.UUID],
        context: str,
        exclude_assignment_id: Optional[uuid.UUID] = None,
    ) -> None:
        check = await self.check_user_sod_conflicts(
            user_id=user_id,
            candidate_permissions=candidate_permissions,
            scope_type=scope_type,
            scope_unit_id=scope_unit_id,
            exclude_assignment_id=exclude_assignment_id,
        )
        if not check.passed:
            AccessControlAuditEvent.sod_conflict_detected(user_id, check.conflicts, context)
            raise SoDConflictError(
                f"Separation of Duties conflict detected ({context}): {'; '.join(check.conflicts)}",
                details=check.conflicts,
            )


# ==============================================================================
# 2. Two-Person Quorum Approval Service (Stage 4.4)
# ==============================================================================

class ApprovalRequestService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = ApprovalRequestRepository(session)
        self.sod_service = SoDService(session)

    async def create_request(self, data: ApprovalRequestCreate, requester_id: uuid.UUID) -> ApprovalRequestResponse:
        user = await self.session.get(User, requester_id)
        if not user:
            raise NotFoundException(f"Requester user '{requester_id}' not found")

        sod_check = await self.sod_service.check_user_sod_conflicts(
            user_id=requester_id,
            candidate_permissions=[data.target_permission],
            scope_type=data.scope_type or "PERSONAL",
            scope_unit_id=data.scope_unit_id,
        )
        req = ApprovalRequest(
            operation_type=data.operation_type.upper(),
            target_permission=data.target_permission,
            target_resource_type=data.target_resource_type.upper() if data.target_resource_type else None,
            target_resource_id=data.target_resource_id,
            scope_type=data.scope_type,
            scope_unit_id=data.scope_unit_id,
            payload=data.payload,
            requester_id=requester_id,
            approval_status="PENDING_REVIEW",
            requested_at=datetime.now(timezone.utc),
            expires_at=data.expires_at,
            justification=data.justification,
            sod_validation_passed=sod_check.passed,
            sod_conflict_notes="; ".join(sod_check.conflicts) if sod_check.conflicts else None,
        )
        created = await self.repo.create(req)
        return ApprovalRequestResponse.model_validate(created)

    async def recommend_request(
        self,
        request_id: uuid.UUID,
        data: ApprovalActionRequest,
        recommender_id: uuid.UUID,
    ) -> ApprovalRequestResponse:
        req = await self.repo.get_by_id(request_id)
        if not req:
            raise ApprovalRequestNotFoundError(f"Approval request '{request_id}' not found")

        if recommender_id == req.requester_id:
            raise TwoPersonQuorumViolationError(
                "Two-person quorum violation: requester cannot recommend their own approval request."
            )
        if req.approval_status != "PENDING_REVIEW":
            raise AccessControlException(
                f"Cannot recommend request in status '{req.approval_status}'",
                code="INVALID_APPROVAL_STATE",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        if req.expires_at and req.expires_at <= datetime.now(timezone.utc):
            req.approval_status = "EXPIRED"
            await self.repo.update(req)
            raise AccessControlException("Approval request has expired", code="APPROVAL_EXPIRED", status_code=status.HTTP_400_BAD_REQUEST)

        req.recommender_id = recommender_id
        req.approval_status = "RECOMMENDED"
        updated = await self.repo.update(req)
        return ApprovalRequestResponse.model_validate(updated)

    async def approve_request(
        self,
        request_id: uuid.UUID,
        data: ApprovalActionRequest,
        approver_id: uuid.UUID,
    ) -> ApprovalRequestResponse:
        req = await self.repo.get_by_id(request_id)
        if not req:
            raise ApprovalRequestNotFoundError(f"Approval request '{request_id}' not found")

        if approver_id == req.requester_id:
            raise TwoPersonQuorumViolationError(
                "Two-person quorum violation: requester cannot approve their own request."
            )
        if req.recommender_id is not None and approver_id == req.recommender_id:
            raise TwoPersonQuorumViolationError(
                "Quorum violation: recommender cannot also serve as final statutory approver."
            )
        if req.approval_status not in ("PENDING_REVIEW", "RECOMMENDED"):
            raise AccessControlException(
                f"Cannot approve request in status '{req.approval_status}'",
                code="INVALID_APPROVAL_STATE",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        if req.expires_at and req.expires_at <= datetime.now(timezone.utc):
            req.approval_status = "EXPIRED"
            await self.repo.update(req)
            raise AccessControlException("Approval request has expired", code="APPROVAL_EXPIRED", status_code=status.HTTP_400_BAD_REQUEST)
        if not req.sod_validation_passed:
            raise SoDConflictError(
                f"Cannot approve request because SoD validation failed: {req.sod_conflict_notes}"
            )

        req.approver_id = approver_id
        req.approval_status = "APPROVED"
        req.decided_at = datetime.now(timezone.utc)
        updated = await self.repo.update(req)
        return ApprovalRequestResponse.model_validate(updated)

    async def reject_request(
        self,
        request_id: uuid.UUID,
        data: ApprovalActionRequest,
        actor_id: uuid.UUID,
    ) -> ApprovalRequestResponse:
        req = await self.repo.get_by_id(request_id)
        if not req:
            raise ApprovalRequestNotFoundError(f"Approval request '{request_id}' not found")
        if actor_id == req.requester_id:
            raise TwoPersonQuorumViolationError("Requester should cancel rather than reject their own request.")
        if req.approval_status not in ("PENDING_REVIEW", "RECOMMENDED"):
            raise AccessControlException(
                f"Cannot reject request in status '{req.approval_status}'",
                code="INVALID_APPROVAL_STATE",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        req.approver_id = actor_id
        req.approval_status = "REJECTED"
        req.rejection_reason = data.notes
        req.decided_at = datetime.now(timezone.utc)
        updated = await self.repo.update(req)
        return ApprovalRequestResponse.model_validate(updated)

    async def cancel_request(self, request_id: uuid.UUID, actor_id: uuid.UUID) -> ApprovalRequestResponse:
        req = await self.repo.get_by_id(request_id)
        if not req:
            raise ApprovalRequestNotFoundError(f"Approval request '{request_id}' not found")
        if actor_id != req.requester_id:
            raise TwoPersonQuorumViolationError("Only the original requester may cancel this request.")
        if req.approval_status not in ("DRAFT", "PENDING_REVIEW", "RECOMMENDED"):
            raise AccessControlException(
                f"Cannot cancel request in status '{req.approval_status}'",
                code="INVALID_APPROVAL_STATE",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        req.approval_status = "CANCELLED"
        req.decided_at = datetime.now(timezone.utc)
        updated = await self.repo.update(req)
        return ApprovalRequestResponse.model_validate(updated)

    async def enact_request(self, request_id: uuid.UUID, executor_id: uuid.UUID) -> ApprovalRequestResponse:
        req = await self.repo.get_by_id(request_id)
        if not req:
            raise ApprovalRequestNotFoundError(f"Approval request '{request_id}' not found")
        if req.approval_status != "APPROVED":
            raise AccessControlException(
                f"Request must be APPROVED before enactment (current status={req.approval_status})",
                code="APPROVAL_REQUIRED",
                status_code=status.HTTP_403_FORBIDDEN,
            )
        if req.expires_at and req.expires_at <= datetime.now(timezone.utc):
            req.approval_status = "EXPIRED"
            await self.repo.update(req)
            raise AccessControlException("Approval request has expired", code="APPROVAL_EXPIRED", status_code=status.HTTP_400_BAD_REQUEST)
        if not req.sod_validation_passed:
            raise SoDConflictError("SoD validation failed on approval request")

        req.execution_identity_id = executor_id
        req.approval_status = "ENACTED"
        req.enacted_at = datetime.now(timezone.utc)
        updated = await self.repo.update(req)
        return ApprovalRequestResponse.model_validate(updated)

    async def get_request(self, request_id: uuid.UUID) -> ApprovalRequestResponse:
        req = await self.repo.get_by_id(request_id)
        if not req:
            raise ApprovalRequestNotFoundError(f"Approval request '{request_id}' not found")
        return ApprovalRequestResponse.model_validate(req)

    async def list_requests(
        self,
        *,
        requester_id: Optional[uuid.UUID] = None,
        approval_status: Optional[str] = None,
        skip: int = 0,
        limit: int = 100,
    ) -> List[ApprovalRequestResponse]:
        items = await self.repo.list_requests(
            requester_id=requester_id,
            approval_status=approval_status,
            skip=skip,
            limit=limit,
        )
        return [ApprovalRequestResponse.model_validate(i) for i in items]


# ==============================================================================
# 3. Temporary Operational Delegation Service (Stage 4.4)
# ==============================================================================

class DelegationService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.delegation_repo = DelegationRepository(session)
        self.assignment_repo = UserRoleAssignmentRepository(session)
        self.sod_service = SoDService(session)

    @staticmethod
    def _to_response(delegation: Delegation) -> DelegationResponse:
        return DelegationResponse(
            id=delegation.id,
            delegator_id=delegation.delegator_id,
            delegatee_id=delegation.delegatee_id,
            source_assignment_id=delegation.source_assignment_id,
            role_id=delegation.role_id,
            role_code=delegation.role.code if delegation.role else None,
            delegated_permissions=delegation.delegated_permissions,
            scope_type=delegation.scope_type,
            scope_unit_id=delegation.scope_unit_id,
            scope_unit_code=delegation.scope_unit.code if delegation.scope_unit else None,
            valid_from=delegation.valid_from,
            valid_to=delegation.valid_to,
            status=delegation.status,
            reason=delegation.reason,
            revoked_by_id=delegation.revoked_by_id,
            revoked_at=delegation.revoked_at,
            revocation_reason=delegation.revocation_reason,
            created_at=delegation.created_at,
            updated_at=delegation.updated_at,
        )

    async def create_delegation(self, data: DelegationCreate, delegator_id: uuid.UUID) -> DelegationResponse:
        now = datetime.now(timezone.utc)

        # 1. Anti-sub-delegation guard (Section 2.5): cannot delegate from a Delegation
        if data.source_delegation_id is not None:
            raise SubDelegationProhibitedError(
                "Sub-delegation is strictly prohibited: authority received via delegation cannot be re-delegated."
            )

        # 2. Anti-self-delegation guard
        if data.delegatee_id == delegator_id:
            AccessControlAuditEvent.self_escalation_blocked(delegator_id, None, "SELF_DELEGATION")
            raise SelfPrivilegeEscalationError(
                "Users cannot create temporary delegations to themselves."
            )

        # 3. Validate time bounds
        valid_from = data.valid_from or now
        if data.valid_to <= valid_from or data.valid_to <= now:
            raise AccessControlException(
                "Delegation valid_to must be in the future and strictly after valid_from",
                code="INVALID_DELEGATION_WINDOW",
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )

        # 4. Validate delegatee exists & is active
        delegatee = await self.session.get(User, data.delegatee_id)
        if not delegatee:
            raise NotFoundException(f"Delegatee user '{data.delegatee_id}' not found")

        # 5. Validate source_assignment_id belongs to delegator and is substantive & active
        source_assign = await self.assignment_repo.get_by_id(data.source_assignment_id)
        if not source_assign:
            # Check if the caller accidentally passed a Delegation ID as source_assignment_id!
            maybe_deleg = await self.delegation_repo.get_by_id(data.source_assignment_id)
            if maybe_deleg is not None:
                raise SubDelegationProhibitedError(
                    "Sub-delegation is strictly prohibited: source_assignment_id references a Delegation, not a substantive UserRoleAssignment."
                )
            raise RoleAssignmentNotFoundError(f"Source role assignment '{data.source_assignment_id}' not found")

        if source_assign.user_id != delegator_id:
            raise DelegationContainmentError(
                "Delegator can only delegate permissions from their own active role assignment."
            )
        if source_assign.status != "ACTIVE" or source_assign.valid_from > now or (source_assign.valid_to and source_assign.valid_to <= now):
            raise DelegationContainmentError("Source role assignment is not currently active.")
        if source_assign.valid_to and data.valid_to > source_assign.valid_to:
            raise DelegationContainmentError("Delegation expiry cannot exceed the source assignment's valid_to timestamp.")
        if not source_assign.role or source_assign.role.status != "ACTIVE":
            raise DelegationContainmentError("Source role is not ACTIVE.")

        # 6. Permission containment: delegated_permissions must be subset of source assignment's active permissions
        held_perms = {
            assoc.permission.code
            for assoc in source_assign.role.permissions_association
            if assoc.permission and assoc.permission.is_active
        }
        requested_perms = sorted(set(data.delegated_permissions))
        missing = [p for p in requested_perms if p not in held_perms]
        if missing:
            raise DelegationContainmentError(
                f"Delegation exceeds delegator's held permissions: {', '.join(missing)}"
            )

        # 7. Scope containment: requested scope must be contained within source assignment's scope
        if data.scope_unit_id is not None:
            unit = await self.session.get(OrganizationalUnit, data.scope_unit_id)
            if not unit:
                raise InvalidScopeError(f"Scope unit '{data.scope_unit_id}' not found")

        contained = await scope_contains(
            self.session,
            source_assign.scope_type,
            source_assign.scope_unit_id,
            data.scope_type,
            data.scope_unit_id,
        )
        if not contained:
            raise DelegationContainmentError(
                f"Delegation scope ({data.scope_type}:{data.scope_unit_id}) exceeds source scope ({source_assign.scope_type}:{source_assign.scope_unit_id})."
            )

        # 8. Separation of Duties conflict check for delegatee
        await self.sod_service.assert_no_sod_conflict(
            user_id=data.delegatee_id,
            candidate_permissions=requested_perms,
            scope_type=data.scope_type,
            scope_unit_id=data.scope_unit_id,
            context="CREATE_DELEGATION",
        )

        delegation = Delegation(
            delegator_id=delegator_id,
            delegatee_id=data.delegatee_id,
            source_assignment_id=source_assign.id,
            role_id=source_assign.role_id,
            delegated_permissions=requested_perms,
            scope_type=data.scope_type,
            scope_unit_id=data.scope_unit_id,
            valid_from=valid_from,
            valid_to=data.valid_to,
            status="ACTIVE",
            reason=data.reason,
        )
        created = await self.delegation_repo.create(delegation)

        # 9. Bump delegatee authz_version & write transactional outbox
        uav_res = await self.session.execute(
            update(User)
            .where(User.id == data.delegatee_id)
            .values(authz_version=User.authz_version + 1)
            .returning(User.authz_version)
        )
        new_uav = uav_res.scalar_one_or_none() or 1
        self.session.add(
            AccessControlOutbox(
                event_type="DELEGATION_CREATED",
                aggregate_type="USER",
                aggregate_id=data.delegatee_id,
                authoritative_version=new_uav,
                payload={"delegation_id": str(created.id), "delegator_id": str(delegator_id)},
            )
        )
        await self.session.flush()

        AccessControlAuditEvent.delegation_created(
            created.id, delegator_id, data.delegatee_id, requested_perms, data.scope_type, data.scope_unit_id
        )
        reloaded = await self.delegation_repo.get_by_id(created.id)
        return self._to_response(reloaded or created)

    async def revoke_delegation(
        self,
        delegation_id: uuid.UUID,
        reason: str,
        actor_id: uuid.UUID,
        *,
        is_system_override: bool = False,
    ) -> DelegationResponse:
        delegation = await self.delegation_repo.get_by_id(delegation_id)
        if not delegation:
            raise DelegationNotFoundError(f"Delegation '{delegation_id}' not found")

        if actor_id == delegation.delegatee_id and not is_system_override:
            raise SelfPrivilegeEscalationError("Delegatee cannot self-modify delegation governance.")

        if not is_system_override and actor_id != delegation.delegator_id:
            # Check if actor holds access:delegation:revoke
            from app.platform.access_control.services import ScopeResolverService
            auth = await ScopeResolverService(self.session).is_authorized(
                actor_id, "access:delegation:revoke", target_unit_id=delegation.scope_unit_id
            )
            if not auth.allowed:
                raise DelegationContainmentError(
                    "Only the original delegator or an administrator with 'access:delegation:revoke' may revoke this delegation."
                )

        if delegation.status == "REVOKED":
            return self._to_response(delegation)

        delegation.status = "REVOKED"
        delegation.revoked_by_id = actor_id
        delegation.revoked_at = datetime.now(timezone.utc)
        delegation.revocation_reason = reason
        updated = await self.delegation_repo.update(delegation)

        # Bump delegatee authz_version & write transactional outbox for immediate revocation
        uav_res = await self.session.execute(
            update(User)
            .where(User.id == delegation.delegatee_id)
            .values(authz_version=User.authz_version + 1)
            .returning(User.authz_version)
        )
        new_uav = uav_res.scalar_one_or_none() or 1
        self.session.add(
            AccessControlOutbox(
                event_type="DELEGATION_REVOKED",
                aggregate_type="USER",
                aggregate_id=delegation.delegatee_id,
                authoritative_version=new_uav,
                payload={"delegation_id": str(delegation.id), "reason": reason},
            )
        )
        await self.session.flush()

        AccessControlAuditEvent.delegation_revoked(delegation.id, delegation.delegatee_id, actor_id, reason)
        reloaded = await self.delegation_repo.get_by_id(updated.id)
        return self._to_response(reloaded or updated)

    async def get_delegation(self, delegation_id: uuid.UUID) -> DelegationResponse:
        delegation = await self.delegation_repo.get_by_id(delegation_id)
        if not delegation:
            raise DelegationNotFoundError(f"Delegation '{delegation_id}' not found")
        return self._to_response(delegation)

    async def list_delegations(
        self,
        *,
        delegator_id: Optional[uuid.UUID] = None,
        delegatee_id: Optional[uuid.UUID] = None,
        status_filter: Optional[str] = None,
        skip: int = 0,
        limit: int = 100,
    ) -> List[DelegationResponse]:
        items = await self.delegation_repo.list_delegations(
            delegator_id=delegator_id,
            delegatee_id=delegatee_id,
            status=status_filter,
            skip=skip,
            limit=limit,
        )
        return [self._to_response(d) for d in items]
