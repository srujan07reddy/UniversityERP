import uuid
from typing import List, Optional, Set

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import defer, selectinload, undefer

from app.domains.staff.leave_models import StaffLeaveRequest
from app.domains.staff.models import Staff
from app.platform.access_control.scope_filter import ScopeQueryFilter


class StaffLeaveRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_staff_for_user(self, user_id: uuid.UUID) -> Optional[Staff]:
        stmt = select(Staff).where(Staff.user_id == user_id)
        return (await self.session.execute(stmt)).scalars().first()

    async def get_request(
        self,
        request_id: uuid.UUID,
        *,
        include_proof: bool = False,
    ) -> Optional[StaffLeaveRequest]:
        load_options = [
            selectinload(StaffLeaveRequest.staff),
            selectinload(StaffLeaveRequest.approvals),
            selectinload(StaffLeaveRequest.od_reason),
            undefer(StaffLeaveRequest.proof_data)
            if include_proof
            else defer(StaffLeaveRequest.proof_data),
        ]
        stmt = (
            select(StaffLeaveRequest)
            .options(*load_options)
            .where(StaffLeaveRequest.id == request_id)
            .with_for_update()
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def list_for_staff(self, staff_id: uuid.UUID) -> List[StaffLeaveRequest]:
        stmt = (
            select(StaffLeaveRequest)
            .options(
                selectinload(StaffLeaveRequest.staff),
                selectinload(StaffLeaveRequest.approvals),
                selectinload(StaffLeaveRequest.od_reason),
                defer(StaffLeaveRequest.proof_data),
            )
            .where(StaffLeaveRequest.staff_id == staff_id)
            .order_by(StaffLeaveRequest.created_at.desc())
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def list_for_scope(
        self,
        scope_filter: ScopeQueryFilter,
        *,
        status: Optional[str] = None,
        approver_roles: Optional[Set[str]] = None,
    ) -> List[StaffLeaveRequest]:
        stmt = (
            select(StaffLeaveRequest)
            .join(StaffLeaveRequest.staff)
            .options(
                selectinload(StaffLeaveRequest.staff),
                selectinload(StaffLeaveRequest.approvals),
                selectinload(StaffLeaveRequest.od_reason),
                defer(StaffLeaveRequest.proof_data),
            )
        )
        if not approver_roles:
            return []
        stmt = stmt.where(StaffLeaveRequest.current_approver_role.in_(approver_roles))
        if not scope_filter.is_unrestricted:
            unit_ids = scope_filter.all_unit_ids
            if not unit_ids:
                stmt = stmt.where(False)
            else:
                stmt = stmt.where(
                    or_(
                        Staff.school_id.in_(unit_ids),
                        Staff.department_id.in_(unit_ids),
                    )
                )
        if status:
            stmt = stmt.where(StaffLeaveRequest.status == status)
        stmt = stmt.order_by(StaffLeaveRequest.created_at.desc())
        return list((await self.session.execute(stmt)).scalars().all())
