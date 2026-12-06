import re
import uuid
from datetime import date, datetime, timezone
from math import isfinite
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AuthorizationException, ConflictException, NotFoundException, ValidationException
from app.domains.staff.models import Staff
from app.domains.students.models import Student
from app.platform.access_control.models import Role, UserRoleAssignment
from app.platform.identity.models import (
    ProfileFieldDefinition,
    User,
    UserLifecycleEvent,
    UserProfile,
    UserProfileFieldValue,
)
from app.platform.identity.profile_form_schemas import (
    ProfileFieldConfigurationInput,
    ProfileFieldSchema,
    ProfileFormResponse,
    ProfileRoleSchema,
)


_COMMON_FIELDS = [
    {"key": "first_name", "label": "First Name", "type": "text", "required": True},
    {"key": "middle_name", "label": "Middle Name", "type": "text"},
    {"key": "last_name", "label": "Last Name", "type": "text", "required": True},
    {"key": "display_name", "label": "Display Name", "type": "text"},
    {"key": "date_of_birth", "label": "Date of Birth", "type": "date"},
    {"key": "gender", "label": "Gender", "type": "select", "options": ["MALE", "FEMALE", "OTHER"]},
    {
        "key": "blood_group",
        "label": "Blood Group",
        "type": "select",
        "options": ["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"],
    },
    {"key": "address_line1", "label": "Address Line 1", "type": "text"},
    {"key": "address_line2", "label": "Address Line 2", "type": "text"},
    {"key": "city", "label": "City", "type": "text"},
    {"key": "state", "label": "State", "type": "text"},
    {"key": "country", "label": "Country", "type": "text"},
    {"key": "postal_code", "label": "Postal Code", "type": "text"},
    {"key": "emergency_contact_name", "label": "Emergency Contact Name", "type": "text"},
    {"key": "emergency_contact_phone", "label": "Emergency Contact Phone", "type": "phone"},
    {"key": "emergency_contact_relationship", "label": "Emergency Contact Relationship", "type": "text"},
]

_STAFF_FIELDS = [
    {"key": "personal_email", "label": "Personal Email", "type": "email"},
    {"key": "phone_number", "label": "Phone Number", "type": "phone"},
    {"key": "permanent_address", "label": "Permanent Address", "type": "textarea"},
    {"key": "current_address", "label": "Current Address", "type": "textarea"},
    {"key": "highest_qualification", "label": "Highest Qualification", "type": "text"},
    {"key": "specialization_area", "label": "Specialization Area", "type": "text"},
]

_STUDENT_FIELDS = [
    {"key": "personal_email", "label": "Personal Email", "type": "email"},
    {"key": "phone_number", "label": "Phone Number", "type": "phone"},
    {"key": "permanent_address", "label": "Permanent Address", "type": "textarea"},
    {"key": "current_address", "label": "Current Address", "type": "textarea"},
    {"key": "religion", "label": "Religion", "type": "text"},
    {"key": "community", "label": "Community", "type": "text"},
    {"key": "caste", "label": "Caste", "type": "text"},
    {"key": "father_name", "label": "Father's Name", "type": "text"},
    {"key": "father_phone", "label": "Father's Phone", "type": "phone"},
    {"key": "father_occupation", "label": "Father's Occupation", "type": "text"},
    {"key": "mother_name", "label": "Mother's Name", "type": "text"},
    {"key": "mother_phone", "label": "Mother's Phone", "type": "phone"},
    {"key": "mother_occupation", "label": "Mother's Occupation", "type": "text"},
    {"key": "guardian_name", "label": "Guardian Name", "type": "text"},
    {"key": "guardian_phone", "label": "Guardian Phone", "type": "phone"},
]

