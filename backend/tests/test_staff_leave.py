import uuid
from datetime import date
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from pydantic import ValidationError

from app.core.exceptions import AuthorizationException
from app.domains.staff.leave_schemas import StaffLeaveDecision, StaffLeaveRequestCreate
from app.domains.staff.leave_services import StaffLeaveService
from app.platform.access_control.scope_filter import ScopeQueryFilter


def test_leave_request_rejects_invalid_date_range_and_blank_reason():
    with pytest.raises(ValidationError, match="end_date must be on or after start_date"):
        StaffLeaveRequestCreate(
            leave_type="CASUAL",
            start_date=date(2026, 8, 12),
            end_date=date(2026, 8, 11),
            reason="Personal leave",
        )

    with pytest.raises(ValidationError, match="reason cannot be blank"):
        StaffLeaveRequestCreate(
            leave_type="CASUAL",
            start_date=date(2026, 8, 11),
            end_date=date(2026, 8, 12),
            reason="   ",
        )


def test_leave_rejection_requires_a_reason():
    with pytest.raises(ValidationError, match="A reason is required"):
        StaffLeaveDecision(decision="REJECTED")


@pytest.mark.asyncio
async def test_dean_cannot_decide_leave_outside_school_scope_or_self_approve():
    actor_id = uuid.uuid4()
    request = SimpleNamespace(
        id=uuid.uuid4(),
        status="PENDING",
        staff=SimpleNamespace(
            user_id=uuid.uuid4(),
            school_id=uuid.uuid4(),
            department_id=uuid.uuid4(),
        ),
    )
    service = StaffLeaveService(SimpleNamespace(flush=AsyncMock()))
    service.repo.get_request = AsyncMock(return_value=request)
    service.audit.record = AsyncMock()
    outside_scope = ScopeQueryFilter(
        user_id=actor_id,
        permission_code="staff:leave:decide",
        allowed_unit_ids={uuid.uuid4()},
    )

    with pytest.raises(AuthorizationException, match="outside your authorized school scope"):
        await service.decide(
            request.id,
            StaffLeaveDecision(decision="APPROVED"),
            actor_id=actor_id,
            scope_filter=outside_scope,
        )

    self_request = SimpleNamespace(
        id=uuid.uuid4(),
        status="PENDING",
        staff=SimpleNamespace(
            user_id=actor_id,
            school_id=next(iter(outside_scope.allowed_unit_ids)),
            department_id=uuid.uuid4(),
        ),
    )
    service.repo.get_request = AsyncMock(return_value=self_request)
    with pytest.raises(AuthorizationException, match="own leave request"):
        await service.decide(
            self_request.id,
            StaffLeaveDecision(decision="APPROVED"),
            actor_id=actor_id,
            scope_filter=outside_scope,
        )

    service.session.flush.assert_not_awaited()
    service.audit.record.assert_not_awaited()
