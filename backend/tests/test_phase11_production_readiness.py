from pathlib import Path
import httpx
import pytest
from fastapi import status

from app.main import app
from app.workers.celery_app import celery_app


ROOT_DIR = Path(__file__).resolve().parents[2]


def test_phase11_celery_worker_and_beat_schedule_configured():
    """
    Verifies Celery worker app imports cleanly and schedules all Phase 5 & Phase 9 background jobs.
    """
    assert celery_app.main == "university_erp"
    beat_keys = set(celery_app.conf.beat_schedule.keys())
    assert "retry-failed-notifications-every-5m" in beat_keys
    assert "workflow-sla-escalation-scan-every-15m" in beat_keys
    assert "scheduled-executive-reports-daily-0700" in beat_keys
    assert "university_erp.notifications.retry_failed" in celery_app.tasks
    assert "university_erp.workflows.process_sla" in celery_app.tasks
    assert "university_erp.intelligence.run_reports" in celery_app.tasks


def test_phase11_production_deployment_artifacts_present():
    """
    Verifies all Phase 11 deployment, TLS, backup/DR, and CI/CD artifacts exist cleanly.
    """
    required = [
        ROOT_DIR / "compose.prod.yaml",
        ROOT_DIR / ".env.prod.example",
        ROOT_DIR / "backend" / "Dockerfile.prod",
        ROOT_DIR / "frontend" / "Dockerfile.prod",
        ROOT_DIR / "deploy" / "nginx" / "university_erp.conf",
        ROOT_DIR / "deploy" / "scripts" / "backup_postgres.sh",
        ROOT_DIR / "deploy" / "scripts" / "backup_postgres.ps1",
        ROOT_DIR / "deploy" / "scripts" / "verify_restore.ps1",
        ROOT_DIR / ".github" / "workflows" / "ci-cd.yml",
    ]
    for path in required:
        assert path.exists(), f"Missing production artifact: {path}"


@pytest.mark.asyncio
async def test_phase11_production_health_and_system_readiness_probes():
    """
    Verifies /api/v1/health and /api/v1/system/info readiness endpoints respond cleanly for Docker/Nginx healthchecks.
    """
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        health_res = await client.get("/api/v1/health")
        assert health_res.status_code == status.HTTP_200_OK

        sys_res = await client.get("/api/v1/system/info")
        assert sys_res.status_code == status.HTTP_200_OK
