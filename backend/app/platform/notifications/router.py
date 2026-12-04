import uuid
from typing import List
from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_correlation_id
from app.database.dependencies import get_db
from app.platform.access_control.enforcement import AuthorizationContext, require_permission
from app.platform.identity.dependencies import get_current_user
from app.platform.identity.models import User
from app.platform.notifications.schemas import (
    NotificationDispatchRequest,
    NotificationResponse,
    NotificationTemplateCreate,
    NotificationTemplateResponse,
)
from app.platform.notifications.services import NotificationService
from app.schemas.response import APIResponse

router = APIRouter(prefix="/notifications", tags=["Multi-Channel Notifications"])


def get_notification_service(session: AsyncSession = Depends(get_db)) -> NotificationService:
    return NotificationService(session)


@router.get(
    "/me",
    response_model=APIResponse[List[NotificationResponse]],
    status_code=status.HTTP_200_OK,
    summary="List Current User's Notifications",
)
async def list_my_notifications(
    request: Request,
    unread_only: bool = Query(False),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    service: NotificationService = Depends(get_notification_service),
) -> APIResponse[List[NotificationResponse]]:
    items = await service.list_my_notifications(
        current_user.id, unread_only=unread_only, skip=skip, limit=limit
    )
    return APIResponse(
        success=True,
        data=items,
        message=f"Retrieved {len(items)} notifications.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.post(
    "/me/{notification_id}/read",
    response_model=APIResponse[NotificationResponse],
    status_code=status.HTTP_200_OK,
    summary="Mark Notification as Read",
)
async def mark_notification_read(
    notification_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    service: NotificationService = Depends(get_notification_service),
) -> APIResponse[NotificationResponse]:
    updated = await service.mark_as_read(notification_id, current_user.id)
    await service.session.commit()
    return APIResponse(
        success=True,
        data=updated,
        message="Notification marked as read.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.post(
    "/me/read-all",
    response_model=APIResponse[dict],
    status_code=status.HTTP_200_OK,
    summary="Mark All Notifications as Read",
)
async def mark_all_notifications_read(
    request: Request,
    current_user: User = Depends(get_current_user),
    service: NotificationService = Depends(get_notification_service),
) -> APIResponse[dict]:
    count = await service.mark_all_as_read(current_user.id)
    await service.session.commit()
    return APIResponse(
        success=True,
        data={"marked_read": count},
        message=f"Marked {count} notifications as read.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.post(
    "/templates",
    response_model=APIResponse[NotificationTemplateResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Create Notification Template",
)
async def create_notification_template(
    data: NotificationTemplateCreate,
    request: Request,
    _authz: AuthorizationContext = Depends(require_permission("access:role:manage")),
    service: NotificationService = Depends(get_notification_service),
) -> APIResponse[NotificationTemplateResponse]:
    created = await service.create_template(data)
    await service.session.commit()
    return APIResponse(
        success=True,
        data=created,
        message="Notification template created.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.get(
    "/templates",
    response_model=APIResponse[List[NotificationTemplateResponse]],
    status_code=status.HTTP_200_OK,
    summary="List Notification Templates",
)
async def list_notification_templates(
    request: Request,
    _authz: AuthorizationContext = Depends(require_permission("access:role:read")),
    service: NotificationService = Depends(get_notification_service),
) -> APIResponse[List[NotificationTemplateResponse]]:
    items = await service.list_templates()
    return APIResponse(
        success=True,
        data=items,
        message=f"Retrieved {len(items)} notification templates.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.post(
    "/dispatch",
    response_model=APIResponse[NotificationResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Dispatch Multi-Channel Notification",
)
async def dispatch_notification(
    data: NotificationDispatchRequest,
    request: Request,
    _authz: AuthorizationContext = Depends(require_permission("access:role:manage")),
    service: NotificationService = Depends(get_notification_service),
) -> APIResponse[NotificationResponse]:
    sent = await service.dispatch_notification(data)
    await service.session.commit()
    return APIResponse(
        success=True,
        data=sent,
        message=f"Notification processed ({sent.status}).",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )
