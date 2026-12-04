import uuid
from typing import List, Optional
from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_correlation_id
from app.database.dependencies import get_db
from app.platform.access_control.enforcement import AuthorizationContext, require_permission
from app.platform.identity.dependencies import get_current_user
from app.platform.identity.models import User
from app.platform.workflows.schemas import (
    WorkflowAnalyticsResponse,
    WorkflowDefinitionCreate,
    WorkflowDefinitionResponse,
    WorkflowForwardRequest,
    WorkflowInstanceCreate,
    WorkflowInstanceResponse,
    WorkflowReasonRequest,
    WorkflowResubmitRequest,
    WorkflowTaskActionRequest,
    WorkflowTaskResponse,
    WorkflowVersionCreate,
    WorkflowVersionResponse,
)
from app.platform.workflows.services import WorkflowDefinitionService, WorkflowEngineService
from app.schemas.response import APIResponse

router = APIRouter(prefix="/workflows", tags=["Governance & Workflow Engine"])


def get_def_service(session: AsyncSession = Depends(get_db)) -> WorkflowDefinitionService:
    return WorkflowDefinitionService(session)


def get_engine_service(session: AsyncSession = Depends(get_db)) -> WorkflowEngineService:
    return WorkflowEngineService(session)


# ==============================================================================
# 1. Workflow Definitions & Versions (Administration)
# ==============================================================================

@router.post(
    "/definitions",
    response_model=APIResponse[WorkflowDefinitionResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Create Configurable Workflow Definition",
)
async def create_definition(
    data: WorkflowDefinitionCreate,
    request: Request,
    authz: AuthorizationContext = Depends(require_permission("access:role:manage")),
    service: WorkflowDefinitionService = Depends(get_def_service),
) -> APIResponse[WorkflowDefinitionResponse]:
    created = await service.create_definition(data, actor_id=authz.subject_id)
    await service.session.commit()
    return APIResponse(
        success=True,
        data=created,
        message=f"Workflow definition '{created.code}' created (v1 DRAFT).",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.get(
    "/definitions",
    response_model=APIResponse[List[WorkflowDefinitionResponse]],
    status_code=status.HTTP_200_OK,
    summary="List Workflow Definitions",
)
async def list_definitions(
    request: Request,
    module: Optional[str] = Query(None),
    _current_user: User = Depends(get_current_user),
    service: WorkflowDefinitionService = Depends(get_def_service),
) -> APIResponse[List[WorkflowDefinitionResponse]]:
    items = await service.list_definitions(module=module)
    return APIResponse(
        success=True,
        data=items,
        message=f"Retrieved {len(items)} workflow definitions.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.post(
    "/definitions/{definition_id}/versions",
    response_model=APIResponse[WorkflowVersionResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Create New Draft Workflow Version",
)
async def create_definition_version(
    definition_id: uuid.UUID,
    data: WorkflowVersionCreate,
    request: Request,
    authz: AuthorizationContext = Depends(require_permission("access:role:manage")),
    service: WorkflowDefinitionService = Depends(get_def_service),
) -> APIResponse[WorkflowVersionResponse]:
    ver = await service.create_version(definition_id, data, actor_id=authz.subject_id)
    await service.session.commit()
    return APIResponse(
        success=True,
        data=ver,
        message=f"Workflow version {ver.version} created in DRAFT.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.put(
    "/versions/{version_id}",
    response_model=APIResponse[WorkflowVersionResponse],
    status_code=status.HTTP_200_OK,
    summary="Edit Unpublished Draft Workflow Version",
)
async def update_draft_version(
    version_id: uuid.UUID,
    data: WorkflowVersionCreate,
    request: Request,
    authz: AuthorizationContext = Depends(require_permission("access:role:manage")),
    service: WorkflowDefinitionService = Depends(get_def_service),
) -> APIResponse[WorkflowVersionResponse]:
    updated = await service.update_draft_version(version_id, data, actor_id=authz.subject_id)
    await service.session.commit()
    return APIResponse(
        success=True,
        data=updated,
        message=f"Draft workflow version {updated.version} updated.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.post(
    "/versions/{version_id}/publish",
    response_model=APIResponse[WorkflowVersionResponse],
    status_code=status.HTTP_200_OK,
    summary="Publish & Activate Workflow Version (Makes Version Immutable)",
)
async def publish_version(
    version_id: uuid.UUID,
    request: Request,
    activate: bool = Query(True),
    authz: AuthorizationContext = Depends(require_permission("access:role:manage")),
    service: WorkflowDefinitionService = Depends(get_def_service),
) -> APIResponse[WorkflowVersionResponse]:
    ver = await service.publish_and_activate_version(version_id, actor_id=authz.subject_id, activate=activate)
    await service.session.commit()
    return APIResponse(
        success=True,
        data=ver,
        message=f"Workflow version {ver.version} {'activated' if activate else 'published'}.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


# ==============================================================================
# 2. Workflow Instances Lifecycle
# ==============================================================================

@router.post(
    "/instances",
    response_model=APIResponse[WorkflowInstanceResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Start Workflow Instance",
)
async def start_workflow_instance(
    data: WorkflowInstanceCreate,
    request: Request,
    current_user: User = Depends(get_current_user),
    service: WorkflowEngineService = Depends(get_engine_service),
) -> APIResponse[WorkflowInstanceResponse]:
    created = await service.start_instance(data, initiator_id=current_user.id)
    await service.session.commit()
    return APIResponse(
        success=True,
        data=created,
        message=f"Workflow instance '{created.instance_code}' created ({created.status}).",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.get(
    "/instances",
    response_model=APIResponse[List[WorkflowInstanceResponse]],
    status_code=status.HTTP_200_OK,
    summary="List Workflow Instances",
)
async def list_workflow_instances(
    request: Request,
    status_filter: Optional[str] = Query(None, alias="status"),
    module: Optional[str] = Query(None),
    initiator_id: Optional[uuid.UUID] = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    current_user: User = Depends(get_current_user),
    service: WorkflowEngineService = Depends(get_engine_service),
) -> APIResponse[List[WorkflowInstanceResponse]]:
    # Users can always view their own initiated instances; institutional listing uses initiator filter or role scope
    eff_initiator = initiator_id or current_user.id
    items = await service.list_instances(
        status_filter=status_filter,
        module=module,
        initiator_id=eff_initiator,
        skip=skip,
        limit=limit,
    )
    return APIResponse(
        success=True,
        data=items,
        message=f"Retrieved {len(items)} workflow instances.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.get(
    "/instances/{instance_id}",
    response_model=APIResponse[WorkflowInstanceResponse],
    status_code=status.HTTP_200_OK,
    summary="Get Workflow Instance Details",
)
async def get_workflow_instance(
    instance_id: uuid.UUID,
    request: Request,
    _current_user: User = Depends(get_current_user),
    service: WorkflowEngineService = Depends(get_engine_service),
) -> APIResponse[WorkflowInstanceResponse]:
    inst = await service.get_instance(instance_id)
    return APIResponse(
        success=True,
        data=inst,
        message="Workflow instance retrieved.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.post(
    "/instances/{instance_id}/submit",
    response_model=APIResponse[WorkflowInstanceResponse],
    status_code=status.HTTP_200_OK,
    summary="Submit Draft Workflow Instance",
)
async def submit_workflow_instance(
    instance_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    service: WorkflowEngineService = Depends(get_engine_service),
) -> APIResponse[WorkflowInstanceResponse]:
    inst = await service.submit_instance(instance_id, actor_id=current_user.id)
    await service.session.commit()
    return APIResponse(
        success=True,
        data=inst,
        message=f"Workflow submitted ({inst.status}).",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.post(
    "/instances/{instance_id}/resubmit",
    response_model=APIResponse[WorkflowInstanceResponse],
    status_code=status.HTTP_200_OK,
    summary="Resubmit Returned Workflow Instance",
)
async def resubmit_workflow_instance(
    instance_id: uuid.UUID,
    data: WorkflowResubmitRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    service: WorkflowEngineService = Depends(get_engine_service),
) -> APIResponse[WorkflowInstanceResponse]:
    inst = await service.resubmit_instance(instance_id, data, actor_id=current_user.id)
    await service.session.commit()
    return APIResponse(
        success=True,
        data=inst,
        message=f"Workflow resubmitted ({inst.status}).",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.post(
    "/instances/{instance_id}/complete",
    response_model=APIResponse[WorkflowInstanceResponse],
    status_code=status.HTTP_200_OK,
    summary="Execute & Complete Approved Workflow Instance",
)
async def complete_workflow_instance(
    instance_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    service: WorkflowEngineService = Depends(get_engine_service),
) -> APIResponse[WorkflowInstanceResponse]:
    inst = await service.complete_approved_instance(instance_id, actor_id=current_user.id)
    await service.session.commit()
    return APIResponse(
        success=True,
        data=inst,
        message=f"Workflow '{inst.instance_code}' completed.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.post(
    "/instances/{instance_id}/suspend",
    response_model=APIResponse[WorkflowInstanceResponse],
    status_code=status.HTTP_200_OK,
    summary="Suspend Workflow Instance (Pauses SLA)",
)
async def suspend_workflow_instance(
    instance_id: uuid.UUID,
    data: WorkflowReasonRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    service: WorkflowEngineService = Depends(get_engine_service),
) -> APIResponse[WorkflowInstanceResponse]:
    inst = await service.suspend_instance(instance_id, data, actor_id=current_user.id)
    await service.session.commit()
    return APIResponse(
        success=True,
        data=inst,
        message="Workflow placed ON_HOLD (SLA paused).",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.post(
    "/instances/{instance_id}/resume",
    response_model=APIResponse[WorkflowInstanceResponse],
    status_code=status.HTTP_200_OK,
    summary="Resume Suspended Workflow Instance",
)
async def resume_workflow_instance(
    instance_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    service: WorkflowEngineService = Depends(get_engine_service),
) -> APIResponse[WorkflowInstanceResponse]:
    inst = await service.resume_instance(instance_id, actor_id=current_user.id)
    await service.session.commit()
    return APIResponse(
        success=True,
        data=inst,
        message="Workflow resumed.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.post(
    "/instances/{instance_id}/cancel",
    response_model=APIResponse[WorkflowInstanceResponse],
    status_code=status.HTTP_200_OK,
    summary="Cancel Workflow Instance",
)
async def cancel_workflow_instance(
    instance_id: uuid.UUID,
    data: WorkflowReasonRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    service: WorkflowEngineService = Depends(get_engine_service),
) -> APIResponse[WorkflowInstanceResponse]:
    inst = await service.cancel_instance(instance_id, data, actor_id=current_user.id)
    await service.session.commit()
    return APIResponse(
        success=True,
        data=inst,
        message="Workflow cancelled.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.post(
    "/instances/{instance_id}/reopen",
    response_model=APIResponse[WorkflowInstanceResponse],
    status_code=status.HTTP_200_OK,
    summary="Reopen Terminal Workflow Instance (Audited)",
)
async def reopen_workflow_instance(
    instance_id: uuid.UUID,
    data: WorkflowReasonRequest,
    request: Request,
    authz: AuthorizationContext = Depends(require_permission("access:role:manage")),
    service: WorkflowEngineService = Depends(get_engine_service),
) -> APIResponse[WorkflowInstanceResponse]:
    inst = await service.reopen_instance(instance_id, data, actor_id=authz.subject_id)
    await service.session.commit()
    return APIResponse(
        success=True,
        data=inst,
        message="Workflow reopened.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


# ==============================================================================
# 3. Task Inbox, Decisions, SLA Scan & Analytics
# ==============================================================================

@router.get(
    "/tasks/my-tasks",
    response_model=APIResponse[List[WorkflowTaskResponse]],
    status_code=status.HTTP_200_OK,
    summary="List Pending Workflow Tasks Eligible for Current User",
)
async def list_my_workflow_tasks(
    request: Request,
    current_user: User = Depends(get_current_user),
    service: WorkflowEngineService = Depends(get_engine_service),
) -> APIResponse[List[WorkflowTaskResponse]]:
    tasks = await service.list_my_tasks(current_user.id)
    return APIResponse(
        success=True,
        data=tasks,
        message=f"Retrieved {len(tasks)} eligible workflow tasks.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.post(
    "/tasks/{task_id}/claim",
    response_model=APIResponse[WorkflowTaskResponse],
    status_code=status.HTTP_200_OK,
    summary="Claim Role-Pooled Workflow Task",
)
async def claim_workflow_task(
    task_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    service: WorkflowEngineService = Depends(get_engine_service),
) -> APIResponse[WorkflowTaskResponse]:
    task = await service.claim_task(task_id, actor_id=current_user.id)
    await service.session.commit()
    return APIResponse(
        success=True,
        data=task,
        message="Task claimed successfully.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.post(
    "/tasks/{task_id}/approve",
    response_model=APIResponse[WorkflowInstanceResponse],
    status_code=status.HTTP_200_OK,
    summary="Approve Workflow Task",
)
async def approve_workflow_task(
    task_id: uuid.UUID,
    data: WorkflowTaskActionRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    service: WorkflowEngineService = Depends(get_engine_service),
) -> APIResponse[WorkflowInstanceResponse]:
    inst = await service.process_task_decision(task_id, "APPROVE", data, actor_id=current_user.id)
    await service.session.commit()
    return APIResponse(
        success=True,
        data=inst,
        message=f"Task approved (workflow status: {inst.status}).",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.post(
    "/tasks/{task_id}/reject",
    response_model=APIResponse[WorkflowInstanceResponse],
    status_code=status.HTTP_200_OK,
    summary="Reject Workflow Task",
)
async def reject_workflow_task(
    task_id: uuid.UUID,
    data: WorkflowTaskActionRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    service: WorkflowEngineService = Depends(get_engine_service),
) -> APIResponse[WorkflowInstanceResponse]:
    inst = await service.process_task_decision(task_id, "REJECT", data, actor_id=current_user.id)
    await service.session.commit()
    return APIResponse(
        success=True,
        data=inst,
        message="Task rejected.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.post(
    "/tasks/{task_id}/request-changes",
    response_model=APIResponse[WorkflowInstanceResponse],
    status_code=status.HTTP_200_OK,
    summary="Request Changes on Workflow Task",
)
async def request_changes_workflow_task(
    task_id: uuid.UUID,
    data: WorkflowTaskActionRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    service: WorkflowEngineService = Depends(get_engine_service),
) -> APIResponse[WorkflowInstanceResponse]:
    inst = await service.process_task_decision(task_id, "REQUEST_CHANGES", data, actor_id=current_user.id)
    await service.session.commit()
    return APIResponse(
        success=True,
        data=inst,
        message="Changes requested on workflow.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.post(
    "/tasks/{task_id}/forward",
    response_model=APIResponse[WorkflowTaskResponse],
    status_code=status.HTTP_200_OK,
    summary="Forward Workflow Task",
)
async def forward_workflow_task(
    task_id: uuid.UUID,
    data: WorkflowForwardRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    service: WorkflowEngineService = Depends(get_engine_service),
) -> APIResponse[WorkflowTaskResponse]:
    task = await service.forward_task(task_id, data, actor_id=current_user.id)
    await service.session.commit()
    return APIResponse(
        success=True,
        data=task,
        message="Task forwarded.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.post(
    "/sla/process",
    response_model=APIResponse[dict],
    status_code=status.HTTP_200_OK,
    summary="Evaluate Pending Workflow SLA Warnings and Escalations",
)
async def process_workflow_sla(
    request: Request,
    _authz: AuthorizationContext = Depends(require_permission("access:role:manage")),
    service: WorkflowEngineService = Depends(get_engine_service),
) -> APIResponse[dict]:
    res = await service.process_sla_escalations()
    await service.session.commit()
    return APIResponse(
        success=True,
        data=res,
        message=f"SLA scan complete: {res['warnings_sent']} warnings, {res['escalations_triggered']} escalations.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.get(
    "/analytics",
    response_model=APIResponse[WorkflowAnalyticsResponse],
    status_code=status.HTTP_200_OK,
    summary="Get Scoped Workflow Operational Analytics",
)
async def get_workflow_analytics(
    request: Request,
    authz: AuthorizationContext = Depends(require_permission("audit:log:read")),
    service: WorkflowEngineService = Depends(get_engine_service),
) -> APIResponse[WorkflowAnalyticsResponse]:
    stats = await service.get_analytics(scope_filter=authz.scope_filter)
    return APIResponse(
        success=True,
        data=stats,
        message="Workflow analytics retrieved.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )
