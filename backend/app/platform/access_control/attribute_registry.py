import ipaddress
import re
from datetime import datetime
from enum import Enum
from typing import Any, Dict, Optional, Set
from pydantic import BaseModel


# ==============================================================================
# Enums: Attribute Data Types, Sensitivity, Operators
# ==============================================================================

class DataType(str, Enum):
    STRING = "STRING"
    UUID = "UUID"
    INTEGER = "INTEGER"
    BOOLEAN = "BOOLEAN"
    DATETIME = "DATETIME"
    IP_NETWORK = "IP_NETWORK"


class AttributeSensitivity(str, Enum):
    PUBLIC = "PUBLIC"
    INTERNAL = "INTERNAL"
    CONFIDENTIAL = "CONFIDENTIAL"
    RESTRICTED = "RESTRICTED"


class ConditionOperator(str, Enum):
    EQUALS = "EQUALS"
    NOT_EQUALS = "NOT_EQUALS"
    IN = "IN"
    NOT_IN = "NOT_IN"
    CONTAINS = "CONTAINS"
    EXISTS = "EXISTS"
    IS_ACTIVE = "IS_ACTIVE"
    WITHIN_WINDOW = "WITHIN_WINDOW"
    CIDR_MATCHES = "CIDR_MATCHES"
    GREATER_THAN = "GREATER_THAN"
    LESS_THAN = "LESS_THAN"


class LogicalOperator(str, Enum):
    ALL_OF = "ALL_OF"
    ANY_OF = "ANY_OF"
    NONE_OF = "NONE_OF"


class AttributeDefinition(BaseModel):
    attribute_path: str
    data_type: DataType
    authoritative_source: str
    resolver_name: str
    permitted_operators: Set[ConditionOperator]
    is_nullable: bool = False
    sensitivity: AttributeSensitivity = AttributeSensitivity.INTERNAL
    missing_value_behavior: str = "INDETERMINATE"


# ==============================================================================
# Canonical Attribute Catalog (Section 11.3.3)
# ==============================================================================

_CANONICAL_ATTRIBUTES = [
    AttributeDefinition(
        attribute_path="subject.id",
        data_type=DataType.UUID,
        authoritative_source="JWT Claims (sub)",
        resolver_name="subject_resolver",
        permitted_operators={ConditionOperator.EQUALS, ConditionOperator.NOT_EQUALS, ConditionOperator.IN, ConditionOperator.NOT_IN},
        is_nullable=False,
        sensitivity=AttributeSensitivity.INTERNAL,
    ),
    AttributeDefinition(
        attribute_path="subject.user_type",
        data_type=DataType.STRING,
        authoritative_source="DB: users.user_type",
        resolver_name="subject_resolver",
        permitted_operators={ConditionOperator.EQUALS, ConditionOperator.NOT_EQUALS, ConditionOperator.IN, ConditionOperator.NOT_IN},
        is_nullable=False,
        sensitivity=AttributeSensitivity.INTERNAL,
    ),
    AttributeDefinition(
        attribute_path="subject.account_status",
        data_type=DataType.STRING,
        authoritative_source="DB: users.account_status",
        resolver_name="subject_resolver",
        permitted_operators={ConditionOperator.EQUALS, ConditionOperator.NOT_EQUALS, ConditionOperator.IS_ACTIVE},
        is_nullable=False,
        sensitivity=AttributeSensitivity.INTERNAL,
    ),
    AttributeDefinition(
        attribute_path="subject.staff_id",
        data_type=DataType.UUID,
        authoritative_source="DB: staff.id",
        resolver_name="subject_resolver",
        permitted_operators={ConditionOperator.EQUALS, ConditionOperator.EXISTS},
        is_nullable=True,
        sensitivity=AttributeSensitivity.INTERNAL,
    ),
    AttributeDefinition(
        attribute_path="subject.student_id",
        data_type=DataType.UUID,
        authoritative_source="DB: students.id",
        resolver_name="subject_resolver",
        permitted_operators={ConditionOperator.EQUALS, ConditionOperator.EXISTS},
        is_nullable=True,
        sensitivity=AttributeSensitivity.INTERNAL,
    ),
    AttributeDefinition(
        attribute_path="subject.assigned_roles",
        data_type=DataType.STRING,
        authoritative_source="DB: user_role_assignments",
        resolver_name="subject_resolver",
        permitted_operators={ConditionOperator.CONTAINS, ConditionOperator.IN, ConditionOperator.EQUALS},
        is_nullable=False,
        sensitivity=AttributeSensitivity.INTERNAL,
    ),
    AttributeDefinition(
        attribute_path="subject.mfa_freshness_seconds",
        data_type=DataType.INTEGER,
        authoritative_source="JWT: now() - mfa_time",
        resolver_name="session_resolver",
        permitted_operators={ConditionOperator.LESS_THAN, ConditionOperator.GREATER_THAN},
        is_nullable=True,
        sensitivity=AttributeSensitivity.CONFIDENTIAL,
    ),
    AttributeDefinition(
        attribute_path="subject.assurance_level",
        data_type=DataType.STRING,
        authoritative_source="JWT: amr claim parsing",
        resolver_name="session_resolver",
        permitted_operators={ConditionOperator.EQUALS, ConditionOperator.IN},
        is_nullable=False,
        sensitivity=AttributeSensitivity.CONFIDENTIAL,
    ),
    AttributeDefinition(
        attribute_path="resource.id",
        data_type=DataType.UUID,
        authoritative_source="Request URL Target",
        resolver_name="resource_context_resolver",
        permitted_operators={ConditionOperator.EQUALS, ConditionOperator.NOT_EQUALS, ConditionOperator.IN},
        is_nullable=False,
        sensitivity=AttributeSensitivity.INTERNAL,
    ),
    AttributeDefinition(
        attribute_path="resource.resource_type",
        data_type=DataType.STRING,
        authoritative_source="Endpoint Contract",
        resolver_name="resource_context_resolver",
        permitted_operators={ConditionOperator.EQUALS, ConditionOperator.IN},
        is_nullable=False,
        sensitivity=AttributeSensitivity.PUBLIC,
    ),
    AttributeDefinition(
        attribute_path="resource.university_id",
        data_type=DataType.UUID,
        authoritative_source="Domain Entity",
        resolver_name="resource_context_resolver",
        permitted_operators={ConditionOperator.EQUALS},
        is_nullable=False,
        sensitivity=AttributeSensitivity.INTERNAL,
    ),
    AttributeDefinition(
        attribute_path="resource.org_unit_id",
        data_type=DataType.UUID,
        authoritative_source="Domain Entity (Null for Univ-Wide)",
        resolver_name="resource_context_resolver",
        permitted_operators={ConditionOperator.EQUALS, ConditionOperator.IN, ConditionOperator.EXISTS},
        is_nullable=True,
        sensitivity=AttributeSensitivity.INTERNAL,
    ),
    AttributeDefinition(
        attribute_path="resource.lifecycle_status",
        data_type=DataType.STRING,
        authoritative_source="Domain Entity",
        resolver_name="resource_context_resolver",
        permitted_operators={ConditionOperator.EQUALS, ConditionOperator.IN, ConditionOperator.NOT_EQUALS},
        is_nullable=False,
        sensitivity=AttributeSensitivity.INTERNAL,
    ),
    AttributeDefinition(
        attribute_path="resource.is_owner",
        data_type=DataType.BOOLEAN,
        authoritative_source="Domain Ownership Resolver",
        resolver_name="resource_ownership_resolver",
        permitted_operators={ConditionOperator.EQUALS, ConditionOperator.IS_ACTIVE},
        is_nullable=False,
        sensitivity=AttributeSensitivity.INTERNAL,
    ),
    AttributeDefinition(
        attribute_path="resource.owner_id",
        data_type=DataType.UUID,
        authoritative_source="Domain Ownership Resolver",
        resolver_name="resource_ownership_resolver",
        permitted_operators={ConditionOperator.EQUALS, ConditionOperator.NOT_EQUALS, ConditionOperator.EXISTS},
        is_nullable=True,
        sensitivity=AttributeSensitivity.INTERNAL,
    ),
    AttributeDefinition(
        attribute_path="action.action_code",
        data_type=DataType.STRING,
        authoritative_source="PEP Route Declaration",
        resolver_name="action_resolver",
        permitted_operators={ConditionOperator.EQUALS, ConditionOperator.IN},
        is_nullable=False,
        sensitivity=AttributeSensitivity.PUBLIC,
    ),
    AttributeDefinition(
        attribute_path="action.domain",
        data_type=DataType.STRING,
        authoritative_source="Permission Catalog",
        resolver_name="action_resolver",
        permitted_operators={ConditionOperator.EQUALS, ConditionOperator.IN},
        is_nullable=False,
        sensitivity=AttributeSensitivity.PUBLIC,
    ),
    AttributeDefinition(
        attribute_path="action.risk_level",
        data_type=DataType.STRING,
        authoritative_source="Permission Catalog",
        resolver_name="action_resolver",
        permitted_operators={ConditionOperator.EQUALS, ConditionOperator.IN, ConditionOperator.GREATER_THAN},
        is_nullable=False,
        sensitivity=AttributeSensitivity.PUBLIC,
    ),
    AttributeDefinition(
        attribute_path="environment.system_time",
        data_type=DataType.DATETIME,
        authoritative_source="NTP Clock (UTC)",
        resolver_name="environment_resolver",
        permitted_operators={ConditionOperator.WITHIN_WINDOW, ConditionOperator.GREATER_THAN, ConditionOperator.LESS_THAN},
        is_nullable=False,
        sensitivity=AttributeSensitivity.PUBLIC,
    ),
    AttributeDefinition(
        attribute_path="environment.client_ip",
        data_type=DataType.IP_NETWORK,
        authoritative_source="Verified Proxy Traversal",
        resolver_name="environment_resolver",
        permitted_operators={ConditionOperator.CIDR_MATCHES, ConditionOperator.EQUALS},
        is_nullable=False,
        sensitivity=AttributeSensitivity.CONFIDENTIAL,
    ),
    AttributeDefinition(
        attribute_path="environment.is_campus",
        data_type=DataType.BOOLEAN,
        authoritative_source="Verified Proxy Traversal",
        resolver_name="environment_resolver",
        permitted_operators={ConditionOperator.EQUALS, ConditionOperator.IS_ACTIVE},
        is_nullable=False,
        sensitivity=AttributeSensitivity.INTERNAL,
    ),
    AttributeDefinition(
        attribute_path="environment.session_mfa",
        data_type=DataType.BOOLEAN,
        authoritative_source="Session Token Claims",
        resolver_name="session_resolver",
        permitted_operators={ConditionOperator.EQUALS, ConditionOperator.IS_ACTIVE},
        is_nullable=False,
        sensitivity=AttributeSensitivity.CONFIDENTIAL,
    ),
]

ATTRIBUTE_REGISTRY: Dict[str, AttributeDefinition] = {
    attr.attribute_path: attr for attr in _CANONICAL_ATTRIBUTES
}

# ==============================================================================
# Type-Specific Value Validation (Section 11.3.4)
# ==============================================================================

_UUID_REGEX = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
_ISO_UTC_REGEX = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|\+00:00)$")
_INT32_MIN = -2147483648
_INT32_MAX = 2147483647

RISK_LEVEL_ORDER = {"LOW": 1, "STANDARD": 2, "SENSITIVE": 3, "CRITICAL": 4}
ASSURANCE_LEVEL_ORDER = {"AAL1": 1, "AAL2": 2}


def get_attribute_definition(attribute_path: str) -> AttributeDefinition:
    attr_def = ATTRIBUTE_REGISTRY.get(attribute_path)
    if not attr_def:
        raise ValueError(f"Unregistered attribute path: '{attribute_path}' is not in the canonical Attribute Registry")
    return attr_def


def parse_strict_utc_datetime(val: Any) -> datetime:
    if not isinstance(val, str) or not _ISO_UTC_REGEX.match(val):
        raise ValueError(f"Expected strict ISO-8601 UTC datetime string (YYYY-MM-DDTHH:MM:SSZ), got {val!r}")
    normalized = val[:-1] + "+00:00" if val.endswith("Z") else val
    return datetime.fromisoformat(normalized)