_COMMON_KEYS = {field["key"] for field in _COMMON_FIELDS}
_STAFF_KEYS = {field["key"] for field in _STAFF_FIELDS}
_STUDENT_KEYS = {field["key"] for field in _STUDENT_FIELDS}
_PROFILE_ATTRIBUTES = {
    "first_name",
    "middle_name",
    "last_name",
    "display_name",
    "date_of_birth",
    "gender",
    "blood_group",
    "address_line1",
    "address_line2",
    "city",
    "state",
    "country",
    "postal_code",
    "emergency_contact_name",
    "emergency_contact_phone",
    "emergency_contact_relationship",
}
_FIELD_KEY_PATTERN = re.compile(r"^custom_[a-z0-9_]{1,90}$")


def _role_field_catalog(role_code: str) -> list[dict[str, Any]]:
    extras = _STUDENT_FIELDS if role_code == "STUDENT" else _STAFF_FIELDS
    fields = [*(_COMMON_FIELDS), *extras]
    return [
        {
            "key": item["key"],
            "label": item["label"],
            "field_type": item["type"],
            "enabled": True if item["key"] in _COMMON_KEYS else False,
            "required": bool(item.get("required", False)),
            "custom": False,
            "options": list(item.get("options", [])),
            "order": index,
        }
        for index, item in enumerate(fields)
    ]


def _active_assignment_query(user_id: uuid.UUID, now: datetime):
    return (
        select(Role.code)
        .join(UserRoleAssignment, UserRoleAssignment.role_id == Role.id)
        .where(
            UserRoleAssignment.user_id == user_id,
            UserRoleAssignment.status == "ACTIVE",
            UserRoleAssignment.valid_from <= now,
            or_(UserRoleAssignment.valid_to.is_(None), UserRoleAssignment.valid_to >= now),
            Role.status == "ACTIVE",
        )
    )


async def require_system_admin(session: AsyncSession, user_id: uuid.UUID) -> None:
    now = datetime.now(timezone.utc)
    result = await session.execute(
        _active_assignment_query(user_id, now).where(
            Role.code == "SYSTEM_ADMIN",
            UserRoleAssignment.scope_type == "UNIVERSITY",
        ).limit(1)
    )
    if result.scalar_one_or_none() is None:
        raise AuthorizationException("Only a System Admin can configure role profile forms.")


