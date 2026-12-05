import uuid
from datetime import time
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.core.exceptions import AuthorizationException
from app.domains.academics.services import AcademicsService
from app.domains.academics.schemas import TimetableSlotUpdate
from app.platform.access_control.scope_filter import ScopeQueryFilter


@pytest.mark.asyncio
async def test_timetable_update_cannot_move_a_slot_from_outside_scope():
    actor_id = uuid.uuid4()
    allowed_department_id = uuid.uuid4()
    slot = SimpleNamespace(
        id=uuid.uuid4(),
        offering=SimpleNamespace(department_id=uuid.uuid4()),
    )
    service = AcademicsService(SimpleNamespace())
    service.repo.get_timetable_slot_by_id = AsyncMock(return_value=slot)
    service.repo.get_offering_by_id = AsyncMock()
    service.audit.record = AsyncMock()
    scope = ScopeQueryFilter(
        user_id=actor_id,
        permission_code="academic:timetable:manage",
        allowed_unit_ids={allowed_department_id},
    )

    with pytest.raises(AuthorizationException, match="outside your authorized school scope"):
        await service.update_timetable_slot(
            slot.id,
            TimetableSlotUpdate(
                course_offering_id=uuid.uuid4(),
                day_of_week="MON",
                start_time=time(9, 0),
                end_time=time(10, 0),
                room_code="A-101",
            ),
            actor_id=actor_id,
            scope_filter=scope,
        )

    service.repo.get_offering_by_id.assert_not_awaited()
    service.audit.record.assert_not_awaited()
