import uuid
from datetime import datetime, timezone
from typing import List
from fastapi import APIRouter, Depends, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AuthorizationException, ConflictException, NotFoundException
from app.core.logging import get_correlation_id
from app.database.dependencies import get_db
from app.domains.wellbeing.models import CounsellingCase, CounsellingSession
from app.domains.wellbeing.schemas import (
    CounsellingCaseCreate,
    CounsellingCaseResponse,
    CounsellingSessionCreate,
    CounsellingSessionResponse,
)
from app.platform.access_control.enforcement import AuthorizationContext, require_permission
from app.schemas.response import APIResponse

router = APIRouter(prefix="/wellbeing", tags=["Isolated Student Counselling"])


@router.post("/cases", response_model=APIResponse[CounsellingCaseResponse], status_code=status.HTTP_201_CREATED)
async def open_counselling_case(
    data: CounsellingCaseCreate,
    request: Request,
    authz: AuthorizationContext = Depends(require_permission("wellbeing:case:manage")),
    session: AsyncSession = Depends(get_db),
) -> APIResponse[CounsellingCaseResponse]:
    if (await session.execute(select(CounsellingCase).where(CounsellingCase.case_code == data.case_code))).scalars().first():
        raise ConflictException(f"Counselling case '{data.case_code}' already exists")
    case = CounsellingCase(
        case_code=data.case_code,
        student_id=data.student_id,
        counselor_user_id=authz.subject_id,
        risk_level=data.risk_level,
        status="OPEN",
    )
    session.add(case)
    await session.flush()
    await session.commit()
    await session.refresh(case)
    return APIResponse(
        success=True,
        data=CounsellingCaseResponse.model_validate(case),
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.post("/cases/{case_id}/sessions", response_model=APIResponse[CounsellingSessionResponse], status_code=status.HTTP_201_CREATED)
async def add_counselling_session(
    case_id: uuid.UUID,
    data: CounsellingSessionCreate,
    request: Request,
    authz: AuthorizationContext = Depends(require_permission("wellbeing:case:manage")),
    session: AsyncSession = Depends(get_db),
) -> APIResponse[CounsellingSessionResponse]:
    case = (await session.execute(select(CounsellingCase).where(CounsellingCase.id == case_id))).scalars().first()
    if not case:
        raise NotFoundException("Counselling case not found")
    # Strict confidentiality isolation: ONLY assigned counselor may read/append clinical notes
    if case.counselor_user_id != authz.subject_id:
        raise AuthorizationException("Confidential isolation: only the assigned counselor may update clinical records.")
    sess = CounsellingSession(
        case_id=case.id,
        recorded_by_user_id=authz.subject_id,
        session_at=datetime.now(timezone.utc),
        clinical_notes=data.clinical_notes,
        follow_up_plan=data.follow_up_plan,
    )
    session.add(sess)
    await session.flush()
    await session.commit()
    await session.refresh(sess)
    return APIResponse(
        success=True,
        data=CounsellingSessionResponse.model_validate(sess),
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.get("/cases/{case_id}/sessions", response_model=APIResponse[List[CounsellingSessionResponse]], status_code=status.HTTP_200_OK)
async def list_counselling_sessions(
    case_id: uuid.UUID,
    request: Request,
    authz: AuthorizationContext = Depends(require_permission("wellbeing:case:read")),
    session: AsyncSession = Depends(get_db),
) -> APIResponse[List[CounsellingSessionResponse]]:
    case = (await session.execute(select(CounsellingCase).where(CounsellingCase.id == case_id))).scalars().first()
    if not case:
        raise NotFoundException("Counselling case not found")
    # Strict clinical ownership isolation (no Dean/HOD/Admin inheritance bypass!)
    if case.counselor_user_id != authz.subject_id:
        raise AuthorizationException("Confidential isolation: access to clinical counselling notes is restricted to assigned counselor.")
    rows = (
        await session.execute(
            select(CounsellingSession).where(CounsellingSession.case_id == case_id).order_by(CounsellingSession.session_at.desc())
        )
    ).scalars().all()
    return APIResponse(
        success=True,
        data=[CounsellingSessionResponse.model_validate(r) for r in rows],
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )
