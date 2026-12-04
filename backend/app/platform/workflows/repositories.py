import uuid
from typing import List, Optional
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.platform.workflows.models import (
    WorkflowDefinition,
    WorkflowInstance,
    WorkflowTask,
    WorkflowVersion,
)


class WorkflowDefinitionRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_id(self, definition_id: uuid.UUID) -> Optional[WorkflowDefinition]:
        stmt = (
            select(WorkflowDefinition)
            .options(selectinload(WorkflowDefinition.versions).selectinload(WorkflowVersion.stages))
            .where(WorkflowDefinition.id == definition_id)
            .execution_options(populate_existing=True)
        )
        return (await self.session.execute(stmt)).scalars().first()

    async def get_by_code(self, code: str) -> Optional[WorkflowDefinition]:
        stmt = (
            select(WorkflowDefinition)
            .options(selectinload(WorkflowDefinition.versions).selectinload(WorkflowVersion.stages))
            .where(WorkflowDefinition.code == code)
        )
        return (await self.session.execute(stmt)).scalars().first()

    async def list_definitions(self, module: Optional[str] = None) -> List[WorkflowDefinition]:
        stmt = select(WorkflowDefinition).options(
            selectinload(WorkflowDefinition.versions).selectinload(WorkflowVersion.stages)
        )
        if module:
            stmt = stmt.where(WorkflowDefinition.module == module)
        stmt = stmt.order_by(WorkflowDefinition.code.asc())
        return list((await self.session.execute(stmt)).scalars().all())

    async def get_active_version(self, definition_id: uuid.UUID) -> Optional[WorkflowVersion]:
        stmt = (
            select(WorkflowVersion)
            .options(selectinload(WorkflowVersion.stages))
            .where(
                WorkflowVersion.definition_id == definition_id,
                WorkflowVersion.status == "ACTIVE",
            )
            .order_by(WorkflowVersion.version.desc())
        )
        return (await self.session.execute(stmt)).scalars().first()

    async def get_version_by_id(self, version_id: uuid.UUID) -> Optional[WorkflowVersion]:
        stmt = (
            select(WorkflowVersion)
            .options(selectinload(WorkflowVersion.stages))
            .where(WorkflowVersion.id == version_id)
            .execution_options(populate_existing=True)
        )
        return (await self.session.execute(stmt)).scalars().first()


class WorkflowInstanceRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_id(self, instance_id: uuid.UUID, *, lock: bool = False) -> Optional[WorkflowInstance]:
        stmt = (
            select(WorkflowInstance)
            .options(
                selectinload(WorkflowInstance.workflow_version).selectinload(WorkflowVersion.stages),
                selectinload(WorkflowInstance.tasks),
                selectinload(WorkflowInstance.actions),
            )
            .where(WorkflowInstance.id == instance_id)
        )
        if lock:
            stmt = stmt.with_for_update()
        else:
            stmt = stmt.execution_options(populate_existing=True)
        return (await self.session.execute(stmt)).scalars().first()

    async def get_by_idempotency_key(self, key: str) -> Optional[WorkflowInstance]:
        stmt = (
            select(WorkflowInstance)
            .options(
                selectinload(WorkflowInstance.tasks),
                selectinload(WorkflowInstance.actions),
            )
            .where(WorkflowInstance.idempotency_key == key)
        )
        return (await self.session.execute(stmt)).scalars().first()

    async def get_task_by_id(self, task_id: uuid.UUID, *, lock: bool = False) -> Optional[WorkflowTask]:
        stmt = select(WorkflowTask).where(WorkflowTask.id == task_id)
        if lock:
            stmt = stmt.with_for_update()
        else:
            stmt = stmt.execution_options(populate_existing=True)
        return (await self.session.execute(stmt)).scalars().first()

    async def list_instances(
        self,
        *,
        status: Optional[str] = None,
        module: Optional[str] = None,
        initiator_id: Optional[uuid.UUID] = None,
        skip: int = 0,
        limit: int = 100,
        stmt_modifier=None,
    ) -> List[WorkflowInstance]:
        stmt = select(WorkflowInstance).options(
            selectinload(WorkflowInstance.tasks),
            selectinload(WorkflowInstance.actions),
        )
        if status:
            stmt = stmt.where(WorkflowInstance.status == status)
        if module:
            stmt = stmt.where(WorkflowInstance.module == module)
        if initiator_id:
            stmt = stmt.where(WorkflowInstance.initiator_id == initiator_id)
        if stmt_modifier is not None:
            stmt = stmt_modifier(stmt)
        stmt = stmt.order_by(WorkflowInstance.created_at.desc()).offset(skip).limit(limit)
        return list((await self.session.execute(stmt)).scalars().all())
