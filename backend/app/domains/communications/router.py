import uuid
from typing import List
from fastapi import APIRouter, Depends, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_correlation_id
from app.database.dependencies import get_db
from app.domains.communications.models import CommunicationCampaign, ScheduledReport
from app.domains.communications.schemas import (
    CommunicationCampaignCreate,
    CommunicationCampaignResponse,
    ExecutiveKPIDashboardResponse,
    ReportSnapshotResponse,
    ScheduledReportCreate,
    ScheduledReportResponse,
)
from app.domains.communications.services import IntelligenceService
from app.platform.access_control.enforcement import AuthorizationContext, require_permission
from app.schemas.response import APIResponse

router = APIRouter(prefix="/communications", tags=["Integration, Communications & Intelligence"])


def get_intelligence_service(session: AsyncSession = Depends(get_db)) -> IntelligenceService:
    return IntelligenceService(session)


@router.get(
    "/executive-kpis",
    response_model=APIResponse[ExecutiveKPIDashboardResponse],
    status_code=status.HTTP_200_OK,
    summary="Get Live Executive Institutional KPIs",
)
async def get_executive_kpis(
    request: Request,
    _authz: AuthorizationContext = Depends(require_permission("analytics:report:read")),
    service: IntelligenceService = Depends(get_intelligence_service),
) -> APIResponse[ExecutiveKPIDashboardResponse]:
    kpis = await service.compute_executive_kpis()
    return APIResponse(
        success=True,
        data=kpis,
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.post(
    "/campaigns",
    response_model=APIResponse[CommunicationCampaignResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Create & Dispatch Targeted Broadcast Campaign",
)
async def dispatch_campaign(
    data: CommunicationCampaignCreate,
    request: Request,
    authz: AuthorizationContext = Depends(require_permission("communications:campaign:manage")),
    service: IntelligenceService = Depends(get_intelligence_service),
) -> APIResponse[CommunicationCampaignResponse]:
    camp = await service.create_and_dispatch_campaign(data, actor_id=authz.subject_id)
    await service.session.commit()
    return APIResponse(
        success=True,
        data=camp,
        message=f"Campaign '{camp.campaign_code}' dispatched to {camp.dispatched_count} recipients.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.get(
    "/campaigns",
    response_model=APIResponse[List[CommunicationCampaignResponse]],
    status_code=status.HTTP_200_OK,
    summary="List Broadcast Campaigns",
)
async def list_campaigns(
    request: Request,
    _authz: AuthorizationContext = Depends(require_permission("analytics:report:read")),
    service: IntelligenceService = Depends(get_intelligence_service),
) -> APIResponse[List[CommunicationCampaignResponse]]:
    rows = (await service.session.execute(select(CommunicationCampaign).order_by(CommunicationCampaign.created_at.desc()))).scalars().all()
    return APIResponse(
        success=True,
        data=[CommunicationCampaignResponse.model_validate(r) for r in rows],
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.post(
    "/reports",
    response_model=APIResponse[ScheduledReportResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Create Scheduled Institutional Report",
)
async def create_scheduled_report(
    data: ScheduledReportCreate,
    request: Request,
    _authz: AuthorizationContext = Depends(require_permission("analytics:report:manage")),
    service: IntelligenceService = Depends(get_intelligence_service),
) -> APIResponse[ScheduledReportResponse]:
    rep = await service.create_scheduled_report(data)
    await service.session.commit()
    return APIResponse(
        success=True,
        data=rep,
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.get(
    "/reports",
    response_model=APIResponse[List[ScheduledReportResponse]],
    status_code=status.HTTP_200_OK,
    summary="List Scheduled Reports",
)
async def list_scheduled_reports(
    request: Request,
    _authz: AuthorizationContext = Depends(require_permission("analytics:report:read")),
    service: IntelligenceService = Depends(get_intelligence_service),
) -> APIResponse[List[ScheduledReportResponse]]:
    rows = (await service.session.execute(select(ScheduledReport).order_by(ScheduledReport.report_code.asc()))).scalars().all()
    return APIResponse(
        success=True,
        data=[ScheduledReportResponse.model_validate(r) for r in rows],
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.post(
    "/reports/{report_id}/run",
    response_model=APIResponse[ReportSnapshotResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Execute Scheduled Report & Persist Snapshot",
)
async def run_scheduled_report(
    report_id: uuid.UUID,
    request: Request,
    authz: AuthorizationContext = Depends(require_permission("analytics:report:manage")),
    service: IntelligenceService = Depends(get_intelligence_service),
) -> APIResponse[ReportSnapshotResponse]:
    snap = await service.execute_scheduled_report(report_id, actor_id=authz.subject_id)
    await service.session.commit()
    return APIResponse(
        success=True,
        data=snap,
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )
