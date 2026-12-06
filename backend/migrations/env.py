import asyncio
from logging.config import fileConfig

from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config

from alembic import context
from app.core.config import settings
from app.database.base import Base
import app.platform.organization.models  # noqa: F401
import app.platform.identity.models  # noqa: F401
import app.platform.access_control.models  # noqa: F401
import app.domains.students.models  # noqa: F401
import app.domains.students.on_duty_models  # noqa: F401
import app.domains.staff.models  # noqa: F401
import app.domains.staff.leave_models  # noqa: F401
import app.platform.audit.models  # noqa: F401
import app.platform.notifications.models  # noqa: F401
import app.platform.workflows.models  # noqa: F401
import app.domains.academics.models  # noqa: F401
import app.domains.attendance.models  # noqa: F401
import app.domains.examinations.models  # noqa: F401
import app.domains.finance.models  # noqa: F401
import app.domains.placements.models  # noqa: F401
import app.domains.research.models  # noqa: F401
import app.domains.mentorship.models  # noqa: F401
import app.domains.wellbeing.models  # noqa: F401
import app.domains.hostel.models  # noqa: F401
import app.domains.transport.models  # noqa: F401
import app.domains.library.models  # noqa: F401
import app.domains.communications.models  # noqa: F401

# this is the Alembic Config object, which provides
# access to the values within the .ini file in use.
config = context.config

# Interpret the config file for Python logging.
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Inject dynamic database URL from application settings (never hardcoded)
db_url = settings.DATABASE_URL
if db_url.startswith("postgres://"):
    db_url = db_url.replace("postgres://", "postgresql+asyncpg://", 1)
elif db_url.startswith("postgresql://"):
    db_url = db_url.replace("postgresql://", "postgresql+asyncpg://", 1)
config.set_main_option("sqlalchemy.url", db_url)

# Add our application metadata object for 'autogenerate' support
target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode.

    This configures the context with just a URL
    and not an Engine, though an Engine is acceptable
    here as well. By skipping the Engine creation
    we don't even need a DBAPI to be available.
    """
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        compare_server_default=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
        compare_server_default=True,
    )

    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    """Run migrations in 'online' mode using AsyncEngine."""
    connectable = async_engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)

    await connectable.dispose()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode."""
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
