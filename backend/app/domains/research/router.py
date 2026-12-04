import uuid
from typing import List
from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_correlation_id
from app.database.dependencies import get_db
from app.domains.research.schemas import (
    IQACQualityRecordCreate,
    IQACQualityRecordResponse,
    ResearchProjectCreate,
    ResearchProjectResponse,
)
from app.domains.research.services import ResearchIQACService
from app.platform.access_control.enforcement import AuthorizationContext, require_permission
from app.schemas.response import APIResponse

router = APIRouter(prefix="/research", tags=["Research Grants & IQAC"])


def get_research_service(session: AsyncSession = Depends(get_db)) -> ResearchIQACService:
    return ResearchIQACService(session)


@router.post("/projects", response_model=APIResponse[ResearchProjectResponse], status_code=status.HTTP_201_CREATED)
async def create_research_project(
    data: ResearchProjectCreate,
    request: Request,
    authz: AuthorizationContext = Depends(require_permission("research:project:manage")),
    service: ResearchIQACService = Depends(get_research_service),
) -> APIResponse[ResearchProjectResponse]:
    res = await service.create_project(data, actor_id=authz.subject_id)
    await service.session.commit()
    return APIResponse(success=True, data=res, request_id=request.headers.get("X-Request-ID") or get_correlation_id())


@router.get("/projects", response_model=APIResponse[List[ResearchProjectResponse]], status_code=status.HTTP_200_OK)
async def list_research_projects(
    request: Request,
    authz: AuthorizationContext = Depends(require_permission("research:project:read")),
    service: ResearchIQACService = Depends(get_research_service),
) -> APIResponse[List[ResearchProjectResponse]]:
    res = await service.list_projects(scope_filter=authz.scope_filter)
    return APIResponse(success=True, data=res, request_id=request.headers.get("X-Request-ID") or get_correlation_id())


@router.post("/iqac/records", response_model=APIResponse[IQACQualityRecordResponse], status_code=status.HTTP_201_CREATED)
async def submit_iqac_record(
    data: IQACQualityRecordCreate,
    request: Request,
    authz: AuthorizationContext = Depends(require_permission("research:iqac:manage")),
    service: ResearchIQACService = Depends(get_research_service),
) -> APIResponse[IQACQualityRecordResponse]:
    res = await service.submit_iqac_record(data, actor_id=authz.subject_id)
    await service.session.commit()
    return APIResponse(success=True, data=res, request_id=request.headers.get("X-Request-ID") or get_correlation_id())


@router.post("/iqac/records/{record_id}/verify", response_model=APIResponse[IQACQualityRecordResponse], status_code=status.HTTP_200_OK)
async def verify_iqac_record(
    record_id: uuid.UUID,
    request: Request,
    authz: AuthorizationContext = Depends(require_permission("research:iqac:manage")),
    service: ResearchIQACService = Depends(get_research_service),
) -> APIResponse[IQACQualityRecordResponse]:
    res = await service.verify_iqac_record(record_id, actor_id=authz.subject_id)
    await service.session.commit()
    return APIResponse(success=True, data=res, request_id=request.headers.get("X-Request-ID") or get_correlation_id())
