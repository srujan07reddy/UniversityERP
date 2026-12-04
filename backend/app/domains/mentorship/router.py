import uuid
from typing import List
from fastapi import APIRouter, Depends, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictException, NotFoundException
from app.core.logging import get_correlation_id
from app.database.dependencies import get_db
from app.domains.mentorship.models import MentorAssignment, MentorshipSession
from app.domains.mentorship.schemas import (
    MentorAssignmentCreate,
    MentorAssignmentResponse,
    MentorshipSessionCreate,
    MentorshipSessionResponse,
)
from app.platform.access_control.enforcement import AuthorizationContext, require_permission
from app.schemas.response import APIResponse

router = APIRouter(prefix="/mentorship", tags=["Academic Mentorship"])


@router.post("/assignments", response_model=APIResponse[MentorAssignmentResponse], status_code=status.HTTP_201_CREATED)
async def create_mentor_assignment(
    data: MentorAssignmentCreate,
    request: Request,
    _authz: AuthorizationContext = Depends(require_permission("mentorship:session:manage")),
    session: AsyncSession = Depends(get_db),
) -> APIResponse[MentorAssignmentResponse]:
    existing = (
        await session.execute(
            select(MentorAssignment).where(
                MentorAssignment.mentor_staff_id == data.mentor_staff_id,
                MentorAssignment.student_id == data.student_id,
                MentorAssignment.academic_year_id == data.academic_year_id,
            )
        )
    ).scalars().first()
    if existing:
        raise ConflictException("Mentor assignment already exists for this academic year")
    obj = MentorAssignment(**data.model_dump(), status="ACTIVE")
    session.add(obj)
    await session.flush()
    await session.commit()
    await session.refresh(obj)
    return APIResponse(
        success=True,
        data=MentorAssignmentResponse.model_validate(obj),
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.post("/sessions", response_model=APIResponse[MentorshipSessionResponse], status_code=status.HTTP_201_CREATED)
async def record_mentorship_session(
    data: MentorshipSessionCreate,
    request: Request,
    _authz: AuthorizationContext = Depends(require_permission("mentorship:session:manage")),
    session: AsyncSession = Depends(get_db),
) -> APIResponse[MentorshipSessionResponse]:
    if not (await session.execute(select(MentorAssignment).where(MentorAssignment.id == data.assignment_id))).scalars().first():
        raise NotFoundException(f"Mentor assignment '{data.assignment_id}' not found")
    obj = MentorshipSession(**data.model_dump())
    session.add(obj)
    await session.flush()
    await session.commit()
    await session.refresh(obj)
    return APIResponse(
        success=True,
        data=MentorshipSessionResponse.model_validate(obj),
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.get("/assignments/{assignment_id}/sessions", response_model=APIResponse[List[MentorshipSessionResponse]], status_code=status.HTTP_200_OK)
async def list_mentorship_sessions(
    assignment_id: uuid.UUID,
    request: Request,
    _authz: AuthorizationContext = Depends(require_permission("mentorship:session:read")),
    session: AsyncSession = Depends(get_db),
) -> APIResponse[List[MentorshipSessionResponse]]:
    rows = (
        await session.execute(select(MentorshipSession).where(MentorshipSession.assignment_id == assignment_id))
    ).scalars().all()
    return APIResponse(
        success=True,
        data=[MentorshipSessionResponse.model_validate(r) for r in rows],
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )
