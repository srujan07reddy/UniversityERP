import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Dict, List, Optional
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictException, NotFoundException
from app.domains.academics.models import CourseOffering
from app.domains.attendance.models import AttendanceSession, BiometricPunchLog
from app.domains.communications.models import (
    CommunicationCampaign,
    ReportSnapshot,
    ScheduledReport,
)
from app.domains.communications.schemas import (
    CommunicationCampaignCreate,
    CommunicationCampaignResponse,
    ExecutiveKPIDashboardResponse,
    ReportSnapshotResponse,
    ScheduledReportCreate,
    ScheduledReportResponse,
)
from app.domains.finance.models import StudentFeeInvoice
from app.domains.hostel.models import HostelRoom
from app.domains.placements.models import PlacementDrive, PlacementOffer
from app.domains.research.models import IQACQualityRecord, ResearchProject
from app.domains.staff.models import Staff
from app.domains.students.models import Student
from app.domains.transport.models import TransportRoute
from app.platform.audit.schemas import AuditLogCreate
from app.platform.audit.services import AuditService
from app.platform.identity.models import User
from app.platform.notifications.schemas import NotificationDispatchRequest
from app.platform.notifications.services import NotificationService
from app.platform.workflows.models import WorkflowInstance


class IntelligenceService:
    """
    Phase 9 Integration & Intelligence Service aggregating cross-domain institutional KPIs,
    scheduled executive reports, and multi-channel communication broadcasts.
    """

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.audit = AuditService(session)
        self.notifications = NotificationService(session)

    async def compute_executive_kpis(self) -> ExecutiveKPIDashboardResponse:
        active_students = (
            await self.session.execute(select(func.count()).select_from(Student).where(Student.student_status == "ACTIVE"))
        ).scalar_one()
        active_staff = (
            await self.session.execute(select(func.count()).select_from(Staff).where(Staff.employment_status == "ACTIVE"))
        ).scalar_one()
        active_offerings = (
            await self.session.execute(select(func.count()).select_from(CourseOffering).where(CourseOffering.status == "ACTIVE"))
        ).scalar_one()
        att_sessions = (
            await self.session.execute(select(func.count()).select_from(AttendanceSession))
        ).scalar_one()

        fee_row = (
            await self.session.execute(
                select(
                    func.coalesce(func.sum(StudentFeeInvoice.total_amount), Decimal("0.00")),
                    func.coalesce(func.sum(StudentFeeInvoice.paid_amount), Decimal("0.00")),
                    func.coalesce(func.sum(StudentFeeInvoice.balance_amount), Decimal("0.00")),
                )
            )
        ).one()

        open_drives = (
            await self.session.execute(select(func.count()).select_from(PlacementDrive).where(PlacementDrive.status == "OPEN"))
        ).scalar_one()
        verified_offers = (
            await self.session.execute(select(func.count()).select_from(PlacementOffer).where(PlacementOffer.status == "VERIFIED"))
        ).scalar_one()
        active_projects = (
            await self.session.execute(select(func.count()).select_from(ResearchProject).where(ResearchProject.status == "ACTIVE"))
        ).scalar_one()
        iqac_verified = (
            await self.session.execute(select(func.count()).select_from(IQACQualityRecord).where(IQACQualityRecord.status == "VERIFIED"))
        ).scalar_one()
        hostel_occ = (
            await self.session.execute(select(func.coalesce(func.sum(HostelRoom.occupied_count), 0)))
        ).scalar_one()
        transport_occ = (
            await self.session.execute(select(func.coalesce(func.sum(TransportRoute.occupied_seats), 0)))
        ).scalar_one()
        pending_wf = (
            await self.session.execute(
                select(func.count())
                .select_from(WorkflowInstance)
                .where(WorkflowInstance.status.in_(["SUBMITTED", "IN_PROGRESS", "PENDING_APPROVAL"]))
            )
        ).scalar_one()
        biometric_logs = (
            await self.session.execute(select(func.count()).select_from(BiometricPunchLog))
        ).scalar_one()

        return ExecutiveKPIDashboardResponse(
            active_students=int(active_students or 0),
            active_staff=int(active_staff or 0),
            active_course_offerings=int(active_offerings or 0),
            attendance_sessions_total=int(att_sessions or 0),
            total_fee_billed=float(fee_row[0] or 0),
            total_fee_collected=float(fee_row[1] or 0),
            total_fee_outstanding=float(fee_row[2] or 0),
            placement_drives_open=int(open_drives or 0),
            verified_placement_offers=int(verified_offers or 0),
            active_research_projects=int(active_projects or 0),
            iqac_verified_records=int(iqac_verified or 0),
            hostel_beds_occupied=int(hostel_occ or 0),
            transport_seats_occupied=int(transport_occ or 0),
            pending_workflows=int(pending_wf or 0),
            biometric_punches_logged=int(biometric_logs or 0),
            generated_at=datetime.now(timezone.utc),
        )

    async def create_and_dispatch_campaign(
        self, data: CommunicationCampaignCreate, *, actor_id: uuid.UUID
    ) -> CommunicationCampaignResponse:
        if data.idempotency_key:
            existing = (
                await self.session.execute(
                    select(CommunicationCampaign).where(CommunicationCampaign.idempotency_key == data.idempotency_key)
                )
            ).scalars().first()
            if existing:
                return CommunicationCampaignResponse.model_validate(existing)

        if (
            await self.session.execute(
                select(CommunicationCampaign).where(CommunicationCampaign.campaign_code == data.campaign_code)
            )
        ).scalars().first():
            raise ConflictException(f"Campaign '{data.campaign_code}' already exists")

        # Resolve target recipient user IDs
        recipient_ids: List[uuid.UUID] = []
        if data.target_audience == "DEPARTMENT" and data.target_unit_id:
            stu_uids = (
                await self.session.execute(
                    select(Student.user_id).where(Student.department_id == data.target_unit_id, Student.user_id.is_not(None))
                )
            ).scalars().all()
            stf_uids = (
                await self.session.execute(
                    select(Staff.user_id).where(Staff.department_id == data.target_unit_id, Staff.user_id.is_not(None))
                )
            ).scalars().all()
            recipient_ids = list({u for u in [*stu_uids, *stf_uids] if u is not None})
        else:
            stmt = select(User.id).where(User.account_status == "ACTIVE")
            if data.target_audience == "STUDENTS":
                stmt = stmt.where(User.user_type == "STUDENT")
            elif data.target_audience == "FACULTY":
                stmt = stmt.where(User.user_type == "FACULTY")
            elif data.target_audience == "STAFF":
                stmt = stmt.where(User.user_type == "STAFF")
            recipient_ids = list((await self.session.execute(stmt)).scalars().all())

        now = datetime.now(timezone.utc)
        campaign = CommunicationCampaign(
            campaign_code=data.campaign_code,
            title=data.title,
            channel=data.channel,
            target_audience=data.target_audience,
            target_unit_id=data.target_unit_id,
            message_body=data.message_body,
            is_sensitive=data.is_sensitive,
            status="DISPATCHED",
            dispatched_count=len(recipient_ids),
            dispatched_at=now,
            created_by_id=actor_id,
            idempotency_key=data.idempotency_key,
        )
        self.session.add(campaign)
        await self.session.flush()

        for uid in recipient_ids:
            await self.notifications.dispatch_notification(
                NotificationDispatchRequest(
                    recipient_id=uid,
                    channel=data.channel,
                    category="ANNOUNCEMENT",
                    title=data.title,
                    message=data.message_body,
                    entity_type="COMMUNICATION_CAMPAIGN",
                    entity_id=campaign.id,
                    is_sensitive=data.is_sensitive,
                    idempotency_key=f"camp:{campaign.id}:{uid}",
                )
            )

        await self.audit.record(
            AuditLogCreate(
                module="communications",
                action="CAMPAIGN_DISPATCHED",
                entity_type="COMMUNICATION_CAMPAIGN",
                entity_id=campaign.id,
                actor_id=actor_id,
                org_unit_id=data.target_unit_id,
                summary=f"Dispatched {data.channel} campaign '{campaign.campaign_code}' to {len(recipient_ids)} recipients",
            )
        )
        await self.session.refresh(campaign)
        return CommunicationCampaignResponse.model_validate(campaign)

    async def create_scheduled_report(self, data: ScheduledReportCreate) -> ScheduledReportResponse:
        if (await self.session.execute(select(ScheduledReport).where(ScheduledReport.report_code == data.report_code))).scalars().first():
            raise ConflictException(f"Scheduled report '{data.report_code}' already exists")
        rep = ScheduledReport(**data.model_dump(), is_active=True)
        self.session.add(rep)
        await self.session.flush()
        await self.session.refresh(rep)
        return ScheduledReportResponse.model_validate(rep)

    async def execute_scheduled_report(
        self, report_id: uuid.UUID, *, actor_id: Optional[uuid.UUID] = None
    ) -> ReportSnapshotResponse:
        rep = (await self.session.execute(select(ScheduledReport).where(ScheduledReport.id == report_id))).scalars().first()
        if not rep:
            raise NotFoundException(f"Scheduled report '{report_id}' not found")

        kpis = await self.compute_executive_kpis()
        now = datetime.now(timezone.utc)
        rep.last_run_at = now
        snap = ReportSnapshot(
            report_id=rep.id,
            report_type=rep.report_type,
            generated_by_id=actor_id,
            generated_at=now,
            metrics_json=kpis.model_dump(mode="json"),
        )
        self.session.add(snap)
        await self.session.flush()
        await self.session.refresh(snap)
        return ReportSnapshotResponse.model_validate(snap)

    async def run_all_due_reports(self) -> int:
        reports = (
            await self.session.execute(select(ScheduledReport).where(ScheduledReport.is_active.is_(True)))
        ).scalars().all()
        count = 0
        for rep in reports:
            await self.execute_scheduled_report(rep.id)
            count += 1
        return count
