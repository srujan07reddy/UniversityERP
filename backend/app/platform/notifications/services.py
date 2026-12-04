import uuid
from datetime import datetime, timezone
from typing import Callable, Dict, List, Optional
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AuthorizationException, ConflictException, NotFoundException
from app.core.logging import logger
from app.platform.notifications.models import Notification, NotificationDeliveryLog, NotificationTemplate
from app.platform.notifications.repositories import NotificationRepository, NotificationTemplateRepository
from app.platform.notifications.schemas import (
    NotificationDispatchRequest,
    NotificationResponse,
    NotificationTemplateCreate,
    NotificationTemplateResponse,
)


class NotificationService:
    """
    Resilient, idempotent multi-channel notification engine.
    Failed external deliveries are recorded without corrupting caller transactions.
    """

    def __init__(
        self,
        session: AsyncSession,
        external_sender: Optional[Callable[[str, Notification], str]] = None,
    ) -> None:
        self.session = session
        self.repo = NotificationRepository(session)
        self.template_repo = NotificationTemplateRepository(session)
        self.external_sender = external_sender

    async def create_template(self, data: NotificationTemplateCreate) -> NotificationTemplateResponse:
        existing = await self.template_repo.get_by_code(data.code)
        if existing:
            raise ConflictException(f"Notification template '{data.code}' already exists")
        tpl = NotificationTemplate(
            code=data.code,
            name=data.name,
            channel=data.channel,
            subject_template=data.subject_template,
            body_template=data.body_template,
            is_sensitive=data.is_sensitive,
            is_active=True,
        )
        created = await self.template_repo.create(tpl)
        return NotificationTemplateResponse.model_validate(created)

    async def list_templates(self) -> List[NotificationTemplateResponse]:
        items = await self.template_repo.list_templates()
        return [NotificationTemplateResponse.model_validate(t) for t in items]

    async def dispatch_notification(self, data: NotificationDispatchRequest) -> NotificationResponse:
        # 1. Idempotency check (Section 16.3): duplicate event delivery never creates duplicates
        if data.idempotency_key:
            existing = await self.repo.get_by_idempotency_key(data.idempotency_key)
            if existing:
                return NotificationResponse.model_validate(existing)

        # 2. Sensitive content masking for external channels (EMAIL / PUSH / SMS)
        effective_title = data.title
        effective_message = data.message
        if data.is_sensitive and data.channel != "IN_APP":
            effective_title = "Confidential University ERP Notification"
            effective_message = "You have a new confidential update in the University ERP portal. Sign in to view details."

        notif = Notification(
            recipient_id=data.recipient_id,
            channel=data.channel,
            category=data.category,
            title=effective_title,
            message=effective_message,
            entity_type=data.entity_type,
            entity_id=data.entity_id,
            status="PENDING",
            is_read=False,
            idempotency_key=data.idempotency_key,
            retry_count=0,
            metadata_json=data.metadata_json,
        )
        created = await self.repo.create(notif)
        await self._attempt_delivery(created)
        reloaded = await self.repo.get_by_id(created.id)
        return NotificationResponse.model_validate(reloaded or created)

    async def _attempt_delivery(self, notif: Notification) -> None:
        now = datetime.now(timezone.utc)
        attempt = notif.retry_count + 1
        try:
            if notif.channel == "IN_APP":
                provider_msg = "Stored in-app notification inbox"
            elif self.external_sender is not None:
                provider_msg = self.external_sender(notif.channel, notif)
            else:
                # Default local delivery stub (logs dispatch without external SMTP/FCM dependency)
                provider_msg = f"Queued for {notif.channel} adapter"

            notif.status = "DELIVERED"
            notif.error_message = None
            await self.repo.add_delivery_log(
                NotificationDeliveryLog(
                    notification_id=notif.id,
                    channel=notif.channel,
                    attempt_number=attempt,
                    status="SUCCESS",
                    provider_response=provider_msg,
                    attempted_at=now,
                )
            )
        except Exception as exc:
            # Resilience invariant: log failure, increment retry_count, never raise to caller!
            logger.warning(f"Notification delivery failed for {notif.id} ({notif.channel}): {exc}")
            notif.status = "FAILED"
            notif.retry_count = attempt
            notif.error_message = str(exc)
            await self.repo.add_delivery_log(
                NotificationDeliveryLog(
                    notification_id=notif.id,
                    channel=notif.channel,
                    attempt_number=attempt,
                    status="FAILED",
                    provider_response=str(exc),
                    attempted_at=now,
                )
            )
        await self.session.flush()

    async def retry_failed(self, limit: int = 50) -> int:
        failed_list = await self.repo.list_failed(limit=limit)
        delivered_count = 0
        for notif in failed_list:
            await self._attempt_delivery(notif)
            if notif.status == "DELIVERED":
                delivered_count += 1
        return delivered_count

    async def list_my_notifications(
        self,
        user_id: uuid.UUID,
        *,
        unread_only: bool = False,
        skip: int = 0,
        limit: int = 50,
    ) -> List[NotificationResponse]:
        items = await self.repo.list_for_user(user_id, unread_only=unread_only, skip=skip, limit=limit)
        return [NotificationResponse.model_validate(i) for i in items]

    async def mark_as_read(self, notification_id: uuid.UUID, user_id: uuid.UUID) -> NotificationResponse:
        notif = await self.repo.get_by_id(notification_id)
        if not notif:
            raise NotFoundException(f"Notification '{notification_id}' not found")
        if notif.recipient_id != user_id:
            raise AuthorizationException("Cannot access or modify another user's notification")
        notif.is_read = True
        notif.read_at = datetime.now(timezone.utc)
        if notif.status == "DELIVERED":
            notif.status = "READ"
        await self.session.flush()
        await self.session.refresh(notif)
        return NotificationResponse.model_validate(notif)

    async def mark_all_as_read(self, user_id: uuid.UUID) -> int:
        now = datetime.now(timezone.utc)
        res = await self.session.execute(
            update(Notification)
            .where(Notification.recipient_id == user_id, Notification.is_read.is_(False))
            .values(is_read=True, read_at=now)
        )
        await self.session.flush()
        return res.rowcount or 0
