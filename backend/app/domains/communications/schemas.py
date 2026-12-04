import uuid
from datetime import datetime
from typing import Any, Dict, Optional
from pydantic import BaseModel, ConfigDict, Field


class CommunicationCampaignCreate(BaseModel):
    campaign_code: str = Field(..., pattern=r"^[A-Z0-9_-]+$", min_length=3, max_length=80)
    title: str = Field(..., min_length=3, max_length=200)
    channel: str = Field(default="IN_APP", pattern=r"^(IN_APP|EMAIL|PUSH|SMS)$")
    target_audience: str = Field(default="ALL", pattern=r"^(ALL|STUDENTS|FACULTY|STAFF|DEPARTMENT)$")
    target_unit_id: Optional[uuid.UUID] = None
    message_body: str = Field(..., min_length=3)
    is_sensitive: bool = False
    idempotency_key: Optional[str] = Field(None, max_length=150)


class CommunicationCampaignResponse(BaseModel):
    id: uuid.UUID
    campaign_code: str
    title: str
    channel: str
    target_audience: str
    target_unit_id: Optional[uuid.UUID] = None
    is_sensitive: bool
    status: str
    dispatched_count: int
    dispatched_at: Optional[datetime] = None
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class ScheduledReportCreate(BaseModel):
    report_code: str = Field(..., pattern=r"^[A-Z0-9_-]+$", min_length=3, max_length=80)
    title: str = Field(..., min_length=3, max_length=180)
    report_type: str = Field(..., pattern=r"^(EXECUTIVE_KPI|ATTENDANCE_COMPLIANCE|FINANCE_COLLECTION|PLACEMENT_METRICS)$")
    cron_expression: str = Field(default="0 7 * * *", min_length=5, max_length=60)


class ScheduledReportResponse(BaseModel):
    id: uuid.UUID
    report_code: str
    title: str
    report_type: str
    cron_expression: str
    is_active: bool
    last_run_at: Optional[datetime] = None
    model_config = ConfigDict(from_attributes=True)


class ReportSnapshotResponse(BaseModel):
    id: uuid.UUID
    report_id: uuid.UUID
    report_type: str
    generated_at: datetime
    metrics_json: Dict[str, Any] = Field(default_factory=dict)
    model_config = ConfigDict(from_attributes=True)


class ExecutiveKPIDashboardResponse(BaseModel):
    active_students: int
    active_staff: int
    active_course_offerings: int
    attendance_sessions_total: int
    total_fee_billed: float
    total_fee_collected: float
    total_fee_outstanding: float
    placement_drives_open: int
    verified_placement_offers: int
    active_research_projects: int
    iqac_verified_records: int
    hostel_beds_occupied: int
    transport_seats_occupied: int
    pending_workflows: int
    biometric_punches_logged: int
    generated_at: datetime
