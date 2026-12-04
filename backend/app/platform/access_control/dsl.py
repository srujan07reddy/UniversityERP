import hashlib
import ipaddress
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional, Set, Union
from pydantic import BaseModel, Field, field_validator, model_validator

from app.platform.access_control.attribute_registry import (
    ATTRIBUTE_REGISTRY,
    ConditionOperator,
    DataType,
    LogicalOperator,
    RISK_LEVEL_ORDER,
    parse_strict_utc_datetime,
    validate_rule_against_registry,
)


# ==============================================================================
# Sentinel for Missing / Unresolvable Authoritative Attributes
# ==============================================================================

class _MissingAttributeType:
    """Distinguishes an unresolvable/missing attribute from a legitimate database NULL."""
    def __repr__(self) -> str:
        return "<MISSING_ATTRIBUTE>"


MISSING_ATTRIBUTE = _MissingAttributeType()


# ==============================================================================
# Policy Effect & Evaluation Outcome Enums (Section 11.5)
# ==============================================================================

class PolicyEffect(str, Enum):
    PERMIT = "PERMIT"
    DENY = "DENY"


class PolicyOutcome(str, Enum):
    PERMIT = "PERMIT"
    DENY = "DENY"
    NOT_APPLICABLE = "NOT_APPLICABLE"
    INDETERMINATE = "INDETERMINATE"


class TriBool(str, Enum):
    TRUE = "TRUE"
    FALSE = "FALSE"
    INDETERMINATE = "INDETERMINATE"


# ==============================================================================
# Strictly Typed Restricted Policy DSL Schemas (Section 11.4.4)
# ==============================================================================

class ConditionRule(BaseModel):
    attribute_path: str = Field(..., description="Target registered attribute path")
    operator: ConditionOperator
    expected_value: Union[str, int, float, bool, List[str], List[int], None] = Field(
        ..., description="Expected value for comparison"
    )

    @field_validator("expected_value")
    @classmethod
    def validate_resource_bounds(cls, v: Any) -> Any:
        if isinstance(v, float):
            raise ValueError("Floating point literals are prohibited; use INTEGER or STRING")
        if isinstance(v, str) and len(v) > 255:
            raise ValueError("String values cannot exceed 255 characters")
        if isinstance(v, list) and len(v) > 50:
            raise ValueError("List values cannot exceed 50 items")
        return v

    @model_validator(mode="after")
    def validate_against_attribute_registry(self) -> "ConditionRule":
        validate_rule_against_registry(
            attribute_path=self.attribute_path,
            operator=self.operator,
            expected_value=self.expected_value,
        )
        return self


class ConditionGroup(BaseModel):
    logical_operator: LogicalOperator = LogicalOperator.ALL_OF
    rules: List[ConditionRule] = Field(default_factory=list)
    nested_groups: List["ConditionGroup"] = Field(default_factory=list)

    @field_validator("rules")
    @classmethod
    def validate_max_rules(cls, v: List[ConditionRule]) -> List[ConditionRule]:
        if len(v) > 10:
            raise ValueError("Condition groups cannot exceed 10 rules per group")
        return v

    @field_validator("nested_groups")
    @classmethod
    def validate_nesting_and_emptiness(cls, v: List["ConditionGroup"]) -> List["ConditionGroup"]:
        for group in v:
            if group.nested_groups:
                raise ValueError("Condition groups cannot exceed nesting depth of 2")
        return v

    @model_validator(mode="after")
    def validate_non_empty(self) -> "ConditionGroup":
        if len(self.rules) == 0 and len(self.nested_groups) == 0:
            raise ValueError("Condition group cannot be empty; must contain at least 1 rule or nested group")
        return self


class PolicyDSLSchema(BaseModel):
    dsl_version: str = Field("1.0", pattern=r"^1\.[0-9]+$")
    root_group: ConditionGroup

    @model_validator(mode="after")
    def validate_rule_budget(self) -> "PolicyDSLSchema":
        total_rules = len(self.root_group.rules) + sum(len(g.rules) for g in self.root_group.nested_groups)
        if total_rules > 25:
            raise ValueError(f"Total policy rules ({total_rules}) exceeds budget limit of 25")
        return self


# ==============================================================================
# Canonical Content Hashing & Inspection Helpers
# ==============================================================================

