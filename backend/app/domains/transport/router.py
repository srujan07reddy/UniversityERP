import uuid
from typing import List
from fastapi import APIRouter, Depends, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictException, NotFoundException
from app.core.logging import get_correlation_id
from app.database.dependencies import get_db
from app.domains.transport.models import TransportPass, TransportRoute
from app.domains.transport.schemas import (
    TransportPassCreate,
    TransportPassResponse,
    TransportRouteCreate,
    TransportRouteResponse,
)
from app.platform.access_control.enforcement import AuthorizationContext, require_permission
from app.schemas.response import APIResponse

router = APIRouter(prefix="/transport", tags=["Campus Transport"])


@router.post("/routes", response_model=APIResponse[TransportRouteResponse], status_code=status.HTTP_201_CREATED)
async def create_transport_route(
    data: TransportRouteCreate,
    request: Request,
    _authz: AuthorizationContext = Depends(require_permission("operations:transport:manage")),
    session: AsyncSession = Depends(get_db),
) -> APIResponse[TransportRouteResponse]:
    if (await session.execute(select(TransportRoute).where(TransportRoute.route_code == data.route_code))).scalars().first():
        raise ConflictException(f"Route '{data.route_code}' already exists")
    route = TransportRoute(**data.model_dump(), occupied_seats=0)
    session.add(route)
    await session.flush()
    await session.commit()
    await session.refresh(route)
    return APIResponse(success=True, data=TransportRouteResponse.model_validate(route), request_id=request.headers.get("X-Request-ID") or get_correlation_id())


@router.get("/routes", response_model=APIResponse[List[TransportRouteResponse]], status_code=status.HTTP_200_OK)
async def list_transport_routes(
    request: Request,
    _authz: AuthorizationContext = Depends(require_permission("operations:facility:read")),
    session: AsyncSession = Depends(get_db),
) -> APIResponse[List[TransportRouteResponse]]:
    rows = (await session.execute(select(TransportRoute).order_by(TransportRoute.route_code.asc()))).scalars().all()
    return APIResponse(success=True, data=[TransportRouteResponse.model_validate(r) for r in rows], request_id=request.headers.get("X-Request-ID") or get_correlation_id())


@router.post("/passes", response_model=APIResponse[TransportPassResponse], status_code=status.HTTP_201_CREATED)
async def issue_transport_pass(
    data: TransportPassCreate,
    request: Request,
    _authz: AuthorizationContext = Depends(require_permission("operations:transport:manage")),
    session: AsyncSession = Depends(get_db),
) -> APIResponse[TransportPassResponse]:
    route = (await session.execute(select(TransportRoute).where(TransportRoute.id == data.route_id).with_for_update())).scalars().first()
    if not route:
        raise NotFoundException("Transport route not found")
    if route.occupied_seats >= route.seat_capacity:
        raise ConflictException(f"Route {route.route_code} has no available seats")

    tpass = TransportPass(
        pass_code=f"TR-{route.route_code[:6]}-{uuid.uuid4().hex[:5].upper()}",
        route_id=route.id,
        student_id=data.student_id,
        boarding_stop=data.boarding_stop,
        valid_until=data.valid_until,
        status="ACTIVE",
    )
    session.add(tpass)
    route.occupied_seats += 1
    await session.flush()
    await session.commit()
    await session.refresh(tpass)
    return APIResponse(success=True, data=TransportPassResponse.model_validate(tpass), request_id=request.headers.get("X-Request-ID") or get_correlation_id())
