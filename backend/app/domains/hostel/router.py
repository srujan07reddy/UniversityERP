import uuid
from datetime import date
from typing import List
from fastapi import APIRouter, Depends, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictException, NotFoundException
from app.core.logging import get_correlation_id
from app.database.dependencies import get_db
from app.domains.hostel.models import HostelAllocation, HostelBlock, HostelRoom
from app.domains.hostel.schemas import (
    HostelAllocationCreate,
    HostelAllocationResponse,
    HostelBlockCreate,
    HostelBlockResponse,
    HostelRoomCreate,
    HostelRoomResponse,
)
from app.platform.access_control.enforcement import AuthorizationContext, require_permission
from app.schemas.response import APIResponse

router = APIRouter(prefix="/hostel", tags=["Hostel & Residential Operations"])


@router.post("/blocks", response_model=APIResponse[HostelBlockResponse], status_code=status.HTTP_201_CREATED)
async def create_hostel_block(
    data: HostelBlockCreate,
    request: Request,
    _authz: AuthorizationContext = Depends(require_permission("operations:hostel:manage")),
    session: AsyncSession = Depends(get_db),
) -> APIResponse[HostelBlockResponse]:
    if (await session.execute(select(HostelBlock).where(HostelBlock.block_code == data.block_code))).scalars().first():
        raise ConflictException(f"Hostel block '{data.block_code}' already exists")
    blk = HostelBlock(**data.model_dump())
    session.add(blk)
    await session.flush()
    await session.commit()
    await session.refresh(blk)
    return APIResponse(success=True, data=HostelBlockResponse.model_validate(blk), request_id=request.headers.get("X-Request-ID") or get_correlation_id())


@router.post("/rooms", response_model=APIResponse[HostelRoomResponse], status_code=status.HTTP_201_CREATED)
async def create_hostel_room(
    data: HostelRoomCreate,
    request: Request,
    _authz: AuthorizationContext = Depends(require_permission("operations:hostel:manage")),
    session: AsyncSession = Depends(get_db),
) -> APIResponse[HostelRoomResponse]:
    room = HostelRoom(**data.model_dump(), occupied_count=0, status="AVAILABLE")
    session.add(room)
    await session.flush()
    await session.commit()
    await session.refresh(room)
    return APIResponse(success=True, data=HostelRoomResponse.model_validate(room), request_id=request.headers.get("X-Request-ID") or get_correlation_id())


@router.get("/rooms", response_model=APIResponse[List[HostelRoomResponse]], status_code=status.HTTP_200_OK)
async def list_hostel_rooms(
    request: Request,
    _authz: AuthorizationContext = Depends(require_permission("operations:facility:read")),
    session: AsyncSession = Depends(get_db),
) -> APIResponse[List[HostelRoomResponse]]:
    rows = (await session.execute(select(HostelRoom).order_by(HostelRoom.room_number.asc()))).scalars().all()
    return APIResponse(success=True, data=[HostelRoomResponse.model_validate(r) for r in rows], request_id=request.headers.get("X-Request-ID") or get_correlation_id())


@router.post("/allocations", response_model=APIResponse[HostelAllocationResponse], status_code=status.HTTP_201_CREATED)
async def allocate_hostel_room(
    data: HostelAllocationCreate,
    request: Request,
    _authz: AuthorizationContext = Depends(require_permission("operations:hostel:manage")),
    session: AsyncSession = Depends(get_db),
) -> APIResponse[HostelAllocationResponse]:
    room = (await session.execute(select(HostelRoom).where(HostelRoom.id == data.room_id).with_for_update())).scalars().first()
    if not room:
        raise NotFoundException("Hostel room not found")
    if room.occupied_count >= room.capacity:
        raise ConflictException(f"Room {room.room_number} is at full capacity ({room.capacity})")

    alloc = HostelAllocation(**data.model_dump(), status="ACTIVE")
    session.add(alloc)
    room.occupied_count += 1
    room.status = "FULL" if room.occupied_count >= room.capacity else "AVAILABLE"
    await session.flush()
    await session.commit()
    await session.refresh(alloc)
    return APIResponse(success=True, data=HostelAllocationResponse.model_validate(alloc), request_id=request.headers.get("X-Request-ID") or get_correlation_id())


@router.post("/allocations/{allocation_id}/vacate", response_model=APIResponse[HostelAllocationResponse], status_code=status.HTTP_200_OK)
async def vacate_hostel_room(
    allocation_id: uuid.UUID,
    request: Request,
    _authz: AuthorizationContext = Depends(require_permission("operations:hostel:manage")),
    session: AsyncSession = Depends(get_db),
) -> APIResponse[HostelAllocationResponse]:
    alloc = (await session.execute(select(HostelAllocation).where(HostelAllocation.id == allocation_id))).scalars().first()
    if not alloc:
        raise NotFoundException("Hostel allocation not found")
    if alloc.status == "VACATED":
        raise ConflictException("Allocation is already VACATED")
    room = (await session.execute(select(HostelRoom).where(HostelRoom.id == alloc.room_id).with_for_update())).scalars().first()
    alloc.status = "VACATED"
    alloc.vacated_on = date.today()
    if room and room.occupied_count > 0:
        room.occupied_count -= 1
        room.status = "AVAILABLE"
    await session.flush()
    await session.commit()
    await session.refresh(alloc)
    return APIResponse(success=True, data=HostelAllocationResponse.model_validate(alloc), request_id=request.headers.get("X-Request-ID") or get_correlation_id())
