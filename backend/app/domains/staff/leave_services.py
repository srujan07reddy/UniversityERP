import uuid
from datetime import datetime, timezone
from typing import List, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AuthorizationException, ConflictException, NotFoundException
from app.domains.staff.leave_models import StaffLeaveRequest
from app.domains.staff.leave_repository import StaffLeaveRepository
from app.domains.staff.leave_schemas import (
    StaffLeaveDecision,
    StaffLeaveRequestCreate,
    StaffLeaveRequestResponse,
)
from app.platform.access_control.scope_filter import ScopeQueryFilter
from app.platform.audit.schemas import AuditLogCreate
from app.platform.audit.services import AuditService


class StaffLeaveService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = StaffLeaveRepository(session)
        self.audit = AuditService(session)

    @staticmethod
    def _to_response(request: StaffLeaveRequest) -> StaffLeaveRequestResponse:
        return StaffLeaveRequestResponse(
            id=request.id,
            staff_id=request.staff_id,
            staff_code=request.staff.staff_id,
            staff_name=" ".join(
                part for part in (request.staff.first_name, request.staff.middle_name, request.staff.last_name) if part
            ),
            department_id=request.staff.department_id,
            school_id=request.staff.school_id,
            leave_type=request.leave_type,
            start_date=request.start_date,
            end_date=request.end_date,
            reason=request.reason,
            status=request.status,
            decision_reason=request.decision_reason,
            reviewed_by_id=request.reviewed_by_id,
            reviewed_at=request.reviewed_at,
            created_at=request.created_at,
            updated_at=request.updated_at,
        )

    async def submit(
        self,
        data: StaffLeaveRequestCreate,
        *,
        user_id: uuid.UUID,
    ) -> StaffLeaveRequestResponse:
        staff = await self.repo.get_staff_for_user(user_id)
        if not staff:
            raise NotFoundException("No staff record is associated with the authenticated account")

        request = StaffLeaveRequest(
            staff_id=staff.id,
            leave_type=data.leave_type.strip().upper(),
            start_date=data.start_date,
            end_date=data.end_date,
            reason=data.reason.strip(),
            status="PENDING",
        )
        self.session.add(request)
        await self.session.flush()
        await self.session.refresh(request)
        request.staff = staff
        await self.audit.record(
            AuditLogCreate(
                module="staff",
                action="LEAVE_REQUEST_SUBMITTED",
                entity_type="STAFF_LEAVE_REQUEST",
                entity_id=request.id,
                actor_id=user_id,
                org_unit_id=staff.school_id or staff.department_id,
                summary=f"Staff member submitted leave request {request.id}",
            )
        )
        return self._to_response(request)

    async def list_mine(self, *, user_id: uuid.UUID) -> List[StaffLeaveRequestResponse]:
        staff = await self.repo.get_staff_for_user(user_id)
        if not staff:
            raise NotFoundException("No staff record is associated with the authenticated account")
        requests = await self.repo.list_for_staff(staff.id)
        return [self._to_response(request) for request in requests]

    async def list_for_dean(
        self,
        *,
        scope_filter: ScopeQueryFilter,
        status: Optional[str] = None,
    ) -> List[StaffLeaveRequestResponse]:
        requests = await self.repo.list_for_scope(scope_filter, status=status)
        return [self._to_response(request) for request in requests]

    async def decide(
        self,
        request_id: uuid.UUID,
        data: StaffLeaveDecision,
        *,
        actor_id: uuid.UUID,
        scope_filter: ScopeQueryFilter,
    ) -> StaffLeaveRequestResponse:
        request = await self.repo.get_request(request_id)
        if not request:
            raise NotFoundException(f"Leave request '{request_id}' not found")
        staff = request.staff
        if not scope_filter.is_unrestricted:
            unit_ids = scope_filter.all_unit_ids
            if not unit_ids or not ({staff.school_id, staff.department_id} & unit_ids):
                raise AuthorizationException("You cannot decide leave requests outside your authorized school scope.")
        if staff.user_id == actor_id:
            raise AuthorizationException("You cannot approve or reject your own leave request.")
        if request.status != "PENDING":
            raise ConflictException("Only pending leave requests can be decided")

        request.status = data.decision
        request.decision_reason = (data.decision_reason or "").strip() or None
        request.reviewed_by_id = actor_id
        request.reviewed_at = datetime.now(timezone.utc)
        await self.session.flush()
        await self.audit.record(
            AuditLogCreate(
                module="staff",
                action=f"LEAVE_REQUEST_{data.decision}",
                entity_type="STAFF_LEAVE_REQUEST",
                entity_id=request.id,
                actor_id=actor_id,
                org_unit_id=staff.school_id or staff.department_id,
                summary=f"Dean {data.decision.lower()} leave request {request.id}",
            )
        )
        return self._to_response(request)
