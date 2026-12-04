import asyncio
from app.database.session import get_db_session
from app.platform.access_control.cache import authz_cache_manager


async def run_outbox_sync(batch_size: int = 100) -> int:
    """
    Async helper draining unprocessed access_control_outbox records into Valkey.
    """
    async with get_db_session() as session:
        synced = await authz_cache_manager.sync_outbox_events(session, batch_size=batch_size)
        await session.commit()
        return synced


def sync_access_control_outbox_task(batch_size: int = 100) -> int:
    """
    Worker entrypoint to synchronize access_control_outbox events to Valkey.
    """
    return asyncio.run(run_outbox_sync(batch_size=batch_size))
