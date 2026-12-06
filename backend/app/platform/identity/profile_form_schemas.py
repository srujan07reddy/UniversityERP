from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


ProfileFieldType = Literal["text", "textarea", "number", "date", "email", "phone", "select", "boolean"]


class ProfileFieldSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    key: str
    label: str
    field_type: ProfileFieldType
    enabled: bool
    required: bool
    custom: bool
    options: list[str] = Field(default_factory=list)
    order: int = 0


class ProfileFieldConfigurationInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: str = Field(min_length=1, max_length=100, pattern=r"^[a-z][a-z0-9_]*$")
    label: str = Field(min_length=1, max_length=150)
    field_type: ProfileFieldType
    enabled: bool = True
    required: bool = False
    options: list[str] = Field(default_factory=list, max_length=50)
    order: int = Field(default=0, ge=0, le=1000)


class ProfileFieldConfigurationUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fields: list[ProfileFieldConfigurationInput] = Field(max_length=100)


class ProfileRoleSchema(BaseModel):
    code: str
    name: str


class ProfileFormResponse(BaseModel):
    role_code: str
    role_name: str
    fields: list[ProfileFieldSchema]
    values: dict[str, Any] = Field(default_factory=dict)


class ProfileFormUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role_code: str = Field(min_length=1, max_length=100)
    values: dict[str, Any] = Field(max_length=100)
