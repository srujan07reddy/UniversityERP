from enum import Enum
from typing import Any, Dict, Iterable, Optional, Set
from pydantic import BaseModel, Field


class FieldSensitivity(str, Enum):
    PUBLIC = "PUBLIC"
    INTERNAL = "INTERNAL"
    CONFIDENTIAL = "CONFIDENTIAL"
    RESTRICTED = "RESTRICTED"


class FieldAccessRule(BaseModel):
    field_name: str
    sensitivity: FieldSensitivity
    required_permissions: Set[str] = Field(default_factory=set)
    allow_self: bool = True
    mask_value: Optional[str] = "[RESTRICTED]"


# Canonical Field-Level Authorization Policies (RBAC.MD Section 6.4)
CANONICAL_FIELD_RULES: Dict[str, FieldAccessRule] = {
    "aadhar_number": FieldAccessRule(
        field_name="aadhar_number",
        sensitivity=FieldSensitivity.RESTRICTED,
        required_permissions={"student:record:export", "identity:user:read", "staff:profile:create"},
        allow_self=True,
    ),
    "aadhaar_number": FieldAccessRule(
        field_name="aadhaar_number",
        sensitivity=FieldSensitivity.RESTRICTED,
        required_permissions={"student:record:export", "identity:user:read", "staff:profile:create"},
        allow_self=True,
    ),
    "pan_number": FieldAccessRule(
        field_name="pan_number",
        sensitivity=FieldSensitivity.RESTRICTED,
        required_permissions={"staff:profile:create", "finance:fee:verify", "audit:log:read"},
        allow_self=True,
    ),
    "salary_breakdown": FieldAccessRule(
        field_name="salary_breakdown",
        sensitivity=FieldSensitivity.CONFIDENTIAL,
        required_permissions={"finance:fee:verify", "staff:status:update"},
        allow_self=True,
    ),
    "bank_account_number": FieldAccessRule(
        field_name="bank_account_number",
        sensitivity=FieldSensitivity.RESTRICTED,
        required_permissions={"finance:fee:refund", "finance:fee:verify"},
        allow_self=True,
    ),
    "counseling_notes": FieldAccessRule(
        field_name="counseling_notes",
        sensitivity=FieldSensitivity.RESTRICTED,
        required_permissions={"wellbeing:counseling:read"},
        allow_self=False,  # Isolated strictly from general hierarchy & self
    ),
    "counselling_notes": FieldAccessRule(
        field_name="counselling_notes",
        sensitivity=FieldSensitivity.RESTRICTED,
        required_permissions={"wellbeing:counseling:read"},
        allow_self=False,
    ),
    "psychiatric_notes": FieldAccessRule(
        field_name="psychiatric_notes",
        sensitivity=FieldSensitivity.RESTRICTED,
        required_permissions={"wellbeing:counseling:read"},
        allow_self=False,
    ),
}


class FieldAuthorizationPolicy:
    """
    Evaluates field-level serialization policies after endpoint authorization,
    masking restricted/confidential attributes unless the caller holds explicit
    clearance or permitted self-ownership.
    """

    def __init__(
        self,
        granted_permissions: Iterable[str],
        *,
        is_self: bool = False,
        custom_rules: Optional[Dict[str, FieldAccessRule]] = None,
    ) -> None:
        self.granted_permissions: Set[str] = set(granted_permissions)
        self.is_self = is_self
        self.rules = {**CANONICAL_FIELD_RULES, **(custom_rules or {})}

    def can_view_field(self, field_name: str, *, record_is_self: Optional[bool] = None) -> bool:
        rule = self.rules.get(field_name.lower())
        if rule is None:
            return True
        effective_self = self.is_self if record_is_self is None else record_is_self
        if rule.allow_self and effective_self:
            return True
        if rule.required_permissions & self.granted_permissions:
            return True
        return False

    def filter_dict(self, payload: Dict[str, Any], *, record_is_self: Optional[bool] = None) -> Dict[str, Any]:
        if not isinstance(payload, dict):
            return payload
        out: Dict[str, Any] = {}
        for k, v in payload.items():
            rule = self.rules.get(str(k).lower())
            if rule is not None and not self.can_view_field(str(k), record_is_self=record_is_self):
                out[k] = rule.mask_value
            elif isinstance(v, dict):
                out[k] = self.filter_dict(v, record_is_self=record_is_self)
            elif isinstance(v, list):
                out[k] = [
                    self.filter_dict(item, record_is_self=record_is_self) if isinstance(item, dict) else item
                    for item in v
                ]
            else:
                out[k] = v
        return out
