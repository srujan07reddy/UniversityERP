import uuid
from datetime import datetime, timezone
from typing import List
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AuthorizationException, ConflictException, NotFoundException
from app.domains.research.models import IQACQualityRecord, ResearchProject
from app.domains.research.schemas import (
    IQACQualityRecordCreate,
    IQACQualityRecordResponse,
    ResearchProjectCreate,
    ResearchProjectResponse,
)
from app.platform.access_control.scope_filter import ScopeQueryFilter
from app.platform.audit.schemas import AuditLogCreate
from app.platform.audit.services import AuditService


class ResearchIQACService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.audit = AuditService(session)

    async def create_project(self, data: ResearchProjectCreate, *, actor_id: uuid.UUID) -> ResearchProjectResponse:
        if (await self.session.execute(select(ResearchProject).where(ResearchProject.project_code == data.project_code))).scalars().first():
            raise ConflictException(f"Research project '{data.project_code}' already exists")
        proj = ResearchProject(**data.model_dump(), status="ACTIVE")
        self.session.add(proj)
        await self.session.flush()
        await self.audit.record(
            AuditLogCreate(
                module="research",
                action="RESEARCH_GRANT_CREATED",
                entity_type="RESEARCH_PROJECT",
                entity_id=proj.id,
                actor_id=actor_id,
                org_unit_id=proj.department_id,
                summary=f"Created research project {proj.project_code} ({proj.funding_agency})",
            )
        )
        await self.session.refresh(proj)
        return ResearchProjectResponse.model_validate(proj)

    async def list_projects(self, *, scope_filter: ScopeQueryFilter) -> List[ResearchProjectResponse]:
        stmt = scope_filter.apply_to_select(
            select(ResearchProject).order_by(ResearchProject.created_at.desc()),
            org_unit_column=ResearchProject.department_id,
        )
        rows = (await self.session.execute(stmt)).scalars().all()
        return [ResearchProjectResponse.model_validate(r) for r in rows]

    async def submit_iqac_record(
        self, data: IQACQualityRecordCreate, *, actor_id: uuid.UUID
    ) -> IQACQualityRecordResponse:
        if (await self.session.execute(select(IQACQualityRecord).where(IQACQualityRecord.record_code == data.record_code))).scalars().first():
            raise ConflictException(f"IQAC record '{data.record_code}' already exists")
        rec = IQACQualityRecord(**data.model_dump(), submitted_by_id=actor_id, status="SUBMITTED")
        self.session.add(rec)
        await self.session.flush()
        await self.session.refresh(rec)
        return IQACQualityRecordResponse.model_validate(rec)

    async def verify_iqac_record(self, record_id: uuid.UUID, *, actor_id: uuid.UUID) -> IQACQualityRecordResponse:
        rec = (await self.session.execute(select(IQACQualityRecord).where(IQACQualityRecord.id == record_id))).scalars().first()
        if not rec:
            raise NotFoundException(f"IQAC record '{record_id}' not found")
        if rec.submitted_by_id == actor_id:
            raise AuthorizationException("SoD violation: IQAC submitter cannot self-verify quality evidence.")
        rec.verified_by_id = actor_id
        rec.verified_at = datetime.now(timezone.utc)
        rec.status = "VERIFIED"
        await self.session.flush()
        await self.session.refresh(rec)
        return IQACQualityRecordResponse.model_validate(rec)
