import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import select
from sqlalchemy.dialects import postgresql

from app.core.exceptions import NotFoundException
from app.domains.staff.models import Staff
from app.domains.staff.repositories import StaffRepository
from app.domains.staff.services import StaffService
from app.platform.access_control.scope_filter import ScopeQueryFilter


@pytest.mark.asyncio
async def test_staff_dossier_query_is_limited_to_school_scope():
    class SchoolResult:
        def scalars(self):
            return self

        def all(self):
            return [school_id]

    staff_id = uuid.uuid4()
    school_id = uuid.uuid4()
    department_id = uuid.uuid4()
    service = StaffService(SimpleNamespace(execute=AsyncMock(return_value=SchoolResult())))
    service.staff_repo.get_with_relations_scoped = AsyncMock(return_value=None)
    scope = ScopeQueryFilter(
        user_id=uuid.uuid4(),
        permission_code="staff:profile:read",
        allowed_unit_ids={school_id, department_id},
    )

    with pytest.raises(NotFoundException):
        await service.get_staff_detail(staff_id, scope_filter=scope)

    stmt_modifier = service.staff_repo.get_with_relations_scoped.await_args.kwargs["stmt_modifier"]
    query = stmt_modifier(select(Staff))
    compiled = query.compile(dialect=postgresql.dialect())

    assert "staff.school_id IN" in str(compiled)
    assert "staff.department_id IN" in str(compiled)


def test_unrestricted_staff_scope_does_not_add_school_filter():
    query = select(Staff)
    result = StaffService._apply_staff_scope(
        query,
        ScopeQueryFilter(
            user_id=uuid.uuid4(),
            permission_code="staff:profile:read",
            is_unrestricted=True,
        ),
        set(),
        set(),
    )

    assert result is query


def test_department_scope_includes_staff_with_parent_school_association():
    department_id = uuid.uuid4()
    scope = ScopeQueryFilter(
        user_id=uuid.uuid4(),
        permission_code="staff:profile:read",
        allowed_unit_ids={department_id},
    )

    query = StaffService._apply_staff_scope(
        select(Staff),
        scope,
        {department_id},
        set(),
    )
    compiled = query.compile(dialect=postgresql.dialect())

    assert "staff.department_id IN" in str(compiled)
    assert "staff.school_id IN" not in str(compiled)


def test_school_scope_includes_legacy_records_with_school_in_department_id():
    school_id = uuid.uuid4()
    department_id = uuid.uuid4()
    scope = ScopeQueryFilter(
        user_id=uuid.uuid4(),
        permission_code="staff:profile:read",
        allowed_unit_ids={school_id, department_id},
    )

    query = StaffService._apply_staff_scope(
        select(Staff),
        scope,
        {school_id, department_id},
        {school_id},
    )
    compiled = query.compile(dialect=postgresql.dialect())

    assert "staff.department_id IN" in str(compiled)
    assert "staff.school_id IS NULL" in str(compiled)
    department_scope_ids = next(
        value for key, value in compiled.params.items() if key.startswith("department_id")
    )
    assert school_id in department_scope_ids


@pytest.mark.asyncio
async def test_cross_school_faculty_lookup_excludes_the_deans_scope():
    class EmptyResult:
        def scalars(self):
            return self

        def all(self):
            return []

    session = SimpleNamespace(execute=AsyncMock(return_value=EmptyResult()))
    repo = StaffRepository(session)
    scope = ScopeQueryFilter(
        user_id=uuid.uuid4(),
        permission_code="staff:profile:cross-school-read",
        allowed_unit_ids={uuid.uuid4()},
    )

    await repo.list_cross_school_faculty(scope)

    query = session.execute.await_args.args[0]
    query_sql = str(query.compile(dialect=postgresql.dialect()))
    assert "staff.school_id NOT IN" in query_sql
    assert "staff.staff_type" in query_sql
