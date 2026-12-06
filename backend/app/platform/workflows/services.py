import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple
from fastapi import status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import (
    AuthorizationException,
    BadRequestException,
    ConflictException,
    NotFoundException,
)
from app.core.logging import get_correlation_id
from app.platform.access_control.exceptions import OptimisticLockException
from app.platform.access_control.models import Delegation, Role, UserRoleAssignment
from app.platform.access_control.repositories import DelegationRepository, UserRoleAssignmentRepository
from app.platform.access_control.scope_filter import ScopeQueryFilter
from app.platform.access_control.services import ScopeResolverService
from app.platform.audit.schemas import AuditLogCreate
from app.platform.audit.services import AuditService
from app.platform.notifications.schemas import NotificationDispatchRequest
from app.platform.notifications.services import NotificationService
from app.platform.workflows.models import (
    WorkflowAction,
    WorkflowDefinition,
    WorkflowInstance,
    WorkflowOutbox,
    WorkflowStage,
    WorkflowTask,
    WorkflowVersion,
)
from app.platform.workflows.repositories import WorkflowDefinitionRepository, WorkflowInstanceRepository
from app.platform.workflows.schemas import (
    WorkflowAnalyticsResponse,
    WorkflowDefinitionCreate,
    WorkflowDefinitionResponse,
    WorkflowForwardRequest,
    WorkflowInstanceCreate,
    WorkflowInstanceResponse,
    WorkflowReasonRequest,
    WorkflowResubmitRequest,
    WorkflowStageCreate,
    WorkflowTaskActionRequest,
    WorkflowTaskResponse,
    WorkflowVersionCreate,
    WorkflowVersionResponse,
)


def _evaluate_routing_condition(condition: Optional[Dict[str, Any]], context_data: Dict[str, Any]) -> bool:
    """Evaluates a stage's conditional routing rule against instance context_data."""
    if not condition:
        return True
    field_name = condition.get("field")
    op = condition.get("operator")
    expected = condition.get("value")
    if not field_name or not op:
        return True

    actual = context_data.get(field_name)
    if op == "EXISTS":
        return (actual is not None) is bool(expected)
    if actual is None:
        return False
    if op == "EQUALS":
        return actual == expected
    if op == "NOT_EQUALS":
        return actual != expected
    if op == "GREATER_THAN":
        return actual > expected
    if op == "GREATER_THAN_OR_EQUAL":
        return actual >= expected
    if op == "LESS_THAN":
        return actual < expected
    if op == "IN":
        return isinstance(expected, list) and actual in expected
    if op == "NOT_IN":
        return isinstance(expected, list) and actual not in expected
    return False


# ==============================================================================
# 1. Workflow Definition & Versioning Service
# ==============================================================================

class WorkflowDefinitionService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = WorkflowDefinitionRepository(session)
        self.audit = AuditService(session)

    @staticmethod
    def _build_stages(version_id: uuid.UUID, stage_dtos: List[WorkflowStageCreate]) -> List[WorkflowStage]:
        seen_codes = set()
        stages: List[WorkflowStage] = []
        for s in sorted(stage_dtos, key=lambda x: x.stage_order):
            if s.stage_code in seen_codes:
                raise BadRequestException(f"Duplicate stage_code '{s.stage_code}' in workflow definition")
            seen_codes.add(s.stage_code)
            if s.stage_type == "PARALLEL_GATEWAY" and not s.parallel_branches:
                raise BadRequestException(f"PARALLEL_GATEWAY stage '{s.stage_code}' must define parallel_branches")
            stages.append(
                WorkflowStage(
                    version_id=version_id,
                    stage_code=s.stage_code,
                    name=s.name,
                    stage_order=s.stage_order,
                    stage_type=s.stage_type,
                    approval_policy=s.approval_policy,
                    quorum_count=s.quorum_count,
                    required_role_code=s.required_role_code,
                    required_permission=s.required_permission,
                    parallel_branches=[b.model_dump(mode="json") for b in s.parallel_branches],
                    routing_condition=s.routing_condition.model_dump(mode="json") if s.routing_condition else None,
                    sla_hours=s.sla_hours,
                    warning_hours=s.warning_hours,
                    escalation_role_code=s.escalation_role_code,
                    is_mandatory=s.is_mandatory,
                )
            )
        return stages

    async def create_definition(
        self,
        data: WorkflowDefinitionCreate,
        actor_id: Optional[uuid.UUID] = None,
    ) -> WorkflowDefinitionResponse:
        existing = await self.repo.get_by_code(data.code)
        if existing:
            raise ConflictException(f"Workflow definition '{data.code}' already exists")

        definition = WorkflowDefinition(
            code=data.code,
            name=data.name,
            module=data.module,
            operation_type=data.operation_type,
            description=data.description,
            trigger_type=data.trigger_type,
            is_sensitive=data.is_sensitive,
            is_active=True,
        )
        self.session.add(definition)
        await self.session.flush()

        wf_version = WorkflowVersion(
            definition_id=definition.id,
            version=1,
            status="DRAFT",
            is_immutable=False,
            allow_cancellation=data.allow_cancellation,
            allow_reopening=data.allow_reopening,
            prevent_self_approval=data.prevent_self_approval,
        )
        self.session.add(wf_version)
        await self.session.flush()

        for st in self._build_stages(wf_version.id, data.stages):
            self.session.add(st)

        await self.audit.record(
            AuditLogCreate(
                module="workflows",
                action="DEFINITION_CREATED",
                entity_type="WORKFLOW_DEFINITION",
                entity_id=definition.id,
                actor_id=actor_id,
                summary=f"Created workflow definition '{definition.code}' v1 (DRAFT)",
                metadata_json={"code": definition.code, "module": definition.module},
            )
        )
        await self.session.flush()
        reloaded = await self.repo.get_by_id(definition.id)
        return WorkflowDefinitionResponse.model_validate(reloaded)

    async def create_version(
        self,
        definition_id: uuid.UUID,
        data: WorkflowVersionCreate,
        actor_id: Optional[uuid.UUID] = None,
    ) -> WorkflowVersionResponse:
        definition = await self.repo.get_by_id(definition_id)
        if not definition:
            raise NotFoundException(f"Workflow definition '{definition_id}' not found")

        next_ver_num = max((v.version for v in definition.versions), default=0) + 1
        wf_version = WorkflowVersion(
            definition_id=definition.id,
            version=next_ver_num,
            status="DRAFT",
            is_immutable=False,
            allow_cancellation=data.allow_cancellation,
            allow_reopening=data.allow_reopening,
            prevent_self_approval=data.prevent_self_approval,
        )
        self.session.add(wf_version)
        await self.session.flush()

        for st in self._build_stages(wf_version.id, data.stages):
            self.session.add(st)

        await self.audit.record(
            AuditLogCreate(
                module="workflows",
                action="VERSION_CREATED",
                entity_type="WORKFLOW_VERSION",
                entity_id=wf_version.id,
                actor_id=actor_id,
                summary=f"Created workflow version {next_ver_num} for '{definition.code}'",
            )
        )
        await self.session.flush()
        reloaded = await self.repo.get_version_by_id(wf_version.id)
        return WorkflowVersionResponse.model_validate(reloaded)

    async def update_draft_version(
        self,
        version_id: uuid.UUID,
        data: WorkflowVersionCreate,
        actor_id: Optional[uuid.UUID] = None,
    ) -> WorkflowVersionResponse:
        wf_version = await self.repo.get_version_by_id(version_id)
        if not wf_version:
            raise NotFoundException(f"Workflow version '{version_id}' not found")
        if wf_version.is_immutable or wf_version.status != "DRAFT":
            raise ConflictException(
                f"Published or active workflow versions are immutable (status={wf_version.status}). Create a new version instead."
            )

        wf_version.allow_cancellation = data.allow_cancellation
        wf_version.allow_reopening = data.allow_reopening
        wf_version.prevent_self_approval = data.prevent_self_approval
        wf_version.stages.clear()
        await self.session.flush()

        for st in self._build_stages(wf_version.id, data.stages):
            self.session.add(st)
        await self.session.flush()
        reloaded = await self.repo.get_version_by_id(wf_version.id)
        return WorkflowVersionResponse.model_validate(reloaded)

    async def publish_and_activate_version(
        self,
        version_id: uuid.UUID,
        actor_id: Optional[uuid.UUID] = None,
        activate: bool = True,
    ) -> WorkflowVersionResponse:
        wf_version = await self.repo.get_version_by_id(version_id)
        if not wf_version:
            raise NotFoundException(f"Workflow version '{version_id}' not found")
        if not wf_version.stages:
            raise BadRequestException("Cannot publish a workflow version with zero stages")

        now = datetime.now(timezone.utc)
        if not wf_version.is_immutable:
            wf_version.is_immutable = True
            wf_version.status = "PUBLISHED"
            wf_version.published_by_id = actor_id
            wf_version.published_at = now

        if activate:
            # Deprecate any prior ACTIVE version for this definition (in-flight instances keep their version_id!)
            prior_stmt = select(WorkflowVersion).where(
                WorkflowVersion.definition_id == wf_version.definition_id,
                WorkflowVersion.status == "ACTIVE",
                WorkflowVersion.id != wf_version.id,
            )
            for old_ver in (await self.session.execute(prior_stmt)).scalars().all():
                old_ver.status = "DEPRECATED"

            wf_version.status = "ACTIVE"
            wf_version.activated_by_id = actor_id
            wf_version.activated_at = now

        await self.audit.record(
            AuditLogCreate(
                module="workflows",
                action="VERSION_ACTIVATED" if activate else "VERSION_PUBLISHED",
                entity_type="WORKFLOW_VERSION",
                entity_id=wf_version.id,
                actor_id=actor_id,
                summary=f"Workflow version {wf_version.version} {'activated' if activate else 'published'}",
            )
        )
        await self.session.flush()
        reloaded = await self.repo.get_version_by_id(wf_version.id)
        return WorkflowVersionResponse.model_validate(reloaded)

    async def list_definitions(self, module: Optional[str] = None) -> List[WorkflowDefinitionResponse]:
        items = await self.repo.list_definitions(module=module)
        return [WorkflowDefinitionResponse.model_validate(d) for d in items]


# ==============================================================================
# 2. Workflow Execution, Routing, Parallelism & SLA Engine
# ==============================================================================

class WorkflowEngineService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.def_repo = WorkflowDefinitionRepository(session)
        self.inst_repo = WorkflowInstanceRepository(session)
        self.scope_service = ScopeResolverService(session)
        self.assign_repo = UserRoleAssignmentRepository(session)
        self.delegation_repo = DelegationRepository(session)
        self.audit = AuditService(session)
        self.notifications = NotificationService(session)

    async def _resolve_eligible_users(
        self,
        *,
        role_code: Optional[str],
        permission_code: Optional[str],
        scope_unit_id: Optional[uuid.UUID],
    ) -> List[uuid.UUID]:
        """Finds active users eligible via role/permission & scope (for notifications & SLA escalation)."""
        if not role_code and not permission_code:
            return []
        now = datetime.now(timezone.utc)
        stmt = select(UserRoleAssignment).where(
            UserRoleAssignment.status == "ACTIVE",
            UserRoleAssignment.valid_from <= now,
            (UserRoleAssignment.valid_to.is_(None) | (UserRoleAssignment.valid_to > now)),
        )
        assignments = list((await self.session.execute(stmt)).scalars().all())
        eligible: List[uuid.UUID] = []
        for assign in assignments:
            if not assign.role or assign.role.status != "ACTIVE":
                continue
            if role_code and assign.role.code != role_code:
                continue
            if permission_code:
                check = await self.scope_service.is_authorized(
                    assign.user_id, permission_code, target_unit_id=scope_unit_id
                )
                if not check.allowed:
                    continue
            elif scope_unit_id is not None and assign.scope_type != "UNIVERSITY":
                if assign.scope_unit_id != scope_unit_id:
                    ancestors = await self.scope_service.resolve_unit_parent_chain(scope_unit_id)
                    if assign.scope_unit_id not in ancestors:
                        continue
            if assign.user_id not in eligible:
                eligible.append(assign.user_id)
        return eligible

    async def _notify_users_resilient(
        self,
        *,
        user_ids: List[uuid.UUID],
        title: str,
        message: str,
        entity_type: str,
        entity_id: uuid.UUID,
        is_sensitive: bool,
        idempotency_prefix: str,
    ) -> None:
        for uid in user_ids:
            await self.notifications.dispatch_notification(
                NotificationDispatchRequest(
                    recipient_id=uid,
                    channel="IN_APP",
                    category="WORKFLOW",
                    title=title,
                    message=message,
                    entity_type=entity_type,
                    entity_id=entity_id,
                    is_sensitive=is_sensitive,
                    idempotency_key=f"{idempotency_prefix}:{uid}",
                )
            )

    def _next_applicable_stage(
        self,
        stages: List[WorkflowStage],
        after_order: int,
        context_data: Dict[str, Any],
    ) -> Optional[WorkflowStage]:
        for st in sorted(stages, key=lambda x: x.stage_order):
            if st.stage_order <= after_order:
                continue
            if _evaluate_routing_condition(st.routing_condition, context_data):
                return st
        return None

    async def _spawn_stage_tasks(
        self,
        instance: WorkflowInstance,
        stage: WorkflowStage,
        *,
        is_sensitive: bool,
    ) -> List[WorkflowTask]:
        now = datetime.now(timezone.utc)
        created_tasks: List[WorkflowTask] = []

        if stage.stage_type == "PARALLEL_GATEWAY":
            group_id = uuid.uuid4()
            for br in stage.parallel_branches:
                sla_h = br.get("sla_hours") or stage.sla_hours
                warn_h = br.get("warning_hours") or stage.warning_hours
                task = WorkflowTask(
                    instance_id=instance.id,
                    stage_code=stage.stage_code,
                    stage_name=br.get("name", stage.name),
                    branch_code=br["branch_code"],
                    parallel_group_id=group_id,
                    is_mandatory=br.get("is_mandatory", True),
                    status="PENDING",
                    assigned_role_code=br.get("required_role_code") or stage.required_role_code,
                    required_permission=br.get("required_permission") or stage.required_permission,
                    scope_unit_id=instance.org_unit_id,
                    due_at=now + timedelta(hours=sla_h) if sla_h else None,
                    warning_at=now + timedelta(hours=warn_h) if warn_h else None,
                )
                self.session.add(task)
                created_tasks.append(task)
        else:
            task = WorkflowTask(
                instance_id=instance.id,
                stage_code=stage.stage_code,
                stage_name=stage.name,
                is_mandatory=stage.is_mandatory,
                status="PENDING",
                assigned_role_code=stage.required_role_code,
                required_permission=stage.required_permission,
                scope_unit_id=instance.org_unit_id,
                due_at=now + timedelta(hours=stage.sla_hours) if stage.sla_hours else None,
                warning_at=now + timedelta(hours=stage.warning_hours) if stage.warning_hours else None,
            )
            self.session.add(task)
            created_tasks.append(task)

        await self.session.flush()
        instance.current_stage_code = stage.stage_code
        if stage.stage_type == "EXECUTION":
            # Approval phase finished; now awaiting operational execution
            pass
        else:
            instance.status = "PENDING_APPROVAL"

        for t in created_tasks:
            eligible = await self._resolve_eligible_users(
                role_code=t.assigned_role_code,
                permission_code=t.required_permission,
                scope_unit_id=t.scope_unit_id,
            )
            await self._notify_users_resilient(
                user_ids=eligible,
                title=f"Action Required: {t.stage_name}",
                message=f"Workflow {instance.instance_code} ({instance.operation_type}) awaits your review.",
                entity_type="WORKFLOW_TASK",
                entity_id=t.id,
                is_sensitive=is_sensitive,
                idempotency_prefix=f"wf_task_assigned:{t.id}",
            )

        return created_tasks

    async def start_instance(
        self,
        data: WorkflowInstanceCreate,
        initiator_id: uuid.UUID,
    ) -> WorkflowInstanceResponse:
        if data.idempotency_key:
            existing = await self.inst_repo.get_by_idempotency_key(data.idempotency_key)
            if existing:
                return WorkflowInstanceResponse.model_validate(existing)

        definition = await self.def_repo.get_by_code(data.definition_code)
        if not definition or not definition.is_active:
            raise NotFoundException(f"Active workflow definition '{data.definition_code}' not found")

        active_ver = await self.def_repo.get_active_version(definition.id)
        if not active_ver:
            raise BadRequestException(f"Workflow definition '{data.definition_code}' has no ACTIVE version")

        inst_code = f"WF-{definition.code[:12]}-{uuid.uuid4().hex[:8].upper()}"
        instance = WorkflowInstance(
            instance_code=inst_code,
            definition_id=definition.id,
            version_id=active_ver.id,
            module=definition.module,
            operation_type=definition.operation_type,
            entity_type=data.entity_type,
            entity_id=data.entity_id,
            org_unit_id=data.org_unit_id,
            initiator_id=initiator_id,
            status="DRAFT",
            context_data=data.context_data,
            version=1,
            idempotency_key=data.idempotency_key,
        )
        self.session.add(instance)
        await self.session.flush()

        self.session.add(
            WorkflowAction(
                instance_id=instance.id,
                actor_id=initiator_id,
                action="CREATE",
                remarks="Workflow instance created",
                acted_at=datetime.now(timezone.utc),
            )
        )
        await self.audit.record(
            AuditLogCreate(
                module="workflows",
                action="INSTANCE_CREATED",
                entity_type="WORKFLOW_INSTANCE",
                entity_id=instance.id,
                actor_id=initiator_id,
                org_unit_id=instance.org_unit_id,
                summary=f"Created workflow instance {inst_code} ({definition.code} v{active_ver.version})",
            )
        )

        if data.auto_submit:
            await self._submit_locked(instance, initiator_id, definition.is_sensitive)

        await self.session.flush()
        reloaded = await self.inst_repo.get_by_id(instance.id)
        return WorkflowInstanceResponse.model_validate(reloaded)

    async def submit_instance(
        self,
        instance_id: uuid.UUID,
        actor_id: uuid.UUID,
    ) -> WorkflowInstanceResponse:
        instance = await self.inst_repo.get_by_id(instance_id, lock=True)
        if not instance:
            raise NotFoundException(f"Workflow instance '{instance_id}' not found")
        if instance.initiator_id != actor_id:
            raise AuthorizationException("Only the workflow initiator may submit this draft.")
        if instance.status != "DRAFT":
            raise ConflictException(f"Cannot submit workflow in status '{instance.status}'")

        definition = await self.def_repo.get_by_id(instance.definition_id)
        await self._submit_locked(instance, actor_id, bool(definition and definition.is_sensitive))
        await self.session.flush()
        reloaded = await self.inst_repo.get_by_id(instance.id)
        return WorkflowInstanceResponse.model_validate(reloaded)

    async def _submit_locked(
        self,
        instance: WorkflowInstance,
        actor_id: uuid.UUID,
        is_sensitive: bool,
    ) -> None:
        now = datetime.now(timezone.utc)
        wf_ver = await self.def_repo.get_version_by_id(instance.version_id)
        if not wf_ver:
            raise NotFoundException("Bound workflow version not found")

        instance.status = "SUBMITTED"
        instance.submitted_at = now
        instance.version += 1

        self.session.add(
            WorkflowAction(
                instance_id=instance.id,
                actor_id=actor_id,
                action="SUBMIT",
                remarks="Submitted for workflow processing",
                acted_at=now,
            )
        )
        self.session.add(
            WorkflowOutbox(
                event_type="WORKFLOW_SUBMITTED",
                instance_id=instance.id,
                payload={"instance_code": instance.instance_code, "entity_id": str(instance.entity_id)},
            )
        )

        first_stage = self._next_applicable_stage(wf_ver.stages, 0, instance.context_data)
        if first_stage is None:
            instance.status = "APPROVED"
            instance.approved_at = now
        elif first_stage.stage_type == "EXECUTION":
            instance.status = "APPROVED"
            instance.approved_at = now
            await self._spawn_stage_tasks(instance, first_stage, is_sensitive=is_sensitive)
        else:
            await self._spawn_stage_tasks(instance, first_stage, is_sensitive=is_sensitive)

        await self.audit.record(
            AuditLogCreate(
                module="workflows",
                action="INSTANCE_SUBMITTED",
                entity_type="WORKFLOW_INSTANCE",
                entity_id=instance.id,
                actor_id=actor_id,
                org_unit_id=instance.org_unit_id,
                summary=f"Submitted workflow {instance.instance_code} -> {instance.status}",
            )
        )

    async def _authorize_actor_for_task(
        self,
        *,
        instance: WorkflowInstance,
        wf_ver: WorkflowVersion,
        task: WorkflowTask,
        actor_id: uuid.UUID,
    ) -> Tuple[Optional[str], Optional[uuid.UUID]]:
        """
        Verifies backend authorization, anti-self-approval, role/scope containment,
        and temporary delegation validity for acting on `task`.
        """
        if wf_ver.prevent_self_approval and actor_id == instance.initiator_id:
            raise AuthorizationException(
                "Self-approval prohibited: the workflow initiator cannot approve or decide their own request."
            )

        delegation_id: Optional[uuid.UUID] = None
        acting_role_code: Optional[str] = task.assigned_role_code

        # If task is explicitly claimed/assigned to a specific user, allow that user OR an active delegatee
        if task.assigned_user_id is not None and task.assigned_user_id != actor_id:
            active_dels = await self.delegation_repo.list_active_by_delegatee(actor_id)
            matched_del = next(
                (
                    d
                    for d in active_dels
                    if d.delegator_id == task.assigned_user_id
                    and (not task.required_permission or task.required_permission in (d.delegated_permissions or []))
                ),
                None,
            )
            if not matched_del:
                raise AuthorizationException("Task is assigned/claimed by another user.")
            delegation_id = matched_del.id
            return acting_role_code, delegation_id

        # Permission & scope verification via ScopeResolverService (covers assignments + delegations)
        if task.required_permission:
            scope_res = await self.scope_service.is_authorized(
                user_id=actor_id,
                permission_code=task.required_permission,
                target_unit_id=task.scope_unit_id,
            )
            if not scope_res.allowed:
                raise AuthorizationException(
                    f"Access denied: actor lacks required permission '{task.required_permission}' within task scope."
                )
            # Detect if matched grant is an active Delegation
            if scope_res.matched_assignment_id:
                del_obj = await self.delegation_repo.get_by_id(scope_res.matched_assignment_id)
                if del_obj is not None:
                    delegation_id = del_obj.id
            return acting_role_code, delegation_id

        if task.assigned_role_code:
            now = datetime.now(timezone.utc)
            assignments = await self.assign_repo.list_active_by_user_id(actor_id)
            parent_chain = (
                await self.scope_service.resolve_unit_parent_chain(task.scope_unit_id)
                if task.scope_unit_id
                else []
            )
            has_role = any(
                a.role
                and a.role.status == "ACTIVE"
                and a.role.code == task.assigned_role_code
                and (
                    task.scope_unit_id is None
                    or a.scope_type == "UNIVERSITY"
                    or a.scope_unit_id == task.scope_unit_id
                    or a.scope_unit_id in parent_chain
                )
                for a in assignments
            )
            if not has_role:
                # Check active delegations of that role
                dels = await self.delegation_repo.list_active_by_delegatee(actor_id, now_utc=now)
                matched_del = next(
                    (
                        d
                        for d in dels
                        if d.role and d.role.code == task.assigned_role_code
                    ),
                    None,
                )
                if not matched_del:
                    raise AuthorizationException(
                        f"Access denied: actor does not hold required role '{task.assigned_role_code}' in task scope."
                    )
                delegation_id = matched_del.id
            return acting_role_code, delegation_id

        return acting_role_code, delegation_id

    async def claim_task(self, task_id: uuid.UUID, actor_id: uuid.UUID) -> WorkflowTaskResponse:
        task = await self.inst_repo.get_task_by_id(task_id, lock=True)
        if not task:
            raise NotFoundException(f"Workflow task '{task_id}' not found")
        if task.status != "PENDING":
            raise ConflictException(f"Cannot claim task in status '{task.status}'")
        if task.assigned_user_id is not None and task.assigned_user_id != actor_id:
            raise ConflictException("Task has already been claimed by another user.")

        instance = await self.inst_repo.get_by_id(task.instance_id, lock=True)
        wf_ver = await self.def_repo.get_version_by_id(instance.version_id)
        await self._authorize_actor_for_task(instance=instance, wf_ver=wf_ver, task=task, actor_id=actor_id)

        task.assigned_user_id = actor_id
        task.status = "CLAIMED"
        task.version += 1
        self.session.add(
            WorkflowAction(
                instance_id=instance.id,
                task_id=task.id,
                actor_id=actor_id,
                action="CLAIM",
                acted_at=datetime.now(timezone.utc),
            )
        )
        await self.session.flush()
        await self.session.refresh(task)
        return WorkflowTaskResponse.model_validate(task)

    async def process_task_decision(
        self,
        task_id: uuid.UUID,
        decision: str,  # APPROVE | REJECT | REQUEST_CHANGES
        data: WorkflowTaskActionRequest,
        actor_id: uuid.UUID,
    ) -> WorkflowInstanceResponse:
        # Idempotency check on repeated action delivery
        if data.idempotency_key:
            dup_act = (
                await self.session.execute(
                    select(WorkflowAction).where(WorkflowAction.idempotency_key == data.idempotency_key)
                )
            ).scalars().first()
            if dup_act:
                existing_inst = await self.inst_repo.get_by_id(dup_act.instance_id)
                return WorkflowInstanceResponse.model_validate(existing_inst)

        task = await self.inst_repo.get_task_by_id(task_id, lock=True)
        if not task:
            raise NotFoundException(f"Workflow task '{task_id}' not found")

        instance = await self.inst_repo.get_by_id(task.instance_id, lock=True)
        if instance.status in ("ON_HOLD", "CANCELLED", "REJECTED", "COMPLETED", "CLOSED"):
            raise ConflictException(f"Cannot act on workflow in status '{instance.status}'")

        if task.status not in ("PENDING", "CLAIMED"):
            raise ConflictException(f"Task '{task.id}' has already been finalized ({task.status})")

        if data.current_version is not None and task.version != data.current_version:
            raise OptimisticLockException(
                f"Task version conflict: expected {data.current_version}, actual {task.version}"
            )

        wf_ver = await self.def_repo.get_version_by_id(instance.version_id)
        definition = await self.def_repo.get_by_id(instance.definition_id)
        is_sensitive = bool(definition and definition.is_sensitive)

        acting_role, delegation_id = await self._authorize_actor_for_task(
            instance=instance, wf_ver=wf_ver, task=task, actor_id=actor_id
        )

        if decision == "REJECT" and not (data.remarks or "").strip():
            raise BadRequestException("A rejection reason is required.")

        now = datetime.now(timezone.utc)
        task.version += 1
        task.delegation_id = delegation_id

        if decision == "APPROVE":
            task.status = "APPROVED"
        elif decision == "REJECT":
            task.status = "REJECTED"
        elif decision == "REQUEST_CHANGES":
            task.status = "CHANGES_REQUESTED"
        else:
            raise BadRequestException(f"Unsupported task decision '{decision}'")

        self.session.add(
            WorkflowAction(
                instance_id=instance.id,
                task_id=task.id,
                actor_id=actor_id,
                acting_role_code=acting_role,
                delegation_id=delegation_id,
                action=decision,
                decision=decision,
                remarks=data.remarks,
                idempotency_key=data.idempotency_key,
                acted_at=now,
            )
        )
        await self.session.flush()

        current_stage = next((s for s in wf_ver.stages if s.stage_code == task.stage_code), None)

        if decision == "REJECT":
            # Cancel any remaining open tasks on this instance
            for t in instance.tasks:
                if t.id != task.id and t.status in ("PENDING", "CLAIMED"):
                    t.status = "CANCELLED"
            instance.status = "REJECTED"
            instance.version += 1
            self.session.add(
                WorkflowOutbox(
                    event_type="WORKFLOW_REJECTED",
                    instance_id=instance.id,
                    payload={"instance_code": instance.instance_code, "remarks": data.remarks},
                )
            )
            await self._notify_users_resilient(
                user_ids=[instance.initiator_id],
                title=f"Workflow Rejected: {instance.instance_code}",
                message=f"Your {instance.operation_type} request was rejected.",
                entity_type="WORKFLOW_INSTANCE",
                entity_id=instance.id,
                is_sensitive=is_sensitive,
                idempotency_prefix=f"wf_rejected:{instance.id}:{task.id}",
            )

        elif decision == "REQUEST_CHANGES":
            for t in instance.tasks:
                if t.id != task.id and t.status in ("PENDING", "CLAIMED"):
                    t.status = "CANCELLED"
            instance.status = "CHANGES_REQUESTED"
            instance.version += 1
            self.session.add(
                WorkflowOutbox(
                    event_type="WORKFLOW_CHANGES_REQUESTED",
                    instance_id=instance.id,
                    payload={"instance_code": instance.instance_code, "remarks": data.remarks},
                )
            )
            await self._notify_users_resilient(
                user_ids=[instance.initiator_id],
                title=f"Changes Requested: {instance.instance_code}",
                message=f"Corrections were requested on your {instance.operation_type} request.",
                entity_type="WORKFLOW_INSTANCE",
                entity_id=instance.id,
                is_sensitive=is_sensitive,
                idempotency_prefix=f"wf_changes:{instance.id}:{task.id}",
            )

        elif decision == "APPROVE":
            # Check join / stage completion semantics
            stage_complete = True
            if task.parallel_group_id is not None and current_stage is not None:
                group_tasks = [t for t in instance.tasks if t.parallel_group_id == task.parallel_group_id]
                approved_count = sum(1 for t in group_tasks if t.status == "APPROVED")
                policy = current_stage.approval_policy

                if policy == "ANY_ONE":
                    stage_complete = approved_count >= 1
                elif policy == "QUORUM":
                    req_q = current_stage.quorum_count or 1
                    stage_complete = approved_count >= req_q
                else:  # ALL
                    mandatory_pending = [
                        t for t in group_tasks if t.is_mandatory and t.status in ("PENDING", "CLAIMED")
                    ]
                    stage_complete = len(mandatory_pending) == 0

                if stage_complete:
                    for t in group_tasks:
                        if t.status in ("PENDING", "CLAIMED"):
                            t.status = "CANCELLED"

            if stage_complete and current_stage is not None:
                if current_stage.stage_type == "EXECUTION":
                    instance.status = "COMPLETED"
                    instance.completed_at = now
                    instance.version += 1
                    self.session.add(
                        WorkflowOutbox(
                            event_type="WORKFLOW_COMPLETED",
                            instance_id=instance.id,
                            payload={"instance_code": instance.instance_code},
                        )
                    )
                    await self._notify_users_resilient(
                        user_ids=[instance.initiator_id],
                        title=f"Workflow Completed: {instance.instance_code}",
                        message=f"Your {instance.operation_type} request has been executed and completed.",
                        entity_type="WORKFLOW_INSTANCE",
                        entity_id=instance.id,
                        is_sensitive=is_sensitive,
                        idempotency_prefix=f"wf_completed:{instance.id}",
                    )
                else:
                    next_stage = self._next_applicable_stage(
                        wf_ver.stages, current_stage.stage_order, instance.context_data
                    )
                    if next_stage is None:
                        instance.status = "APPROVED"
                        instance.approved_at = now
                        instance.version += 1
                        self.session.add(
                            WorkflowOutbox(
                                event_type="WORKFLOW_APPROVED",
                                instance_id=instance.id,
                                payload={"instance_code": instance.instance_code},
                            )
                        )
                        await self._notify_users_resilient(
                            user_ids=[instance.initiator_id],
                            title=f"Workflow Approved: {instance.instance_code}",
                            message=f"Your {instance.operation_type} request has been approved.",
                            entity_type="WORKFLOW_INSTANCE",
                            entity_id=instance.id,
                            is_sensitive=is_sensitive,
                            idempotency_prefix=f"wf_approved:{instance.id}",
                        )
                    else:
                        if next_stage.stage_type == "EXECUTION":
                            instance.status = "APPROVED"
                            instance.approved_at = now
                        await self._spawn_stage_tasks(instance, next_stage, is_sensitive=is_sensitive)
                        if next_stage.stage_type == "EXECUTION":
                            # Keep status APPROVED until execution task completes!
                            instance.status = "APPROVED"

        await self.audit.record(
            AuditLogCreate(
                module="workflows",
                action=f"TASK_{decision}",
                entity_type="WORKFLOW_TASK",
                entity_id=task.id,
                actor_id=actor_id,
                org_unit_id=instance.org_unit_id,
                summary=f"Task {task.stage_code} {decision} on {instance.instance_code} -> {instance.status}",
                metadata_json={
                    "instance_id": str(instance.id),
                    "delegation_id": str(delegation_id) if delegation_id else None,
                },
            )
        )
        await self.session.flush()
        reloaded = await self.inst_repo.get_by_id(instance.id)
        return WorkflowInstanceResponse.model_validate(reloaded)

    async def forward_task(
        self,
        task_id: uuid.UUID,
        data: WorkflowForwardRequest,
        actor_id: uuid.UUID,
    ) -> WorkflowTaskResponse:
        task = await self.inst_repo.get_task_by_id(task_id, lock=True)
        if not task:
            raise NotFoundException(f"Workflow task '{task_id}' not found")
        if task.status not in ("PENDING", "CLAIMED"):
            raise ConflictException(f"Cannot forward task in status '{task.status}'")
        instance = await self.inst_repo.get_by_id(task.instance_id, lock=True)
        wf_ver = await self.def_repo.get_version_by_id(instance.version_id)
        await self._authorize_actor_for_task(instance=instance, wf_ver=wf_ver, task=task, actor_id=actor_id)

        if data.target_user_id is None and data.target_role_code is None:
            raise BadRequestException("Either target_user_id or target_role_code must be provided")

        task.assigned_user_id = data.target_user_id
        if data.target_role_code:
            task.assigned_role_code = data.target_role_code
        task.status = "PENDING"
        task.version += 1

        self.session.add(
            WorkflowAction(
                instance_id=instance.id,
                task_id=task.id,
                actor_id=actor_id,
                action="FORWARD",
                remarks=data.remarks,
                acted_at=datetime.now(timezone.utc),
            )
        )
        await self.session.flush()
        await self.session.refresh(task)
        return WorkflowTaskResponse.model_validate(task)

    async def resubmit_instance(
        self,
        instance_id: uuid.UUID,
        data: WorkflowResubmitRequest,
        actor_id: uuid.UUID,
    ) -> WorkflowInstanceResponse:
        instance = await self.inst_repo.get_by_id(instance_id, lock=True)
        if not instance:
            raise NotFoundException(f"Workflow instance '{instance_id}' not found")
        if instance.initiator_id != actor_id:
            raise AuthorizationException("Only the initiator may resubmit a returned workflow.")
        if instance.status != "CHANGES_REQUESTED":
            raise ConflictException(f"Cannot resubmit workflow in status '{instance.status}'")

        if data.context_data is not None:
            instance.context_data = data.context_data

        wf_ver = await self.def_repo.get_version_by_id(instance.version_id)
        definition = await self.def_repo.get_by_id(instance.definition_id)
        instance.status = "RESUBMITTED"
        instance.version += 1
        self.session.add(
            WorkflowAction(
                instance_id=instance.id,
                actor_id=actor_id,
                action="RESUBMIT",
                remarks=data.remarks,
                acted_at=datetime.now(timezone.utc),
            )
        )

        first_stage = self._next_applicable_stage(wf_ver.stages, 0, instance.context_data)
        if first_stage:
            await self._spawn_stage_tasks(instance, first_stage, is_sensitive=bool(definition and definition.is_sensitive))
        await self.session.flush()
        reloaded = await self.inst_repo.get_by_id(instance.id)
        return WorkflowInstanceResponse.model_validate(reloaded)

    async def complete_approved_instance(
        self,
        instance_id: uuid.UUID,
        actor_id: uuid.UUID,
        remarks: Optional[str] = None,
    ) -> WorkflowInstanceResponse:
        instance = await self.inst_repo.get_by_id(instance_id, lock=True)
        if not instance:
            raise NotFoundException(f"Workflow instance '{instance_id}' not found")
        if instance.status != "APPROVED":
            raise ConflictException(f"Workflow must be APPROVED before completion (current={instance.status})")

        open_exec = [t for t in instance.tasks if t.status in ("PENDING", "CLAIMED")]
        assigned_open = [
            t
            for t in open_exec
            if t.assigned_user_id is not None or t.assigned_role_code is not None or t.required_permission is not None
        ]
        if assigned_open:
            raise ConflictException("Pending execution tasks must be completed before closing workflow.")

        # Close any unassigned service-level execution tasks via /complete
        for t in open_exec:
            t.status = "APPROVED"
            t.version += 1

        now = datetime.now(timezone.utc)
        instance.status = "COMPLETED"
        instance.completed_at = now
        instance.version += 1
        self.session.add(
            WorkflowAction(
                instance_id=instance.id,
                actor_id=actor_id,
                action="COMPLETE",
                remarks=remarks or "Approved workflow operation executed and completed",
                acted_at=now,
            )
        )
        self.session.add(
            WorkflowOutbox(
                event_type="WORKFLOW_COMPLETED",
                instance_id=instance.id,
                payload={"instance_code": instance.instance_code},
            )
        )
        await self.audit.record(
            AuditLogCreate(
                module="workflows",
                action="INSTANCE_COMPLETED",
                entity_type="WORKFLOW_INSTANCE",
                entity_id=instance.id,
                actor_id=actor_id,
                org_unit_id=instance.org_unit_id,
                summary=f"Completed approved workflow {instance.instance_code}",
            )
        )
        await self.session.flush()
        reloaded = await self.inst_repo.get_by_id(instance.id)
        return WorkflowInstanceResponse.model_validate(reloaded)

    async def suspend_instance(
        self, instance_id: uuid.UUID, data: WorkflowReasonRequest, actor_id: uuid.UUID
    ) -> WorkflowInstanceResponse:
        instance = await self.inst_repo.get_by_id(instance_id, lock=True)
        if not instance:
            raise NotFoundException(f"Workflow instance '{instance_id}' not found")
        if instance.status in ("COMPLETED", "CLOSED", "CANCELLED", "REJECTED", "ON_HOLD"):
            raise ConflictException(f"Cannot suspend workflow in status '{instance.status}'")

        instance.status = "ON_HOLD"
        instance.suspended_reason = data.reason
        instance.version += 1
        for t in instance.tasks:
            if t.status in ("PENDING", "CLAIMED"):
                t.sla_paused = True

        self.session.add(
            WorkflowAction(
                instance_id=instance.id,
                actor_id=actor_id,
                action="SUSPEND",
                remarks=data.reason,
                acted_at=datetime.now(timezone.utc),
            )
        )
        await self.session.flush()
        reloaded = await self.inst_repo.get_by_id(instance.id)
        return WorkflowInstanceResponse.model_validate(reloaded)

    async def resume_instance(
        self, instance_id: uuid.UUID, actor_id: uuid.UUID
    ) -> WorkflowInstanceResponse:
        instance = await self.inst_repo.get_by_id(instance_id, lock=True)
        if not instance:
            raise NotFoundException(f"Workflow instance '{instance_id}' not found")
        if instance.status != "ON_HOLD":
            raise ConflictException("Only ON_HOLD workflows can be resumed")

        instance.status = "PENDING_APPROVAL"
        instance.suspended_reason = None
        instance.version += 1
        for t in instance.tasks:
            if t.status in ("PENDING", "CLAIMED"):
                t.sla_paused = False

        self.session.add(
            WorkflowAction(
                instance_id=instance.id,
                actor_id=actor_id,
                action="RESUME",
                acted_at=datetime.now(timezone.utc),
            )
        )
        await self.session.flush()
        reloaded = await self.inst_repo.get_by_id(instance.id)
        return WorkflowInstanceResponse.model_validate(reloaded)

    async def cancel_instance(
        self, instance_id: uuid.UUID, data: WorkflowReasonRequest, actor_id: uuid.UUID
    ) -> WorkflowInstanceResponse:
        instance = await self.inst_repo.get_by_id(instance_id, lock=True)
        if not instance:
            raise NotFoundException(f"Workflow instance '{instance_id}' not found")
        wf_ver = await self.def_repo.get_version_by_id(instance.version_id)
        if not wf_ver.allow_cancellation:
            raise AuthorizationException("Cancellation is disabled by this workflow definition.")
        if instance.status in ("COMPLETED", "CLOSED", "CANCELLED"):
            raise ConflictException(f"Cannot cancel workflow in status '{instance.status}'")

        instance.status = "CANCELLED"
        instance.cancellation_reason = data.reason
        instance.version += 1
        for t in instance.tasks:
            if t.status in ("PENDING", "CLAIMED"):
                t.status = "CANCELLED"

        self.session.add(
            WorkflowAction(
                instance_id=instance.id,
                actor_id=actor_id,
                action="CANCEL",
                remarks=data.reason,
                acted_at=datetime.now(timezone.utc),
            )
        )
        await self.session.flush()
        reloaded = await self.inst_repo.get_by_id(instance.id)
        return WorkflowInstanceResponse.model_validate(reloaded)

    async def reopen_instance(
        self, instance_id: uuid.UUID, data: WorkflowReasonRequest, actor_id: uuid.UUID
    ) -> WorkflowInstanceResponse:
        instance = await self.inst_repo.get_by_id(instance_id, lock=True)
        if not instance:
            raise NotFoundException(f"Workflow instance '{instance_id}' not found")
        wf_ver = await self.def_repo.get_version_by_id(instance.version_id)
        if not wf_ver.allow_reopening:
            raise AuthorizationException("Reopening completed workflows is disabled by this workflow definition.")
        if instance.status not in ("COMPLETED", "CLOSED", "REJECTED", "CANCELLED"):
            raise ConflictException(f"Only terminal workflows may be reopened (current={instance.status})")

        definition = await self.def_repo.get_by_id(instance.definition_id)
        instance.reopened_count += 1
        instance.status = "IN_PROGRESS"
        instance.completed_at = None
        instance.closed_at = None
        instance.version += 1

        self.session.add(
            WorkflowAction(
                instance_id=instance.id,
                actor_id=actor_id,
                action="REOPEN",
                remarks=data.reason,
                acted_at=datetime.now(timezone.utc),
            )
        )
        first_stage = self._next_applicable_stage(wf_ver.stages, 0, instance.context_data)
        if first_stage:
            await self._spawn_stage_tasks(instance, first_stage, is_sensitive=bool(definition and definition.is_sensitive))

        await self.audit.record(
            AuditLogCreate(
                module="workflows",
                action="INSTANCE_REOPENED",
                entity_type="WORKFLOW_INSTANCE",
                entity_id=instance.id,
                actor_id=actor_id,
                org_unit_id=instance.org_unit_id,
                severity="WARNING",
                summary=f"Reopened workflow {instance.instance_code}: {data.reason}",
            )
        )
        await self.session.flush()
        reloaded = await self.inst_repo.get_by_id(instance.id)
        return WorkflowInstanceResponse.model_validate(reloaded)

    async def process_sla_escalations(self, now_utc: Optional[datetime] = None) -> Dict[str, int]:
        """
        Scans PENDING/CLAIMED tasks for warning & overdue SLA breaches.
        Dispatches Level 1 warnings and Level 2 escalations without ever auto-approving.
        """
        now = now_utc or datetime.now(timezone.utc)
        stmt = select(WorkflowTask).where(
            WorkflowTask.status.in_(["PENDING", "CLAIMED"]),
            WorkflowTask.sla_paused.is_(False),
        )
        open_tasks = list((await self.session.execute(stmt)).scalars().all())

        warnings_sent = 0
        escalations_triggered = 0

        for t in open_tasks:
            inst = await self.inst_repo.get_by_id(t.instance_id)
            if not inst:
                continue
            wf_ver = await self.def_repo.get_version_by_id(inst.version_id)
            stage = next((s for s in wf_ver.stages if s.stage_code == t.stage_code), None) if wf_ver else None
            definition = await self.def_repo.get_by_id(inst.definition_id)
            is_sensitive = bool(definition and definition.is_sensitive)

            if t.due_at and t.due_at <= now and t.escalation_level < 2:
                t.escalation_level = 2
                t.escalated_at = now
                escalations_triggered += 1

                self.session.add(
                    WorkflowAction(
                        instance_id=inst.id,
                        task_id=t.id,
                        actor_id=inst.initiator_id,
                        action="ESCALATE",
                        remarks="SLA deadline breached; escalated to supervisory authority",
                        acted_at=now,
                    )
                )
                esc_role = stage.escalation_role_code if stage else None
                recipients = await self._resolve_eligible_users(
                    role_code=esc_role or t.assigned_role_code,
                    permission_code=None,
                    scope_unit_id=t.scope_unit_id,
                )
                await self._notify_users_resilient(
                    user_ids=recipients,
                    title=f"SLA Escalation: {t.stage_name}",
                    message=f"Task on workflow {inst.instance_code} is overdue and has been escalated.",
                    entity_type="WORKFLOW_TASK",
                    entity_id=t.id,
                    is_sensitive=is_sensitive,
                    idempotency_prefix=f"wf_sla_escalate:{t.id}:L2",
                )
                await self.audit.record(
                    AuditLogCreate(
                        module="workflows",
                        action="TASK_SLA_ESCALATED",
                        entity_type="WORKFLOW_TASK",
                        entity_id=t.id,
                        org_unit_id=t.scope_unit_id,
                        severity="WARNING",
                        summary=f"Task {t.stage_code} on {inst.instance_code} escalated (Level 2)",
                    )
                )

            elif t.warning_at and t.warning_at <= now and t.escalation_level == 0:
                t.escalation_level = 1
                warnings_sent += 1
                recipients = (
                    [t.assigned_user_id]
                    if t.assigned_user_id
                    else await self._resolve_eligible_users(
                        role_code=t.assigned_role_code,
                        permission_code=t.required_permission,
                        scope_unit_id=t.scope_unit_id,
                    )
                )
                await self._notify_users_resilient(
                    user_ids=recipients,
                    title=f"SLA Reminder: {t.stage_name}",
                    message=f"Task on workflow {inst.instance_code} is approaching its SLA deadline.",
                    entity_type="WORKFLOW_TASK",
                    entity_id=t.id,
                    is_sensitive=is_sensitive,
                    idempotency_prefix=f"wf_sla_warn:{t.id}:L1",
                )

        await self.session.flush()
        return {"warnings_sent": warnings_sent, "escalations_triggered": escalations_triggered}

    async def get_instance(self, instance_id: uuid.UUID) -> WorkflowInstanceResponse:
        inst = await self.inst_repo.get_by_id(instance_id)
        if not inst:
            raise NotFoundException(f"Workflow instance '{instance_id}' not found")
        return WorkflowInstanceResponse.model_validate(inst)

    async def list_instances(
        self,
        *,
        status_filter: Optional[str] = None,
        module: Optional[str] = None,
        initiator_id: Optional[uuid.UUID] = None,
        scope_filter: Optional[ScopeQueryFilter] = None,
        skip: int = 0,
        limit: int = 100,
    ) -> List[WorkflowInstanceResponse]:
        def _apply_scope(stmt):
            if scope_filter is None:
                return stmt
            return scope_filter.apply_to_select(
                stmt,
                org_unit_column=WorkflowInstance.org_unit_id,
                owner_user_column=WorkflowInstance.initiator_id,
            )

        rows = await self.inst_repo.list_instances(
            status=status_filter,
            module=module,
            initiator_id=initiator_id,
            skip=skip,
            limit=limit,
            stmt_modifier=_apply_scope,
        )
        return [WorkflowInstanceResponse.model_validate(r) for r in rows]

    async def list_my_tasks(self, user_id: uuid.UUID) -> List[WorkflowTaskResponse]:
        stmt = select(WorkflowTask).where(WorkflowTask.status.in_(["PENDING", "CLAIMED"])).order_by(WorkflowTask.created_at.desc())
        open_tasks = list((await self.session.execute(stmt)).scalars().all())
        my_tasks: List[WorkflowTaskResponse] = []
        for t in open_tasks:
            inst = await self.inst_repo.get_by_id(t.instance_id)
            if not inst:
                continue
            wf_ver = await self.def_repo.get_version_by_id(inst.version_id)
            try:
                await self._authorize_actor_for_task(instance=inst, wf_ver=wf_ver, task=t, actor_id=user_id)
                my_tasks.append(WorkflowTaskResponse.model_validate(t))
            except AuthorizationException:
                continue
        return my_tasks

    async def get_analytics(self, scope_filter: Optional[ScopeQueryFilter] = None) -> WorkflowAnalyticsResponse:
        inst_stmt = select(WorkflowInstance)
        if scope_filter is not None:
            inst_stmt = scope_filter.apply_to_select(
                inst_stmt,
                org_unit_column=WorkflowInstance.org_unit_id,
                owner_user_column=WorkflowInstance.initiator_id,
            )
        instances = list((await self.session.execute(inst_stmt)).scalars().all())
        inst_ids = {i.id for i in instances}

        now = datetime.now(timezone.utc)
        task_stmt = select(WorkflowTask)
        if inst_ids:
            task_stmt = task_stmt.where(WorkflowTask.instance_id.in_(inst_ids))
            tasks = list((await self.session.execute(task_stmt)).scalars().all())
        else:
            tasks = []

        return WorkflowAnalyticsResponse(
            total_instances=len(instances),
            active_instances=sum(1 for i in instances if i.status in ("SUBMITTED", "IN_PROGRESS", "PENDING_APPROVAL", "RESUBMITTED")),
            approved_instances=sum(1 for i in instances if i.status == "APPROVED"),
            completed_instances=sum(1 for i in instances if i.status in ("COMPLETED", "CLOSED")),
            rejected_instances=sum(1 for i in instances if i.status == "REJECTED"),
            pending_tasks=sum(1 for t in tasks if t.status in ("PENDING", "CLAIMED")),
            overdue_tasks=sum(1 for t in tasks if t.status in ("PENDING", "CLAIMED") and t.due_at and t.due_at <= now),
            escalated_tasks=sum(1 for t in tasks if t.escalation_level > 0),
        )
