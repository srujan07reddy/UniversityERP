import asyncio
from app.database.session import get_db_session
from app.domains.communications.services import IntelligenceService


async def run_scheduled_intelligence_reports() -> int:
    async with get_db_session() as session:
        count = await IntelligenceService(session).run_all_due_reports()
        await session.commit()
        return count


def execute_scheduled_reports_task() -> int:
    return asyncio.run(run_scheduled_intelligence_reports())
