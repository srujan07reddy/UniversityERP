import os
import re

import pytest
import pytest_asyncio
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker


test_database_url = os.environ.get("ERP_TEST_DATABASE_URL", "").strip()
if not test_database_url:
    raise pytest.UsageError(
        "Set ERP_TEST_DATABASE_URL to a dedicated test database before running backend tests. "
        "The configured application database is never used for tests."
    )

database_name = make_url(test_database_url).database or ""
if not re.search(r"(^|[_-])test($|[_-])", database_name.casefold()):
    raise pytest.UsageError(
        "ERP_TEST_DATABASE_URL must point to a database with 'test' as a delimited name component."
    )

os.environ["DATABASE_URL"] = test_database_url
os.environ["ENVIRONMENT"] = "testing"

from app.database import dependencies as database_dependencies
from app.database import session as database_session


@pytest_asyncio.fixture(autouse=True)
async def rollback_database_changes(monkeypatch, request):
    if request.node.name == "test_programmatic_upgrade_and_downgrade":
        yield
        return

    async with database_session.async_engine.connect() as connection:
        outer_transaction = await connection.begin()
        test_session_factory = async_sessionmaker(
            bind=connection,
            class_=AsyncSession,
            autoflush=False,
            expire_on_commit=False,
            join_transaction_mode="create_savepoint",
        )
        monkeypatch.setattr(database_session, "async_session_factory", test_session_factory)
        monkeypatch.setattr(database_dependencies, "async_session_factory", test_session_factory)
        try:
            yield
        finally:
            if outer_transaction.is_active:
                await outer_transaction.rollback()
