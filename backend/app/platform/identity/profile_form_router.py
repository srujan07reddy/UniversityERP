from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_correlation_id
from app.database.dependencies import get_db
from app.platform.identity.dependencies import get_current_user
from app.platform.identity.models import User
from app.platform.identity.profile_form_schemas import (
    ProfileFieldConfigurationUpdate,
    ProfileFormResponse,
    ProfileFormUpdate,
    ProfileRoleSchema,
)
from app.platform.identity.profile_form_service import ProfileFormService, require_system_admin
from app.schemas.response import APIResponse

router = APIRouter(prefix="/profile-forms", tags=["Role-Based Profile Forms"])


def get_profile_form_service(session: AsyncSession = Depends(get_db)) -> ProfileFormService:
    return ProfileFormService(session)


@router.get(
    "/admin/roles",
    response_model=APIResponse[list[ProfileRoleSchema]],
    status_code=status.HTTP_200_OK,
    summary="List Roles for Profile Form Configuration",
)
async def list_profile_form_roles(
    request: Request,
    current_user: User = Depends(get_current_user),
    service: ProfileFormService = Depends(get_profile_form_service),
) -> APIResponse[list[ProfileRoleSchema]]:
    await require_system_admin(service.session, current_user.id)
    roles = await service.list_roles()
    return APIResponse(
        success=True,
        data=roles,
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.get(
    "/admin/roles/{role_code}",
    response_model=APIResponse[ProfileFormResponse],
    status_code=status.HTTP_200_OK,
    summary="Get Role Profile Form Configuration",
)
async def get_profile_form_configuration(
    role_code: str,
    request: Request,
    current_user: User = Depends(get_current_user),
    service: ProfileFormService = Depends(get_profile_form_service),
) -> APIResponse[ProfileFormResponse]:
    await require_system_admin(service.session, current_user.id)
    configuration = await service.get_role_configuration(role_code)
    return APIResponse(
        success=True,
        data=configuration,
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.put(
    "/admin/roles/{role_code}",
    response_model=APIResponse[ProfileFormResponse],
    status_code=status.HTTP_200_OK,
    summary="Save Role Profile Form Configuration",
)
async def save_profile_form_configuration(
    role_code: str,
    data: ProfileFieldConfigurationUpdate,
    request: Request,
    current_user: User = Depends(get_current_user),
    service: ProfileFormService = Depends(get_profile_form_service),
) -> APIResponse[ProfileFormResponse]:
    await require_system_admin(service.session, current_user.id)
    configuration = await service.save_role_configuration(
        role_code=role_code,
        fields=data.fields,
        updated_by_id=current_user.id,
    )
    await service.session.commit()
    return APIResponse(
        success=True,
        data=configuration,
        message="Role profile form configuration saved.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.get(
    "/me",
    response_model=APIResponse[ProfileFormResponse],
    status_code=status.HTTP_200_OK,
    summary="Get Current User's Role Profile Form",
)
async def get_my_profile_form(
    request: Request,
    role_code: str = Query(..., min_length=1, max_length=100),
    current_user: User = Depends(get_current_user),
    service: ProfileFormService = Depends(get_profile_form_service),
) -> APIResponse[ProfileFormResponse]:
    form = await service.get_my_form(current_user, role_code)
    return APIResponse(
        success=True,
        data=form,
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )


@router.patch(
    "/me",
    response_model=APIResponse[ProfileFormResponse],
    status_code=status.HTTP_200_OK,
    summary="Update Current User's Role Profile Form",
)
async def update_my_profile_form(
    data: ProfileFormUpdate,
    request: Request,
    current_user: User = Depends(get_current_user),
    service: ProfileFormService = Depends(get_profile_form_service),
) -> APIResponse[ProfileFormResponse]:
    form = await service.update_my_form(current_user, data.role_code, data.values)
    await service.session.commit()
    return APIResponse(
        success=True,
        data=form,
        message="Your profile details were updated.",
        request_id=request.headers.get("X-Request-ID") or get_correlation_id(),
    )