def compute_canonical_content_hash(conditions: Dict[str, Any]) -> str:
    """
    Computes SHA-256 of canonical JSON representation of policy conditions.
    """
    canonical = json.dumps(conditions, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def extract_referenced_attributes(conditions: Dict[str, Any]) -> Set[str]:
    """
    Collects all attribute_path references in a raw or parsed DSL conditions dict.
    """
    refs: Set[str] = set()

    def _walk(group: Dict[str, Any]) -> None:
        for rule in group.get("rules", []):
            path = rule.get("attribute_path")
            if isinstance(path, str):
                refs.add(path)
        for nested in group.get("nested_groups", []):
            if isinstance(nested, dict):
                _walk(nested)

    root = conditions.get("root_group")
    if isinstance(root, dict):
        _walk(root)
    return refs


def extract_window_names(conditions: Dict[str, Any]) -> Set[str]:
    """
    Collects named temporal windows referenced by WITHIN_WINDOW rules.
    """
    names: Set[str] = set()

    def _walk(group: Dict[str, Any]) -> None:
        for rule in group.get("rules", []):
            if rule.get("operator") == ConditionOperator.WITHIN_WINDOW.value:
                exp = rule.get("expected_value")
                if isinstance(exp, str):
                    names.add(exp)
        for nested in group.get("nested_groups", []):
            if isinstance(nested, dict):
                _walk(nested)

    root = conditions.get("root_group")
    if isinstance(root, dict):
        _walk(root)
    return names


# ==============================================================================
# Deterministic Condition Evaluator V1 (Section 11.4.2 & 11.4.3)
# ==============================================================================

@dataclass
class PolicyEvalResult:
    outcome: PolicyOutcome
    reason_code: str
    failed_attributes: List[str] = field(default_factory=list)


class ConditionEvaluatorV1:
    """
    Deterministic three-valued policy condition evaluator (TRUE / FALSE / INDETERMINATE).
    Supports DSL version '1.0' only; unrecognized or retired DSL versions yield INDETERMINATE.
    """

    SUPPORTED_DSL_VERSIONS = {"1.0"}

    @classmethod
    def evaluate_policy(
        cls,
        *,
        dsl_version: str,
        effect: str,
        raw_conditions: Dict[str, Any],
        attribute_bag: Dict[str, Any],
        temporal_windows: Optional[Dict[str, bool]] = None,
        verified_campus_cidrs: Optional[List[str]] = None,
        unverified_cidrs: Optional[List[str]] = None,
    ) -> PolicyEvalResult:
        # Check DSL version compatibility (Section 11.4.5 / S43-29)
        if dsl_version not in cls.SUPPORTED_DSL_VERSIONS:
            return PolicyEvalResult(
                outcome=PolicyOutcome.INDETERMINATE,
                reason_code="UNSUPPORTED_DSL_VERSION",
            )

        try:
            dsl = PolicyDSLSchema.model_validate(raw_conditions)
        except Exception:
            return PolicyEvalResult(
                outcome=PolicyOutcome.INDETERMINATE,
                reason_code="INVALID_POLICY_DSL",
            )

        if dsl.dsl_version not in cls.SUPPORTED_DSL_VERSIONS:
            return PolicyEvalResult(
                outcome=PolicyOutcome.INDETERMINATE,
                reason_code="UNSUPPORTED_DSL_VERSION",
            )

        failed_attrs: List[str] = []
        group_result = cls.evaluate_group(
            group=dsl.root_group,
            attribute_bag=attribute_bag,
            temporal_windows=temporal_windows or {},
            verified_campus_cidrs=verified_campus_cidrs or [],
            unverified_cidrs=unverified_cidrs or [],
            failed_attrs=failed_attrs,
        )

        if group_result == TriBool.INDETERMINATE:
            return PolicyEvalResult(
                outcome=PolicyOutcome.INDETERMINATE,
                reason_code="MISSING_ATTRIBUTE" if failed_attrs else "EVALUATION_INDETERMINATE",
                failed_attributes=failed_attrs,
            )

        if group_result == TriBool.FALSE:
            return PolicyEvalResult(
                outcome=PolicyOutcome.NOT_APPLICABLE,
                reason_code="CONDITIONS_NOT_SATISFIED",
                failed_attributes=failed_attrs,
            )

        # Group evaluated to TRUE
        if effect == PolicyEffect.DENY.value:
            return PolicyEvalResult(outcome=PolicyOutcome.DENY, reason_code="EXPLICIT_POLICY_DENY")
        return PolicyEvalResult(outcome=PolicyOutcome.PERMIT, reason_code="PERMITTED")

    @classmethod
    def evaluate_group(
        cls,
        *,
        group: ConditionGroup,
        attribute_bag: Dict[str, Any],
        temporal_windows: Dict[str, bool],
        verified_campus_cidrs: List[str],
        failed_attrs: List[str],
        unverified_cidrs: Optional[List[str]] = None,
    ) -> TriBool:
        op = group.logical_operator
        children_results: List[TriBool] = []
        unverified = unverified_cidrs or []

        # Evaluate direct rules and nested groups sequentially with deterministic short-circuiting
        def _iter_children() -> List[TriBool]:
            results: List[TriBool] = []
            for rule in group.rules:
                res = cls.evaluate_rule(
                    rule=rule,
                    attribute_bag=attribute_bag,
                    temporal_windows=temporal_windows,
                    verified_campus_cidrs=verified_campus_cidrs,
                    unverified_cidrs=unverified,
                    failed_attrs=failed_attrs,
                )
                results.append(res)
                if op == LogicalOperator.ALL_OF and res == TriBool.FALSE:
                    return results
                if op == LogicalOperator.ANY_OF and res == TriBool.TRUE:
                    return results
                if op == LogicalOperator.NONE_OF and res == TriBool.TRUE:
                    return results

            for nested in group.nested_groups:
                res = cls.evaluate_group(
                    group=nested,
                    attribute_bag=attribute_bag,
                    temporal_windows=temporal_windows,
                    verified_campus_cidrs=verified_campus_cidrs,
                    unverified_cidrs=unverified,
                    failed_attrs=failed_attrs,
                )
                results.append(res)
                if op == LogicalOperator.ALL_OF and res == TriBool.FALSE:
                    return results
                if op == LogicalOperator.ANY_OF and res == TriBool.TRUE:
                    return results
                if op == LogicalOperator.NONE_OF and res == TriBool.TRUE:
                    return results
            return results

        children_results = _iter_children()

        if op == LogicalOperator.ALL_OF:
            if TriBool.FALSE in children_results:
                return TriBool.FALSE
            if TriBool.INDETERMINATE in children_results:
                return TriBool.INDETERMINATE
            return TriBool.TRUE

        if op == LogicalOperator.ANY_OF:
            if TriBool.TRUE in children_results:
                return TriBool.TRUE
            if TriBool.INDETERMINATE in children_results:
                return TriBool.INDETERMINATE
            return TriBool.FALSE

        if op == LogicalOperator.NONE_OF:
            if TriBool.TRUE in children_results:
                return TriBool.FALSE
            if TriBool.INDETERMINATE in children_results:
                return TriBool.INDETERMINATE
            return TriBool.TRUE

        return TriBool.INDETERMINATE

    @classmethod
    def evaluate_rule(
        cls,
        *,
        rule: ConditionRule,
        attribute_bag: Dict[str, Any],
        temporal_windows: Dict[str, bool],
        verified_campus_cidrs: List[str],
        failed_attrs: List[str],
        unverified_cidrs: Optional[List[str]] = None,
    ) -> TriBool:
        attr_def = ATTRIBUTE_REGISTRY.get(rule.attribute_path)
        if not attr_def:
            failed_attrs.append(rule.attribute_path)
            return TriBool.INDETERMINATE

        actual = attribute_bag.get(rule.attribute_path, MISSING_ATTRIBUTE)
        op = rule.operator
        expected = rule.expected_value

        # 1. Missing Value Handling (Section 11.4.3)
        if actual is MISSING_ATTRIBUTE:
            if op == ConditionOperator.EXISTS:
                return TriBool.FALSE
            failed_attrs.append(rule.attribute_path)
            return TriBool.INDETERMINATE

        # 2. Legitimate Database NULL Handling (Section 11.4.3)
        if actual is None:
            if op == ConditionOperator.EQUALS:
                res = expected is None
            elif op == ConditionOperator.NOT_EQUALS:
                res = expected is not None
            elif op == ConditionOperator.IN:
                res = False
            elif op == ConditionOperator.NOT_IN:
                res = True
            elif op == ConditionOperator.EXISTS:
                res = False
            else:
                res = False
            if not res:
                failed_attrs.append(rule.attribute_path)
            return TriBool.TRUE if res else TriBool.FALSE

        # 3. Non-Null Authoritative Evaluation
        res = False
        try:
            if op == ConditionOperator.EXISTS:
                res = bool(expected)

            elif op == ConditionOperator.IS_ACTIVE:
                if attr_def.data_type == DataType.BOOLEAN:
                    res = bool(actual) is bool(expected)
                elif isinstance(actual, str):
                    is_act = actual.upper() == "ACTIVE"
                    res = is_act is bool(expected)
                else:
                    res = False

            elif op == ConditionOperator.EQUALS:
                if isinstance(actual, list):
                    res = expected in actual
                elif attr_def.data_type == DataType.UUID:
                    res = str(actual).lower() == str(expected).lower()
                elif attr_def.data_type == DataType.IP_NETWORK:
                    res = str(actual) == str(expected)
                else:
                    res = actual == expected

            elif op == ConditionOperator.NOT_EQUALS:
                if attr_def.data_type == DataType.UUID:
                    res = str(actual).lower() != str(expected).lower()
                else:
                    res = actual != expected

            elif op == ConditionOperator.IN:
                exp_list = expected if isinstance(expected, list) else []
                if isinstance(actual, list):
                    res = any(item in exp_list for item in actual)
                elif attr_def.data_type == DataType.UUID:
                    norm_exp = {str(x).lower() for x in exp_list}
                    res = str(actual).lower() in norm_exp
                else:
                    res = actual in exp_list

            elif op == ConditionOperator.NOT_IN:
                exp_list = expected if isinstance(expected, list) else []
                if attr_def.data_type == DataType.UUID:
                    norm_exp = {str(x).lower() for x in exp_list}
                    res = str(actual).lower() not in norm_exp
                else:
                    res = actual not in exp_list

            elif op == ConditionOperator.CONTAINS:
                if isinstance(actual, (list, set, tuple)):
                    res = expected in actual
                elif isinstance(actual, str) and isinstance(expected, str):
                    res = expected in actual
                else:
                    res = False

            elif op == ConditionOperator.GREATER_THAN:
                if attr_def.attribute_path == "action.risk_level":
                    res = RISK_LEVEL_ORDER.get(str(actual), 0) > RISK_LEVEL_ORDER.get(str(expected), 0)
                elif attr_def.data_type == DataType.DATETIME:
                    act_dt = actual if isinstance(actual, datetime) else parse_strict_utc_datetime(str(actual))
                    exp_dt = parse_strict_utc_datetime(str(expected))
                    res = act_dt > exp_dt
                else:
                    res = int(actual) > int(expected)  # type: ignore[arg-type]

            elif op == ConditionOperator.LESS_THAN:
                if attr_def.data_type == DataType.DATETIME:
                    act_dt = actual if isinstance(actual, datetime) else parse_strict_utc_datetime(str(actual))
                    exp_dt = parse_strict_utc_datetime(str(expected))
                    res = act_dt < exp_dt
                else:
                    res = int(actual) < int(expected)  # type: ignore[arg-type]

            elif op == ConditionOperator.WITHIN_WINDOW:
                if isinstance(expected, list) and len(expected) == 2:
                    act_dt = actual if isinstance(actual, datetime) else parse_strict_utc_datetime(str(actual))
                    if act_dt.tzinfo is None:
                        act_dt = act_dt.replace(tzinfo=timezone.utc)
                    start_dt = parse_strict_utc_datetime(expected[0])
                    end_dt = parse_strict_utc_datetime(expected[1])
                    res = start_dt <= act_dt <= end_dt
                elif isinstance(expected, str):
                    # Named window resolved by ITemporalWindowResolver in PIP
                    if expected not in temporal_windows:
                        failed_attrs.append(rule.attribute_path)
                        return TriBool.INDETERMINATE
                    res = bool(temporal_windows[expected])
                else:
                    res = False

            elif op == ConditionOperator.CIDR_MATCHES:
                ip_obj = ipaddress.ip_address(str(actual))
                cidrs = expected if isinstance(expected, list) else [str(expected)]
                unverified_nets = [ipaddress.ip_network(u, strict=False) for u in (unverified_cidrs or [])]
                verified_nets = [ipaddress.ip_network(v, strict=False) for v in verified_campus_cidrs]
                matched = False
                for c in cidrs:
                    net = ipaddress.ip_network(c, strict=False)
                    if ip_obj in net:
                        # Reject unverified placeholder CIDRs unless explicitly overridden by a VERIFIED zone
                        is_unverified = any(net.overlaps(un) for un in unverified_nets)
                        is_verified = any(ip_obj in vn for vn in verified_nets)
                        if is_unverified and not is_verified:
                            continue
                        matched = True
                        break
                res = matched

        except Exception:
            failed_attrs.append(rule.attribute_path)
            return TriBool.INDETERMINATE

        if not res:
            failed_attrs.append(rule.attribute_path)
        return TriBool.TRUE if res else TriBool.FALSE
