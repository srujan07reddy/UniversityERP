import uuid
from typing import List, Optional
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.platform.notifications.models import Notification, NotificationDeliveryLog, NotificationTemplate


class NotificationTemplateRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_code(self, code: str) -> Optional[NotificationTemplate]:
        stmt = select(NotificationTemplate).where(NotificationTemplate.code == code)
        return (await self.session.execute(stmt)).scalars().first()

    async def list_templates(self) -> List[NotificationTemplate]:
        stmt = select(NotificationTemplate).order_by(NotificationTemplate.code.asc())
        return list((await self.session.execute(stmt)).scalars().all())

    async def create(self, template: NotificationTemplate) -> NotificationTemplate:
        self.session.add(template)
        await self.session.flush()
        await self.session.refresh(template)
        return template


class NotificationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_id(self, notification_id: uuid.UUID) -> Optional[Notification]:
        stmt = (
            select(Notification)
            .where(Notification.id == notification_id)
            .execution_options(populate_existing=True)
        )
        return (await self.session.execute(stmt)).scalars().first()

    async def get_by_idempotency_key(self, key: str) -> Optional[Notification]:
        stmt = select(Notification).where(Notification.idempotency_key == key)
        return (await self.session.execute(stmt)).scalars().first()

    async def list_for_user(
        self,
        recipient_id: uuid.UUID,
        *,
        unread_only: bool = False,
        skip: int = 0,
        limit: int = 50,
    ) -> List[Notification]:
        stmt = select(Notification).where(Notification.recipient_id == recipient_id)
        if unread_only:
            stmt = stmt.where(Notification.is_read.is_(False))
        stmt = stmt.order_by(Notification.created_at.desc()).offset(skip).limit(limit)
        return list((await self.session.execute(stmt)).scalars().all())

    async def list_failed(self, limit: int = 50) -> List[Notification]:
        stmt = (
            select(Notification)
            .where(Notification.status == "FAILED", Notification.retry_count < 5)
            .order_by(Notification.created_at.asc())
            .limit(limit)
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def create(self, notification: Notification) -> Notification:
        self.session.add(notification)
        await self.session.flush()
        await self.session.refresh(notification)
        return notification

    async def add_delivery_log(self, log: NotificationDeliveryLog) -> None:
        self.session.add(log)
        await self.session.flush()
