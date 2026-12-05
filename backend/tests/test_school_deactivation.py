import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.core.exceptions import ConflictException
from app.platform.organization.models import OrganizationalUnit
from app.platform.organization.services import OrganizationService


class ScalarResult:
    def __init__(self, value=None, values=None):
        self.value = value
        self.values = values or []

    def scalars(self):
        return self

    def all(self):
        return self.values

    def scalar_one_or_none(self):
        return self.value


def create_service_with_results(*results):
    session = SimpleNamespace(
        execute=AsyncMock(side_effect=results),
        flush=AsyncMock(),
    )
    service = OrganizationService(session)
    school = OrganizationalUnit(
        id=uuid.uuid4(),
        unit_type="SCHOOL",
        status="active",
    )
    service.get_unit = AsyncMock(return_value=school)
    return service, school, session


@pytest.mark.asyncio
async def test_deactivate_school_preserves_record_when_scope_is_clear():
    service, school, session = create_service_with_results(
        ScalarResult(values=[]),
        ScalarResult(value=None),
        ScalarResult(value=None),
    )

    result = await service.deactivate_school(school.id)

    assert result is school
    assert school.status == "inactive"
    session.flush.assert_awaited_once()


@pytest.mark.asyncio
async def test_deactivate_school_blocks_active_descendants():
    child_id = uuid.uuid4()
    service, school, session = create_service_with_results(
        ScalarResult(values=[child_id]),
        ScalarResult(values=[]),
        ScalarResult(value=child_id),
    )

    with pytest.raises(ConflictException, match="active departments"):
        await service.deactivate_school(school.id)

    assert school.status == "active"
    session.flush.assert_not_awaited()


@pytest.mark.asyncio
async def test_deactivate_school_blocks_active_scoped_assignments():
    assignment_id = uuid.uuid4()
    service, school, session = create_service_with_results(
        ScalarResult(values=[]),
        ScalarResult(value=None),
        ScalarResult(value=assignment_id),
    )

    with pytest.raises(ConflictException, match="active role assignments"):
        await service.deactivate_school(school.id)

    assert school.status == "active"
    session.flush.assert_not_awaited()
