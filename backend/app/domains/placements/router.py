import uuid
from typing import List
from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_correlation_id
from app.database.dependencies import get_db
from app.domains.placements.schemas import (
    PlacementApplicationCreate,
    PlacementApplicationResponse,
    PlacementCompanyCreate,
    PlacementCompanyResponse,
    PlacementDriveCreate,
    PlacementDriveResponse,
    PlacementOfferCreate,
    PlacementOfferResponse,
)
from app.domains.placements.services import PlacementService
from app.platform.access_control.enforcement import AuthorizationContext, require_permission
from app.schemas.response import APIResponse

router = APIRouter(prefix="/placements", tags=["Corporate Placements"])


def get_placement_service(session: AsyncSession = Depends(get_db)) -> PlacementService:
    return PlacementService(session)


@router.post("/companies", response_model=APIResponse[PlacementCompanyResponse], status_code=status.HTTP_201_CREATED)
async def create_company(
    data: PlacementCompanyCreate,
    request: Request,
    _authz: AuthorizationContext = Depends(require_permission("placement:drive:manage")),
    service: PlacementService = Depends(get_placement_service),
) -> APIResponse[PlacementCompanyResponse]:
    res = await service.create_company(data)
    await service.session.commit()
    return APIResponse(success=True, data=res, request_id=request.headers.get("X-Request-ID") or get_correlation_id())


@router.post("/drives", response_model=APIResponse[PlacementDriveResponse], status_code=status.HTTP_201_CREATED)
async def create_drive(
    data: PlacementDriveCreate,
    request: Request,
    authz: AuthorizationContext = Depends(require_permission("placement:drive:manage")),
    service: PlacementService = Depends(get_placement_service),
) -> APIResponse[PlacementDriveResponse]:
    res = await service.create_drive(data, actor_id=authz.subject_id)
    await service.session.commit()
    return APIResponse(success=True, data=res, request_id=request.headers.get("X-Request-ID") or get_correlation_id())


@router.get("/drives", response_model=APIResponse[List[PlacementDriveResponse]], status_code=status.HTTP_200_OK)
async def list_drives(
    request: Request,
    _authz: AuthorizationContext = Depends(require_permission("placement:drive:read")),
    service: PlacementService = Depends(get_placement_service),
) -> APIResponse[List[PlacementDriveResponse]]:
    res = await service.list_drives()
    return APIResponse(success=True, data=res, request_id=request.headers.get("X-Request-ID") or get_correlation_id())


@router.post("/drives/{drive_id}/apply", response_model=APIResponse[PlacementApplicationResponse], status_code=status.HTTP_201_CREATED)
async def apply_drive(
    drive_id: uuid.UUID,
    data: PlacementApplicationCreate,
    request: Request,
    _authz: AuthorizationContext = Depends(require_permission("placement:drive:read")),
    service: PlacementService = Depends(get_placement_service),
) -> APIResponse[PlacementApplicationResponse]:
    res = await service.apply_to_drive(drive_id, data)
    await service.session.commit()
    return APIResponse(success=True, data=res, request_id=request.headers.get("X-Request-ID") or get_correlation_id())


@router.post("/offers", response_model=APIResponse[PlacementOfferResponse], status_code=status.HTTP_201_CREATED)
async def issue_offer(
    data: PlacementOfferCreate,
    request: Request,
    authz: AuthorizationContext = Depends(require_permission("placement:drive:manage")),
    service: PlacementService = Depends(get_placement_service),
) -> APIResponse[PlacementOfferResponse]:
    res = await service.issue_offer(data, actor_id=authz.subject_id)
    await service.session.commit()
    return APIResponse(success=True, data=res, request_id=request.headers.get("X-Request-ID") or get_correlation_id())


@router.post("/offers/{offer_id}/verify", response_model=APIResponse[PlacementOfferResponse], status_code=status.HTTP_200_OK)
async def verify_offer(
    offer_id: uuid.UUID,
    request: Request,
    authz: AuthorizationContext = Depends(require_permission("placement:offer:verify")),
    service: PlacementService = Depends(get_placement_service),
) -> APIResponse[PlacementOfferResponse]:
    res = await service.verify_offer(offer_id, actor_id=authz.subject_id)
    await service.session.commit()
    return APIResponse(success=True, data=res, request_id=request.headers.get("X-Request-ID") or get_correlation_id())