def validate_scalar_for_type(val: Any, data_type: DataType) -> Any:
    if data_type == DataType.UUID:
        if not isinstance(val, str) or not _UUID_REGEX.match(val):
            raise ValueError(f"Invalid UUID format: {val!r}")
        return val.lower()

    if data_type == DataType.STRING:
        if not isinstance(val, str) or len(val) < 1 or len(val) > 255:
            raise ValueError("STRING value must be between 1 and 255 characters")
        if any(ord(ch) < 32 for ch in val):
            raise ValueError("STRING value cannot contain control characters")
        return val

    if data_type == DataType.INTEGER:
        if isinstance(val, bool) or not isinstance(val, int):
            raise ValueError(f"Expected strict INTEGER, got {type(val).__name__}")
        if val < _INT32_MIN or val > _INT32_MAX:
            raise ValueError("INTEGER value out of 32-bit signed range")
        return val

    if data_type == DataType.BOOLEAN:
        if not isinstance(val, bool):
            raise ValueError(f"Expected strict JSON boolean literal, got {val!r}")
        return val

    if data_type == DataType.DATETIME:
        parse_strict_utc_datetime(val)
        return val

    if data_type == DataType.IP_NETWORK:
        if not isinstance(val, str):
            raise ValueError("IP_NETWORK value must be a CIDR or IP string")
        try:
            ipaddress.ip_network(val, strict=False)
        except ValueError as exc:
            raise ValueError(f"Invalid IP_NETWORK CIDR '{val}': {exc}") from exc
        return val

    raise ValueError(f"Unsupported data type: {data_type}")


def validate_rule_against_registry(
    attribute_path: str,
    operator: ConditionOperator,
    expected_value: Any,
) -> AttributeDefinition:
    attr_def = get_attribute_definition(attribute_path)

    if operator not in attr_def.permitted_operators:
        raise ValueError(
            f"Operator '{operator.value}' is not permitted for attribute '{attribute_path}'. "
            f"Allowed: {sorted(op.value for op in attr_def.permitted_operators)}"
        )

    if operator == ConditionOperator.EXISTS:
        if not isinstance(expected_value, bool):
            raise ValueError("EXISTS operator requires a strict boolean expected_value")
        return attr_def

    if operator == ConditionOperator.IS_ACTIVE:
        if not isinstance(expected_value, bool):
            raise ValueError("IS_ACTIVE operator requires a strict boolean expected_value")
        return attr_def

    if operator == ConditionOperator.WITHIN_WINDOW:
        if isinstance(expected_value, list):
            if len(expected_value) != 2:
                raise ValueError("WITHIN_WINDOW list expected_value must contain exactly [start_utc, end_utc]")
            start_dt = parse_strict_utc_datetime(expected_value[0])
            end_dt = parse_strict_utc_datetime(expected_value[1])
            if end_dt <= start_dt:
                raise ValueError("WITHIN_WINDOW end_utc must be strictly after start_utc")
        elif isinstance(expected_value, str):
            validate_scalar_for_type(expected_value, DataType.STRING)
        else:
            raise ValueError("WITHIN_WINDOW requires [start_utc, end_utc] list or named window identifier string")
        return attr_def

    if operator == ConditionOperator.CIDR_MATCHES:
        if isinstance(expected_value, list):
            if not expected_value or len(expected_value) > 50:
                raise ValueError("CIDR_MATCHES list must contain between 1 and 50 CIDR blocks")
            for item in expected_value:
                validate_scalar_for_type(item, DataType.IP_NETWORK)
        else:
            validate_scalar_for_type(expected_value, DataType.IP_NETWORK)
        return attr_def

    if operator in (ConditionOperator.IN, ConditionOperator.NOT_IN):
        if not isinstance(expected_value, list) or len(expected_value) == 0:
            raise ValueError(f"{operator.value} requires a non-empty list of values")
        if len(expected_value) > 50:
            raise ValueError(f"{operator.value} list cannot exceed 50 items")
        for item in expected_value:
            validate_scalar_for_type(item, attr_def.data_type)
        return attr_def

    if operator == ConditionOperator.CONTAINS:
        validate_scalar_for_type(expected_value, attr_def.data_type)
        return attr_def

    if operator in (ConditionOperator.GREATER_THAN, ConditionOperator.LESS_THAN):
        if attr_def.attribute_path == "action.risk_level":
            if expected_value not in RISK_LEVEL_ORDER:
                raise ValueError("action.risk_level comparison requires LOW, STANDARD, SENSITIVE, or CRITICAL")
            return attr_def
        validate_scalar_for_type(expected_value, attr_def.data_type)
        return attr_def

    # EQUALS / NOT_EQUALS
    if expected_value is None:
        if not attr_def.is_nullable:
            raise ValueError(f"Attribute '{attribute_path}' is non-nullable and cannot compare against null")
        return attr_def

    validate_scalar_for_type(expected_value, attr_def.data_type)
    return attr_def
