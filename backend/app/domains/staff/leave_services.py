import uuid
from datetime import datetime, timezone
from typing import List, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import AuthorizationException, BadRequestException, ConflictException, NotFoundException
from app.domains.on_duty_proof import OnDutyProof
from app.domains.on_duty_reasons import OnDutyReasonService
from app.domains.staff.leave_models import StaffLeaveApproval, StaffLeaveRequest
from app.domains.staff.leave_repository import StaffLeaveRepository
from app.domains.staff.leave_schemas import (
    StaffLeaveApprovalResponse,
    StaffLeaveDecision,
    StaffLeaveRequestCreate,
    StaffLeaveRequestResponse,
)
from app.platform.access_control.scope_filter import ScopeQueryFilter
from app.platform.access_control.models import UserRoleAssignment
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
            od_reason_label=request.od_reason.label if request.od_reason else ("Other" if request.od_reason_other else None),
            od_reason_other=request.od_reason_other,
            proof_file_name=request.proof_file_name,
            proof_content_type=request.proof_content_type,
            proof_size_bytes=request.proof_size_bytes,
            status=request.status,
            requester_role=request.requester_role,
            current_approver_role=request.current_approver_role,
            decision_reason=request.decision_reason,
            reviewed_by_id=request.reviewed_by_id,
            reviewed_at=request.reviewed_at,
            approvals=[
                StaffLeaveApprovalResponse(
                    stage_role=approval.stage_role,
                    decision=approval.decision,
                    decision_reason=approval.decision_reason,
                    created_at=approval.created_at,
                )
                for approval in request.approvals
            ],
            created_at=request.created_at,
            updated_at=request.updated_at,
        )

    async def _active_role_codes(self, user_id: uuid.UUID) -> set[str]:
        now = datetime.now(timezone.utc)
        assignments = (await self.session.execute(
            select(UserRoleAssignment)
            .options(selectinload(UserRoleAssignment.role))
            .where(
                UserRoleAssignment.user_id == user_id,
                UserRoleAssignment.status == "ACTIVE",
                UserRoleAssignment.valid_from <= now,
                (
                    UserRoleAssignment.valid_to.is_(None)
                    | (UserRoleAssignment.valid_to >= now)
                ),
            )
        )).scalars().all()
        role_codes = set()
        for assignment in assignments:
            if assignment.role and assignment.role.status == "ACTIVE":
                role_codes.add(assignment.role.code)
        return role_codes

    async def submit(
        self,
        data: StaffLeaveRequestCreate,
        *,
        user_id: uuid.UUID,
        proof: Optional[OnDutyProof] = None,
    ) -> StaffLeaveRequestResponse:
        staff = await self.repo.get_staff_for_user(user_id)
        if not staff:
            raise NotFoundException("No staff record is associated with the authenticated account")

        is_on_duty = data.leave_type.strip().upper() == "ON_DUTY"
        od_reason = None
        if is_on_duty:
            if proof is None:
                raise BadRequestException("A proof file is required for On Duty requests.")
            reason_service = OnDutyReasonService(self.session)
            school_id = await reason_service.school_for_staff(user_id)
            od_reason = await reason_service.validate_selection(
                school_id=school_id,
                reason_id=data.od_reason_id,
                is_other=data.od_reason_other,
            )
        elif proof is not None:
            raise BadRequestException("Proof files can only be attached to On Duty requests.")

        role_codes = await self._active_role_codes(user_id)
        requester_role = "DEAN" if "DEAN" in role_codes else "HOD" if "HOD" in role_codes else "STAFF"
        request = StaffLeaveRequest(
            staff_id=staff.id,
            leave_type=data.leave_type.strip().upper(),
            start_date=data.start_date,
            end_date=data.end_date,
            reason=data.reason.strip(),
            od_reason_id=od_reason.id if od_reason else None,
            od_reason_other=data.od_reason_other,
            proof_file_name=proof.file_name if proof else None,
            proof_content_type=proof.content_type if proof else None,
            proof_size_bytes=proof.size_bytes if proof else None,
            proof_data=proof.data if proof else None,
            status="PENDING",
            requester_role=requester_role,
            current_approver_role="EXECUTIVE" if requester_role == "DEAN" else "DEAN",
        )
        self.session.add(request)
        await self.session.flush()
        await self.session.refresh(request)
        request.staff = staff
        request.od_reason = od_reason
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

    async def get_proof(
        self,
        request_id: uuid.UUID,
        *,
        actor_id: uuid.UUID,
        scope_filter: ScopeQueryFilter,
        requester_only: bool = False,
    ) -> OnDutyProof:
        request = await self.repo.get_request(request_id, include_proof=True)
        if not request:
            raise NotFoundException(f"Leave request '{request_id}' not found")
        if request.staff.user_id != actor_id:
            if requester_only or request.status != "PENDING":
                raise AuthorizationException("Only the requester or current approver can access this proof.")
            role_codes = await self._active_role_codes(actor_id)
            if request.current_approver_role not in role_codes:
                raise AuthorizationException("This proof is not available to your approval role.")
            if not scope_filter.is_unrestricted:
                if not ({request.staff.school_id, request.staff.department_id} & scope_filter.all_unit_ids):
                    raise AuthorizationException("You cannot access leave proofs outside your authorized school scope.")
        if (
            request.proof_data is None
            or request.proof_file_name is None
            or request.proof_content_type is None
            or request.proof_size_bytes is None
        ):
            raise ConflictException("The On Duty proof is unavailable.")
        await self.audit.record(
            AuditLogCreate(
                module="staff",
                action="STAFF_OD_PROOF_DOWNLOADED",
                entity_type="STAFF_LEAVE_REQUEST",
                entity_id=request.id,
                actor_id=actor_id,
                org_unit_id=request.staff.school_id or request.staff.department_id,
                summary=f"Downloaded proof for Staff On Duty request {request.id}",
            )
        )
        return OnDutyProof(
            file_name=request.proof_file_name,
            content_type=request.proof_content_type,
            size_bytes=request.proof_size_bytes,
            data=request.proof_data,
        )

    async def list_for_approver(
        self,
        *,
        user_id: uuid.UUID,
        scope_filter: ScopeQueryFilter,
        status: Optional[str] = None,
    ) -> List[StaffLeaveRequestResponse]:
        role_codes = await self._active_role_codes(user_id)
        approver_roles = role_codes & {"DEAN", "EXECUTIVE"}
        requests = await self.repo.list_for_scope(
            scope_filter,
            status=status,
            approver_roles=approver_roles,
        )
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
        role_codes = await self._active_role_codes(actor_id)
        if request.current_approver_role not in role_codes:
            raise AuthorizationException("This request is not awaiting your approval role.")
        if not scope_filter.is_unrestricted:
            unit_ids = scope_filter.all_unit_ids
            if not unit_ids or not ({staff.school_id, staff.department_id} & unit_ids):
                raise AuthorizationException("You cannot decide leave requests outside your authorized school scope.")
        if staff.user_id == actor_id:
            raise AuthorizationException("You cannot approve or reject your own leave request.")
        if request.status != "PENDING":
            raise ConflictException("Only pending leave requests can be decided")

        stage_role = request.current_approver_role
        if stage_role not in {"DEAN", "EXECUTIVE"}:
            raise AuthorizationException("This request has an invalid approval stage.")
        request.approvals.append(
            StaffLeaveApproval(
                request_id=request.id,
                stage_role=stage_role,
                actor_id=actor_id,
                decision=data.decision,
                decision_reason=(data.decision_reason or "").strip() or None,
            )
        )
        if data.decision == "REJECTED":
            request.status = "REJECTED"
            request.current_approver_role = None
        elif stage_role == "DEAN":
            request.current_approver_role = "EXECUTIVE"
        else:
            request.status = "APPROVED"
            request.current_approver_role = None
        request.decision_reason = (data.decision_reason or "").strip() or None
        request.reviewed_by_id = actor_id
        request.reviewed_at = datetime.now(timezone.utc)
        await self.session.flush()
        await self.audit.record(
            AuditLogCreate(
                module="staff",
                action=(
                    "LEAVE_REQUEST_STAGE_APPROVED"
                    if data.decision == "APPROVED" and request.status == "PENDING"
                    else f"LEAVE_REQUEST_{data.decision}"
                ),
                entity_type="STAFF_LEAVE_REQUEST",
                entity_id=request.id,
                actor_id=actor_id,
                org_unit_id=staff.school_id or staff.department_id,
                summary=f"{stage_role.title()} {data.decision.lower()} leave request {request.id}",
            )
        )
        return self._to_response(request)
