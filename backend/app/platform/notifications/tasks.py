import asyncio
from app.database.session import get_db_session
from app.platform.notifications.services import NotificationService


async def run_notification_retries(limit: int = 50) -> int:
    async with get_db_session() as session:
        count = await NotificationService(session).retry_failed(limit=limit)
        await session.commit()
        return count


def retry_failed_notifications_task(limit: int = 50) -> int:
    return asyncio.run(run_notification_retries(limit=limit))