class ProfileFormService:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def list_roles(self) -> list[ProfileRoleSchema]:
        result = await self.session.execute(
            select(Role.code, Role.name)
            .where(Role.status == "ACTIVE")
            .order_by(Role.name)
        )
        return [ProfileRoleSchema(code=code, name=name) for code, name in result.all()]

    async def get_role_configuration(self, role_code: str) -> ProfileFormResponse:
        role = await self._get_role(role_code)
        fields = await self._get_effective_fields(role_code)
        return ProfileFormResponse(
            role_code=role.code,
            role_name=role.name,
            fields=[ProfileFieldSchema(**field) for field in fields],
        )

    async def save_role_configuration(
        self,
        role_code: str,
        fields: list[ProfileFieldConfigurationInput],
        updated_by_id: uuid.UUID,
    ) -> ProfileFormResponse:
        role = await self._get_role(role_code)
        builtins = {field["key"]: field for field in _role_field_catalog(role.code)}
        submitted = {field.key: field for field in fields}
        if len(submitted) != len(fields):
            raise ValidationException("Each profile field key must be unique.")
        if not set(builtins).issubset(submitted):
            raise ValidationException("The configuration must include every existing profile field.")

        for field in fields:
            is_builtin = field.key in builtins
            if not is_builtin and not _FIELD_KEY_PATTERN.fullmatch(field.key):
                raise ValidationException("Custom field keys must start with 'custom_' and contain lowercase letters, numbers, or underscores.")
            if is_builtin and field.field_type != builtins[field.key]["field_type"]:
                raise ValidationException(f"The data type for built-in field '{field.key}' cannot be changed.")
            self._validate_options(field.field_type, field.options)

        existing_result = await self.session.execute(
            select(ProfileFieldDefinition).where(ProfileFieldDefinition.role_code == role.code)
        )
        existing_by_key = {item.field_key: item for item in existing_result.scalars().all()}
        for field in fields:
            record = existing_by_key.get(field.key)
            if record is None or not record.is_custom:
                continue
            if record.field_type != field.field_type:
                value_result = await self.session.execute(
                    select(UserProfileFieldValue.value_json).where(
                        UserProfileFieldValue.role_code == role.code,
                        UserProfileFieldValue.field_key == field.key,
                        UserProfileFieldValue.value_json.is_not(None),
                    ).limit(1)
                )
                if value_result.scalar_one_or_none() is not None:
                    raise ConflictException(
                        f"Field '{field.label}' already has saved values; add a new field instead of changing its data type."
                    )
            elif field.field_type == "select":
                option_values_result = await self.session.execute(
                    select(UserProfileFieldValue.value_json).where(
                        UserProfileFieldValue.role_code == role.code,
                        UserProfileFieldValue.field_key == field.key,
                        UserProfileFieldValue.value_json.is_not(None),
                    )
                )
                invalid_values = [
                    value
                    for value in option_values_result.scalars().all()
                    if value not in self._clean_options(field.options)
                ]
                if invalid_values:
                    raise ConflictException(
                        f"Updated dropdown options for '{field.label}' would invalidate saved profile values."
                    )
        for field in fields:
            record = existing_by_key.get(field.key)
            if record is None:
                record = ProfileFieldDefinition(
                    role_code=role.code,
                    field_key=field.key,
                    label=field.label.strip(),
                    field_type=field.field_type,
                    is_custom=field.key not in builtins,
                    is_enabled=field.enabled,
                    is_required=field.required,
                    options_json=self._clean_options(field.options),
                    display_order=field.order,
                    updated_by_id=updated_by_id,
                )
                self.session.add(record)
            else:
                record.label = field.label.strip()
                record.field_type = field.field_type
                record.is_custom = field.key not in builtins
                record.is_enabled = field.enabled
                record.is_required = field.required
                record.options_json = self._clean_options(field.options)
                record.display_order = field.order
                record.updated_by_id = updated_by_id
        provided_keys = set(submitted)
        for key, record in existing_by_key.items():
            if record.is_custom and key not in provided_keys:
                record.is_enabled = False
                record.updated_by_id = updated_by_id

        await self.session.flush()
        return await self.get_role_configuration(role.code)

    async def get_my_form(self, user: User, role_code: str) -> ProfileFormResponse:
        role_code = await self._verify_user_role(user, role_code)
        role = await self._get_role(role_code)
        fields = await self._get_effective_fields(role_code)
        profile, staff, student = await self._get_user_entities(user.id)
        values: dict[str, Any] = {}
        visible_fields: list[dict[str, Any]] = []

        custom_values_result = await self.session.execute(
            select(UserProfileFieldValue).where(
                UserProfileFieldValue.user_id == user.id,
                UserProfileFieldValue.role_code == role_code,
            )
        )
        custom_values = {item.field_key: item.value_json for item in custom_values_result.scalars().all()}

        for field in fields:
            if not field["enabled"]:
                continue
            key = field["key"]
            if not field["custom"]:
                if key in _STAFF_KEYS and staff is None:
                    continue
                if key in _STUDENT_KEYS and student is None:
                    continue
                values[key] = self._read_builtin(key, profile, staff, student, user.username)
            else:
                values[key] = custom_values.get(key)
            visible_fields.append(field)

        return ProfileFormResponse(
            role_code=role.code,
            role_name=role.name,
            fields=[ProfileFieldSchema(**field) for field in visible_fields],
            values=values,
        )

    async def update_my_form(
        self,
        user: User,
        role_code: str,
        values: dict[str, Any],
    ) -> ProfileFormResponse:
        role_code = await self._verify_user_role(user, role_code)
        definitions = await self._get_effective_fields(role_code)
        enabled = {field["key"]: field for field in definitions if field["enabled"]}
        unknown = set(values) - set(enabled)
        if unknown:
            raise AuthorizationException(
                "Your role is not permitted to update one or more submitted profile fields.",
                details=[{"field": key} for key in sorted(unknown)],
            )

        existing_form = await self.get_my_form(user, role_code)
        existing_values = existing_form.values
        normalized: dict[str, Any] = {}
        for key, field in enabled.items():
            if key not in values:
                if field["required"] and existing_values.get(key) in (None, ""):
                    raise ValidationException(f"{field['label']} is required.")
                continue
            value = self._validate_value(field, values[key])
            if field["required"] and value in (None, ""):
                raise ValidationException(f"{field['label']} is required.")
            normalized[key] = value

        profile, staff, student = await self._get_user_entities(user.id)
        if profile is None and any(key in _PROFILE_ATTRIBUTES for key in normalized):
            profile = UserProfile(
                user_id=user.id,
                first_name=(staff or student).first_name if staff or student else "",
                last_name=(staff or student).last_name if staff or student else "",
            )
            self.session.add(profile)

        for key, value in normalized.items():
            if key in _PROFILE_ATTRIBUTES and profile is not None:
                setattr(profile, key, value)
            if staff is not None and (key in _COMMON_KEYS or key in _STAFF_KEYS) and hasattr(staff, key):
                setattr(staff, key, value)
            if student is not None and (key in _COMMON_KEYS or key in _STUDENT_KEYS) and hasattr(student, key):
                setattr(student, key, value)
            if enabled[key]["custom"]:
                custom_value = value.isoformat() if isinstance(value, date) else value
                await self._set_custom_value(user.id, role_code, key, custom_value)

        if normalized:
            self.session.add(
                UserLifecycleEvent(
                    user_id=user.id,
                    event_type="PROFILE_UPDATED",
                    performed_by_id=user.id,
                    reason="User personal profile information updated.",
                    metadata_json={"updated_fields": sorted(normalized)},
                )
            )
        await self.session.flush()
        return await self.get_my_form(user, role_code)

    async def _verify_user_role(self, user: User, role_code: str) -> str:
        normalized_code = role_code.strip().upper()
        if not normalized_code:
            raise ValidationException("A role code is required.")
        now = datetime.now(timezone.utc)
        result = await self.session.execute(_active_assignment_query(user.id, now))
        assigned_roles = set(result.scalars().all())
        user_type_role = (user.user_type or "").upper()
        if normalized_code not in assigned_roles and normalized_code != user_type_role:
            raise AuthorizationException("You do not have an active assignment for this profile role.")
        return normalized_code

    async def _get_role(self, role_code: str) -> Role:
        result = await self.session.execute(
            select(Role).where(Role.code == role_code.upper(), Role.status == "ACTIVE")
        )
        role = result.scalar_one_or_none()
        if role is None:
            raise NotFoundException(f"Active role '{role_code}' was not found.")
        return role

    async def _get_effective_fields(self, role_code: str) -> list[dict[str, Any]]:
        fields = {field["key"]: field for field in _role_field_catalog(role_code)}
        result = await self.session.execute(
            select(ProfileFieldDefinition).where(ProfileFieldDefinition.role_code == role_code)
        )
        for record in result.scalars().all():
            fields[record.field_key] = {
                "key": record.field_key,
                "label": record.label,
                "field_type": record.field_type,
                "enabled": record.is_enabled,
                "required": record.is_required,
                "custom": record.is_custom,
                "options": list(record.options_json or []),
                "order": record.display_order,
            }
        return sorted(fields.values(), key=lambda item: (item["order"], item["label"].lower()))

    async def _get_user_entities(
        self,
        user_id: uuid.UUID,
    ) -> tuple[UserProfile | None, Staff | None, Student | None]:
        profile_result = await self.session.execute(
            select(UserProfile).where(UserProfile.user_id == user_id)
        )
        staff_result = await self.session.execute(
            select(Staff).where(Staff.user_id == user_id)
        )
        student_result = await self.session.execute(
            select(Student).where(Student.user_id == user_id)
        )
        return (
            profile_result.scalar_one_or_none(),
            staff_result.scalar_one_or_none(),
            student_result.scalar_one_or_none(),
        )

    @staticmethod
    def _read_builtin(
        key: str,
        profile: UserProfile | None,
        staff: Staff | None,
        student: Student | None,
        username: str,
    ) -> Any:
        if profile is not None and hasattr(profile, key):
            value = getattr(profile, key)
            if value is not None:
                return value.isoformat() if isinstance(value, date) else value
        for entity in (staff, student):
            if entity is not None and hasattr(entity, key):
                value = getattr(entity, key)
                if value is not None:
                    return value.isoformat() if isinstance(value, date) else value
        if key == "first_name" and profile is None and staff is None and student is None:
            return username
        return None

    async def _set_custom_value(
        self,
        user_id: uuid.UUID,
        role_code: str,
        field_key: str,
        value: Any,
    ) -> None:
        result = await self.session.execute(
            select(UserProfileFieldValue).where(
                UserProfileFieldValue.user_id == user_id,
                UserProfileFieldValue.role_code == role_code,
                UserProfileFieldValue.field_key == field_key,
            )
        )
        record = result.scalar_one_or_none()
        if record is None:
            self.session.add(
                UserProfileFieldValue(
                    user_id=user_id,
                    role_code=role_code,
                    field_key=field_key,
                    value_json=value,
                    updated_by_id=user_id,
                )
            )
        else:
            record.value_json = value
            record.updated_by_id = user_id

    @staticmethod
    def _clean_options(options: list[str]) -> list[str]:
        clean: list[str] = []
        seen: set[str] = set()
        for option in options:
            value = option.strip()
            normalized = value.casefold()
            if value and normalized not in seen:
                clean.append(value[:100])
                seen.add(normalized)
        return clean

    @classmethod
    def _validate_options(cls, field_type: str, options: list[str]) -> None:
        clean = cls._clean_options(options)
        if field_type == "select" and not clean:
            raise ValidationException("Select fields must include at least one option.")
        if field_type != "select" and clean:
            raise ValidationException("Options can only be configured for select fields.")

    @staticmethod
    def _validate_value(field: dict[str, Any], value: Any) -> Any:
        if value is None or value == "":
            return None
        field_type = field["field_type"]
        if field_type in {"text", "textarea", "email", "phone", "select"}:
            if not isinstance(value, str):
                raise ValidationException(f"{field['label']} must be text.")
            if len(value) > (4000 if field_type == "textarea" else 500):
                raise ValidationException(f"{field['label']} is too long.")
            if field_type == "email" and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", value):
                raise ValidationException(f"{field['label']} must be a valid email address.")
            if field_type == "select" and value not in field["options"]:
                raise ValidationException(f"Choose a valid option for {field['label']}.")
            return value
        if field_type == "date":
            if isinstance(value, date):
                return value
            if not isinstance(value, str):
                raise ValidationException(f"{field['label']} must be a valid date.")
            try:
                return date.fromisoformat(value)
            except ValueError as exc:
                raise ValidationException(f"{field['label']} must be a valid date.") from exc
        if field_type == "number":
            if isinstance(value, bool):
                raise ValidationException(f"{field['label']} must be a number.")
            try:
                normalized = float(value)
            except (TypeError, ValueError) as exc:
                raise ValidationException(f"{field['label']} must be a number.") from exc
            if not isfinite(normalized):
                raise ValidationException(f"{field['label']} must be a finite number.")
            return normalized
        if field_type == "boolean":
            if not isinstance(value, bool):
                raise ValidationException(f"{field['label']} must be true or false.")
            return value
        raise ValidationException(f"Unsupported field type '{field_type}'.")
