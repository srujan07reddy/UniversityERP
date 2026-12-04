import uuid
from datetime import datetime, timezone
from typing import List, Optional
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictException, NotFoundException
from app.domains.placements.models import (
    PlacementApplication,
    PlacementCompany,
    PlacementDrive,
    PlacementOffer,
)
from app.domains.placements.schemas import (
    PlacementApplicationCreate,
    PlacementApplicationResponse,
    PlacementCompanyCreate,
    PlacementCompanyResponse,
    PlacementDriveCreate,
    PlacementDriveResponse,
    PlacementOfferCreate,
    PlacementOfferResponse,
)
from app.domains.students.models import Student
from app.platform.audit.schemas import AuditLogCreate
from app.platform.audit.services import AuditService
from app.platform.notifications.schemas import NotificationDispatchRequest
from app.platform.notifications.services import NotificationService


class PlacementService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.audit = AuditService(session)
        self.notifications = NotificationService(session)

    async def create_company(self, data: PlacementCompanyCreate) -> PlacementCompanyResponse:
        if (await self.session.execute(select(PlacementCompany).where(PlacementCompany.company_code == data.company_code))).scalars().first():
            raise ConflictException(f"Company '{data.company_code}' already exists")
        comp = PlacementCompany(**data.model_dump(), is_verified=True)
        self.session.add(comp)
        await self.session.flush()
        await self.session.refresh(comp)
        return PlacementCompanyResponse.model_validate(comp)

    async def create_drive(self, data: PlacementDriveCreate, *, actor_id: uuid.UUID) -> PlacementDriveResponse:
        if (await self.session.execute(select(PlacementDrive).where(PlacementDrive.drive_code == data.drive_code))).scalars().first():
            raise ConflictException(f"Drive '{data.drive_code}' already exists")
        drive = PlacementDrive(**data.model_dump(), status="OPEN")
        self.session.add(drive)
        await self.session.flush()
        await self.audit.record(
            AuditLogCreate(
                module="placements",
                action="PLACEMENT_DRIVE_CREATED",
                entity_type="PLACEMENT_DRIVE",
                entity_id=drive.id,
                actor_id=actor_id,
                summary=f"Created placement drive {drive.drive_code} ({drive.role_title})",
            )
        )
        await self.session.refresh(drive)
        return PlacementDriveResponse.model_validate(drive)

    async def list_drives(self) -> List[PlacementDriveResponse]:
        rows = (await self.session.execute(select(PlacementDrive).order_by(PlacementDrive.drive_date.desc()))).scalars().all()
        return [PlacementDriveResponse.model_validate(r) for r in rows]

    async def apply_to_drive(
        self, drive_id: uuid.UUID, data: PlacementApplicationCreate
    ) -> PlacementApplicationResponse:
        drive = (await self.session.execute(select(PlacementDrive).where(PlacementDrive.id == drive_id))).scalars().first()
        if not drive:
            raise NotFoundException(f"Placement drive '{drive_id}' not found")
        if drive.status != "OPEN":
            raise ConflictException(f"Drive is not open for applications (status={drive.status})")
        if data.cgpa < drive.min_cgpa:
            raise ConflictException(f"Ineligible: student CGPA {data.cgpa} is below minimum {drive.min_cgpa}")
        if (
            await self.session.execute(
                select(PlacementApplication).where(
                    PlacementApplication.drive_id == drive_id, PlacementApplication.student_id == data.student_id
                )
            )
        ).scalars().first():
            raise ConflictException("Student has already applied to this placement drive")

        app_obj = PlacementApplication(
            drive_id=drive.id,
            student_id=data.student_id,
            cgpa_snapshot=data.cgpa,
            status="APPLIED",
            applied_at=datetime.now(timezone.utc),
        )
        self.session.add(app_obj)
        await self.session.flush()
        await self.session.refresh(app_obj)
        return PlacementApplicationResponse.model_validate(app_obj)

    async def issue_offer(
        self, data: PlacementOfferCreate, *, actor_id: uuid.UUID
    ) -> PlacementOfferResponse:
        app_obj = (
            await self.session.execute(
                select(PlacementApplication).where(PlacementApplication.id == data.application_id)
            )
        ).scalars().first()
        if not app_obj:
            raise NotFoundException(f"Placement application '{data.application_id}' not found")
        drive = (await self.session.execute(select(PlacementDrive).where(PlacementDrive.id == app_obj.drive_id))).scalars().first()
        ctc = data.ctc_lpa or (drive.ctc_lpa if drive else 0)

        app_obj.status = "SELECTED"
        offer = PlacementOffer(
            offer_code=f"OFR-{uuid.uuid4().hex[:8].upper()}",
            application_id=app_obj.id,
            student_id=app_obj.student_id,
            ctc_lpa=ctc,
            status="ISSUED",
            issued_at=datetime.now(timezone.utc),
        )
        self.session.add(offer)
        await self.session.flush()

        student = (await self.session.execute(select(Student).where(Student.id == app_obj.student_id))).scalars().first()
        if student and student.user_id:
            await self.notifications.dispatch_notification(
                NotificationDispatchRequest(
                    recipient_id=student.user_id,
                    channel="IN_APP",
                    category="PLACEMENT",
                    title=f"Placement Offer Issued: {offer.offer_code}",
                    message=f"Congratulations! Offer for {drive.role_title if drive else 'Role'} (INR {ctc} LPA) issued.",
                    entity_type="PLACEMENT_OFFER",
                    entity_id=offer.id,
                    idempotency_key=f"pl_offer:{offer.id}",
                )
            )

        await self.audit.record(
            AuditLogCreate(
                module="placements",
                action="PLACEMENT_OFFER_ISSUED",
                entity_type="PLACEMENT_OFFER",
                entity_id=offer.id,
                actor_id=actor_id,
                summary=f"Issued placement offer {offer.offer_code} (INR {ctc} LPA)",
            )
        )
        await self.session.refresh(offer)
        return PlacementOfferResponse.model_validate(offer)

    async def verify_offer(self, offer_id: uuid.UUID, *, actor_id: uuid.UUID) -> PlacementOfferResponse:
        offer = (await self.session.execute(select(PlacementOffer).where(PlacementOffer.id == offer_id))).scalars().first()
        if not offer:
            raise NotFoundException(f"Placement offer '{offer_id}' not found")
        offer.status = "VERIFIED"
        offer.verified_by_id = actor_id
        await self.session.flush()
        await self.session.refresh(offer)
        return PlacementOfferResponse.model_validate(offer)
