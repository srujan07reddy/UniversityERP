import asyncio
from typing import Dict
from app.database.session import get_db_session
from app.platform.workflows.services import WorkflowEngineService


async def run_workflow_sla_scan() -> Dict[str, int]:
    async with get_db_session() as session:
        res = await WorkflowEngineService(session).process_sla_escalations()
        await session.commit()
        return res


def process_workflow_sla_escalations_task() -> Dict[str, int]:
    return asyncio.run(run_workflow_sla_scan())
