import uuid

import pytest

from app.core.exceptions import AuthorizationException, ValidationException
from app.platform.identity.profile_form_service import (
    ProfileFormService,
    _role_field_catalog,
    require_system_admin,
)


class EmptyResult:
    def scalar_one_or_none(self):
        return None


class EmptySession:
    async def execute(self, _statement):
        return EmptyResult()


def test_default_role_fields_are_common_and_role_specific():
    fields = {field["key"]: field for field in _role_field_catalog("DEAN")}

    assert fields["first_name"]["enabled"] is True
    assert fields["last_name"]["required"] is True
    assert fields["highest_qualification"]["enabled"] is False
    assert "admission_number" not in fields
    assert "role" not in fields


def test_profile_field_values_are_checked_against_configured_type_and_options():
    select_field = {
        "label": "Gender",
        "field_type": "select",
        "options": ["FEMALE", "MALE"],
    }

    assert ProfileFormService._validate_value(select_field, "FEMALE") == "FEMALE"
    with pytest.raises(ValidationException):
        ProfileFormService._validate_value(select_field, "OTHER")
    with pytest.raises(ValidationException):
        ProfileFormService._validate_value({"label": "Age", "field_type": "number"}, float("inf"))


@pytest.mark.asyncio
async def test_only_a_system_admin_assignment_can_manage_role_forms():
    with pytest.raises(AuthorizationException):
        await require_system_admin(EmptySession(), uuid.uuid4())
