import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.core.exceptions import BadRequestException
from app.domains.on_duty_reasons import OnDutyReasonService


class ScalarResult:
    def __init__(self, value):
        self.value = value

    def scalar_one_or_none(self):
        return self.value


@pytest.mark.asyncio
async def test_active_purpose_must_match_requesters_school():
    school_id = uuid.uuid4()
    reason_id = uuid.uuid4()
    reason = SimpleNamespace(id=reason_id, school_id=school_id, is_active=True)
    session = SimpleNamespace(execute=AsyncMock(return_value=ScalarResult(reason)))
    service = OnDutyReasonService(session)

    selected = await service.validate_selection(
        school_id=school_id,
        reason_id=reason_id,
        is_other=False,
    )

    assert selected is reason
    statement = session.execute.await_args.args[0]
    assert "on_duty_reasons.school_id" in str(statement)
    assert "on_duty_reasons.is_active" in str(statement)


@pytest.mark.asyncio
async def test_other_is_builtin_but_requires_explicit_selection():
    session = SimpleNamespace(execute=AsyncMock())
    service = OnDutyReasonService(session)

    assert await service.validate_selection(
        school_id=uuid.uuid4(),
        reason_id=None,
        is_other=True,
    ) is None
    session.execute.assert_not_awaited()

    with pytest.raises(BadRequestException, match="Select an On Duty purpose"):
        await service.validate_selection(
            school_id=uuid.uuid4(),
            reason_id=None,
            is_other=False,
        )


@pytest.mark.asyncio
async def test_inactive_or_other_school_purpose_is_rejected():
    session = SimpleNamespace(execute=AsyncMock(return_value=ScalarResult(None)))
    service = OnDutyReasonService(session)

    with pytest.raises(BadRequestException, match="not active for your school"):
        await service.validate_selection(
            school_id=uuid.uuid4(),
            reason_id=uuid.uuid4(),
            is_other=False,
        )
