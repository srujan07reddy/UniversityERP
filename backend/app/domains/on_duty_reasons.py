import uuid
from datetime import datetime, timezone
from typing import List, Optional, Set

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AuthorizationException, BadRequestException, ConflictException, NotFoundException
from app.domains.staff.models import Staff
from app.domains.students.models import Student
from app.domains.students.on_duty_models import OnDutyReason
from app.domains.students.on_duty_schemas import (
    OnDutyReasonAdminDirectoryResponse,
    OnDutyReasonCreate,
    OnDutyReasonResponse,
    OnDutyReasonSchoolResponse,
)
from app.platform.access_control.models import Role, UserRoleAssignment
from app.platform.access_control.scope_filter import ScopeQueryFilter
from app.platform.audit.schemas import AuditLogCreate
from app.platform.audit.services import AuditService
from app.platform.organization.models import OrganizationalUnit


class OnDutyReasonService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.audit = AuditService(session)

    async def _school_for_unit(self, unit_id: uuid.UUID) -> Optional[OrganizationalUnit]:
        unit = await self.session.get(OrganizationalUnit, unit_id)
        if not unit:
            return None
        if unit.unit_type == "SCHOOL":
            return unit
        if not unit.parent_unit_id:
            return None
        parent = await self.session.get(OrganizationalUnit, unit.parent_unit_id)
        return parent if parent and parent.unit_type == "SCHOOL" else None

    async def school_for_student(self, user_id: uuid.UUID) -> uuid.UUID:
        student = (
            await self.session.execute(select(Student).where(Student.user_id == user_id))
        ).scalar_one_or_none()
        if not student:
            raise NotFoundException("No student record is associated with the authenticated account")
        school = await self._school_for_unit(student.department_id)
        if not school:
            raise ConflictException("Your student record is not linked to an academic school.")
        return school.id

    async def school_for_staff(self, user_id: uuid.UUID) -> uuid.UUID:
        staff = (
            await self.session.execute(select(Staff).where(Staff.user_id == user_id))
        ).scalar_one_or_none()
        if not staff:
            raise NotFoundException("No staff record is associated with the authenticated account")
        school = (
            await self._school_for_unit(staff.school_id)
            if staff.school_id
            else None
        ) or await self._school_for_unit(staff.department_id)
        if not school:
            raise ConflictException("Your staff record is not linked to an academic school.")
        return school.id

    async def _active_reasons(self, school_id: uuid.UUID) -> List[OnDutyReasonResponse]:
        rows = (
            await self.session.execute(
                select(OnDutyReason)
                .where(OnDutyReason.school_id == school_id, OnDutyReason.is_active.is_(True))
                .order_by(OnDutyReason.label)
            )
        ).scalars().all()
        return [OnDutyReasonResponse.model_validate(row) for row in rows]

    async def list_for_student(self, user_id: uuid.UUID) -> List[OnDutyReasonResponse]:
        return await self._active_reasons(await self.school_for_student(user_id))

    async def list_for_staff(self, user_id: uuid.UUID) -> List[OnDutyReasonResponse]:
        return await self._active_reasons(await self.school_for_staff(user_id))

    async def validate_selection(
        self,
        *,
        school_id: uuid.UUID,
        reason_id: Optional[uuid.UUID],
        is_other: bool,
    ) -> Optional[OnDutyReason]:
        if is_other:
            if reason_id is not None:
                raise BadRequestException("Choose either an approved purpose or Other, not both.")
            return None
        if reason_id is None:
            raise BadRequestException("Select an On Duty purpose or choose Other.")
        reason = (
            await self.session.execute(
                select(OnDutyReason).where(
                    OnDutyReason.id == reason_id,
                    OnDutyReason.school_id == school_id,
                    OnDutyReason.is_active.is_(True),
                )
            )
        ).scalar_one_or_none()
        if not reason:
            raise BadRequestException("This On Duty purpose is not active for your school.")
        return reason

    async def _dean_school_ids(
        self,
        *,
        actor_id: uuid.UUID,
        scope_filter: ScopeQueryFilter,
    ) -> Set[uuid.UUID]:
        now = datetime.now(timezone.utc)
        role_codes = set(
            (
                await self.session.execute(
                    select(Role.code)
                    .join(UserRoleAssignment, UserRoleAssignment.role_id == Role.id)
                    .where(
                        UserRoleAssignment.user_id == actor_id,
                        UserRoleAssignment.status == "ACTIVE",
                        UserRoleAssignment.valid_from <= now,
                        or_(
                            UserRoleAssignment.valid_to.is_(None),
                            UserRoleAssignment.valid_to >= now,
                        ),
                        Role.status == "ACTIVE",
                    )
                )
            ).scalars().all()
        )
        if "DEAN" not in role_codes:
            raise AuthorizationException("Only an active Dean can manage On Duty purposes.")
        staff = (
            await self.session.execute(select(Staff).where(Staff.user_id == actor_id))
        ).scalar_one_or_none()
        if not staff:
            raise NotFoundException("No staff record is associated with the authenticated account")
        school = (
            await self._school_for_unit(staff.school_id)
            if staff.school_id
            else None
        ) or await self._school_for_unit(staff.department_id)
        if not school:
            raise ConflictException("Your Dean account is not linked to an academic school.")
        if not scope_filter.is_unrestricted and school.id not in scope_filter.all_unit_ids:
            raise AuthorizationException("You cannot manage On Duty purposes outside your authorized school.")
        return {school.id}

    async def list_for_dean(
        self,
        *,
        actor_id: uuid.UUID,
        scope_filter: ScopeQueryFilter,
    ) -> OnDutyReasonAdminDirectoryResponse:
        school_ids = await self._dean_school_ids(actor_id=actor_id, scope_filter=scope_filter)
        schools = (
            await self.session.execute(
                select(OrganizationalUnit)
                .where(OrganizationalUnit.id.in_(school_ids))
                .order_by(OrganizationalUnit.name)
            )
        ).scalars().all()
        reasons = (
            await self.session.execute(
                select(OnDutyReason)
                .where(OnDutyReason.school_id.in_(school_ids))
                .order_by(OnDutyReason.is_active.desc(), OnDutyReason.label)
            )
        ).scalars().all()
        return OnDutyReasonAdminDirectoryResponse(
            schools=[
                OnDutyReasonSchoolResponse(school_id=school.id, school_name=school.name)
                for school in schools
            ],
            reasons=[OnDutyReasonResponse.model_validate(reason) for reason in reasons],
        )

    async def create_for_dean(
        self,
        data: OnDutyReasonCreate,
        *,
        actor_id: uuid.UUID,
        scope_filter: ScopeQueryFilter,
    ) -> OnDutyReasonAdminDirectoryResponse:
        school_ids = await self._dean_school_ids(actor_id=actor_id, scope_filter=scope_filter)
        school = (
            await self.session.execute(
                select(OrganizationalUnit)
                .where(
                    OrganizationalUnit.id == data.school_id,
                    OrganizationalUnit.id.in_(school_ids),
                    OrganizationalUnit.unit_type == "SCHOOL",
                )
                .with_for_update()
            )
        ).scalar_one_or_none()
        if not school:
            raise AuthorizationException("You can only add On Duty purposes to your own school.")
        duplicate = (
            await self.session.execute(
                select(OnDutyReason)
                .where(
                    OnDutyReason.school_id == school.id,
                    func.lower(OnDutyReason.label) == data.label.lower(),
                )
                .limit(1)
                .with_for_update()
            )
        ).scalar_one_or_none()
        if duplicate:
            if duplicate.is_active:
                raise ConflictException("An On Duty purpose with this label already exists for your school.")
            duplicate.is_active = True
            reason = duplicate
            action = "ON_DUTY_REASON_REACTIVATED"
            summary = f"Reactivated On Duty purpose '{reason.label}'"
        else:
            reason = OnDutyReason(
                school_id=school.id,
                label=data.label,
                is_active=True,
                created_by_id=actor_id,
            )
            self.session.add(reason)
            action = "ON_DUTY_REASON_CREATED"
            summary = f"Added On Duty purpose '{reason.label}'"
        await self.session.flush()
        await self.audit.record(
            AuditLogCreate(
                module="academic",
                action=action,
                entity_type="ON_DUTY_REASON",
                entity_id=reason.id,
                actor_id=actor_id,
                org_unit_id=school.id,
                summary=summary,
            )
        )
        return await self.list_for_dean(actor_id=actor_id, scope_filter=scope_filter)

    async def deactivate_for_dean(
        self,
        reason_id: uuid.UUID,
        *,
        actor_id: uuid.UUID,
        scope_filter: ScopeQueryFilter,
    ) -> OnDutyReasonAdminDirectoryResponse:
        school_ids = await self._dean_school_ids(actor_id=actor_id, scope_filter=scope_filter)
        reason = (
            await self.session.execute(
                select(OnDutyReason)
                .where(
                    OnDutyReason.id == reason_id,
                    OnDutyReason.school_id.in_(school_ids),
                )
                .with_for_update()
            )
        ).scalar_one_or_none()
        if not reason:
            raise NotFoundException("On Duty purpose was not found in your school.")
        if reason.is_active:
            reason.is_active = False
            await self.session.flush()
            await self.audit.record(
                AuditLogCreate(
                    module="academic",
                    action="ON_DUTY_REASON_DEACTIVATED",
                    entity_type="ON_DUTY_REASON",
                    entity_id=reason.id,
                    actor_id=actor_id,
                    org_unit_id=reason.school_id,
                    summary=f"Deactivated On Duty purpose '{reason.label}'",
                )
            )
        return await self.list_for_dean(actor_id=actor_id, scope_filter=scope_filter)
