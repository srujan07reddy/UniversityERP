import ipaddress
import uuid
from datetime import datetime, timezone
import pytest
from pydantic import ValidationError

from app.platform.access_control.attribute_registry import ATTRIBUTE_REGISTRY, ConditionOperator, LogicalOperator
from app.platform.access_control.cache import compute_role_vector_hash
from app.platform.access_control.dsl import (
    MISSING_ATTRIBUTE,
    ConditionEvaluatorV1,
    ConditionGroup,
    ConditionRule,
    PolicyDSLSchema,
    PolicyOutcome,
    TriBool,
    compute_canonical_content_hash,
)
from app.platform.access_control.environment import (
    derive_session_assurance,
    evaluate_network_zones,
    extract_verified_client_ip_strict_proxy,
    parse_trusted_proxy_networks,
)
from app.platform.access_control.events import redact_audit_evidence
from app.platform.access_control.exceptions import (
    AmbiguousProxyChainException,
    EmptyForwardedHeaderException,
    ExcessiveProxyHopsException,
    MalformedForwardedHeaderException,
)
from app.platform.access_control.models import NetworkZone
from app.platform.access_control.pip import PolicyInformationPoint


def test_attribute_registry_catalog_completeness():
    """Verify all 22 canonical attributes from RBAC.MD v3.4 Section 11.3.3 are registered."""
    expected_paths = {
        "subject.id", "subject.user_type", "subject.account_status",
        "subject.staff_id", "subject.student_id", "subject.assigned_roles",
        "subject.mfa_freshness_seconds", "subject.assurance_level",
        "resource.id", "resource.resource_type", "resource.university_id",
        "resource.org_unit_id", "resource.lifecycle_status",
        "resource.is_owner", "resource.owner_id",
        "action.action_code", "action.domain", "action.risk_level",
        "environment.system_time", "environment.client_ip",
        "environment.is_campus", "environment.session_mfa",
    }
    assert expected_paths.issubset(set(ATTRIBUTE_REGISTRY.keys()))


def test_s43_18_28_36_dsl_validation_rejects_malformed_unregistered_and_bounds():
    """S43-18, S43-28, S43-36: Reject unregistered attributes, invalid operators, empty groups, >10 rules, depth > 2, >25 total rules."""
    # Unregistered attribute (S43-28)
    with pytest.raises(ValidationError):
        PolicyDSLSchema(
            root_group=ConditionGroup(
                rules=[ConditionRule(attribute_path="resource.is_super_admin", operator=ConditionOperator.EQUALS, expected_value=True)]
            )
        )

    # Incompatible operator
    with pytest.raises(ValidationError):
        PolicyDSLSchema(
            root_group=ConditionGroup(
                rules=[ConditionRule(attribute_path="resource.is_owner", operator=ConditionOperator.CIDR_MATCHES, expected_value="10.0.0.0/8")]
            )
        )

    # Non-boolean literal for BOOLEAN attribute
    with pytest.raises(ValidationError):
        PolicyDSLSchema(
            root_group=ConditionGroup(
                rules=[ConditionRule(attribute_path="resource.is_owner", operator=ConditionOperator.EQUALS, expected_value="true")]
            )
        )

    # Empty condition group (S43-36)
    with pytest.raises(ValidationError):
        ConditionGroup(logical_operator=LogicalOperator.ALL_OF, rules=[], nested_groups=[])

    # >10 rules per group (S43-36)
    too_many_rules = [
        ConditionRule(attribute_path="subject.user_type", operator=ConditionOperator.EQUALS, expected_value="FACULTY")
        for _ in range(11)
    ]
    with pytest.raises(ValidationError):
        ConditionGroup(rules=too_many_rules)

    # Nesting depth > 2
    leaf = ConditionGroup(
        rules=[ConditionRule(attribute_path="resource.is_owner", operator=ConditionOperator.EQUALS, expected_value=True)]
    )
    mid = ConditionGroup(rules=[], nested_groups=[leaf])
    with pytest.raises(ValidationError):
        ConditionGroup(rules=[], nested_groups=[mid])

    # Total policy rules > 25
    g1 = ConditionGroup(
        rules=[ConditionRule(attribute_path="subject.user_type", operator=ConditionOperator.EQUALS, expected_value="FACULTY") for _ in range(10)]
    )
    g2 = ConditionGroup(
        rules=[ConditionRule(attribute_path="subject.user_type", operator=ConditionOperator.EQUALS, expected_value="STAFF") for _ in range(10)]
    )
    g3 = ConditionGroup(
        rules=[ConditionRule(attribute_path="subject.user_type", operator=ConditionOperator.EQUALS, expected_value="STUDENT") for _ in range(6)]
    )
    with pytest.raises(ValidationError):
        PolicyDSLSchema(
            root_group=ConditionGroup(
                rules=[],
                nested_groups=[g1, g2, g3],
            )
        )


def test_s43_44_deterministic_truth_tables_all_any_none():
    """S43-44: Exhaustive verification of ALL_OF, ANY_OF, NONE_OF truth tables including INDETERMINATE."""
    rule_true = {"attribute_path": "resource.is_owner", "operator": "EQUALS", "expected_value": True}
    rule_false = {"attribute_path": "environment.is_campus", "operator": "EQUALS", "expected_value": True}
    rule_missing = {"attribute_path": "resource.university_id", "operator": "EQUALS", "expected_value": str(uuid.uuid4())}

    bag = {
        "resource.is_owner": True,
        "environment.is_campus": False,
        "resource.university_id": MISSING_ATTRIBUTE,
    }

    # ALL_OF: TRUE + FALSE -> FALSE (NOT_APPLICABLE) even if MISSING present
    res = ConditionEvaluatorV1.evaluate_policy(
        dsl_version="1.0",
        effect="PERMIT",
        raw_conditions={"dsl_version": "1.0", "root_group": {"logical_operator": "ALL_OF", "rules": [rule_true, rule_false, rule_missing]}},
        attribute_bag=bag,
    )
    assert res.outcome == PolicyOutcome.NOT_APPLICABLE

    # ALL_OF: TRUE + MISSING -> INDETERMINATE
    res = ConditionEvaluatorV1.evaluate_policy(
        dsl_version="1.0",
        effect="PERMIT",
        raw_conditions={"dsl_version": "1.0", "root_group": {"logical_operator": "ALL_OF", "rules": [rule_true, rule_missing]}},
        attribute_bag=bag,
    )
    assert res.outcome == PolicyOutcome.INDETERMINATE

    # ANY_OF: FALSE + TRUE + MISSING -> PERMIT (short-circuits on TRUE)
    res = ConditionEvaluatorV1.evaluate_policy(
        dsl_version="1.0",
        effect="PERMIT",
        raw_conditions={"dsl_version": "1.0", "root_group": {"logical_operator": "ANY_OF", "rules": [rule_false, rule_true, rule_missing]}},
        attribute_bag=bag,
    )
    assert res.outcome == PolicyOutcome.PERMIT

    # ANY_OF: FALSE + MISSING -> INDETERMINATE
    res = ConditionEvaluatorV1.evaluate_policy(
        dsl_version="1.0",
        effect="PERMIT",
        raw_conditions={"dsl_version": "1.0", "root_group": {"logical_operator": "ANY_OF", "rules": [rule_false, rule_missing]}},
        attribute_bag=bag,
    )
    assert res.outcome == PolicyOutcome.INDETERMINATE

    # NONE_OF: FALSE + FALSE -> TRUE -> PERMIT
    res = ConditionEvaluatorV1.evaluate_policy(
        dsl_version="1.0",
        effect="PERMIT",
        raw_conditions={"dsl_version": "1.0", "root_group": {"logical_operator": "NONE_OF", "rules": [rule_false]}},
        attribute_bag=bag,
    )
    assert res.outcome == PolicyOutcome.PERMIT

    # NONE_OF: TRUE + MISSING -> FALSE -> NOT_APPLICABLE
    res = ConditionEvaluatorV1.evaluate_policy(
        dsl_version="1.0",
        effect="PERMIT",
        raw_conditions={"dsl_version": "1.0", "root_group": {"logical_operator": "NONE_OF", "rules": [rule_true, rule_missing]}},
        attribute_bag=bag,
    )
    assert res.outcome == PolicyOutcome.NOT_APPLICABLE

    # NONE_OF: FALSE + MISSING -> INDETERMINATE
    res = ConditionEvaluatorV1.evaluate_policy(
        dsl_version="1.0",
        effect="PERMIT",
        raw_conditions={"dsl_version": "1.0", "root_group": {"logical_operator": "NONE_OF", "rules": [rule_false, rule_missing]}},
        attribute_bag=bag,
    )
    assert res.outcome == PolicyOutcome.INDETERMINATE


def test_s43_17_29_null_vs_missing_and_obsolete_dsl_version():
    """S43-17 & S43-29: Null DB value vs Missing attribute, and obsolete DSL version yields INDETERMINATE."""
    # Legitimate Null owner_id -> NOT_EQUALS yields True -> PERMIT (not INDETERMINATE)
    res_null_neq = ConditionEvaluatorV1.evaluate_policy(
        dsl_version="1.0",
        effect="PERMIT",
        raw_conditions={
            "dsl_version": "1.0",
            "root_group": {
                "logical_operator": "ALL_OF",
                "rules": [{"attribute_path": "resource.owner_id", "operator": "NOT_EQUALS", "expected_value": str(uuid.uuid4())}],
            },
        },
        attribute_bag={"resource.owner_id": None},
    )
    assert res_null_neq.outcome == PolicyOutcome.PERMIT

    # Legitimate Null org_unit_id -> EQUALS UUID yields False -> NOT_APPLICABLE (not INDETERMINATE)
    res_null_eq = ConditionEvaluatorV1.evaluate_policy(
        dsl_version="1.0",
        effect="PERMIT",
        raw_conditions={
            "dsl_version": "1.0",
            "root_group": {
                "logical_operator": "ALL_OF",
                "rules": [{"attribute_path": "resource.org_unit_id", "operator": "EQUALS", "expected_value": str(uuid.uuid4())}],
            },
        },
        attribute_bag={"resource.org_unit_id": None},
    )
    assert res_null_eq.outcome == PolicyOutcome.NOT_APPLICABLE

    # EXISTS on Null -> False (NOT_APPLICABLE)
    res_exists_null = ConditionEvaluatorV1.evaluate_policy(
        dsl_version="1.0",
        effect="PERMIT",
        raw_conditions={
            "dsl_version": "1.0",
            "root_group": {
                "logical_operator": "ALL_OF",
                "rules": [{"attribute_path": "resource.org_unit_id", "operator": "EXISTS", "expected_value": True}],
            },
        },
        attribute_bag={"resource.org_unit_id": None},
    )
    assert res_exists_null.outcome == PolicyOutcome.NOT_APPLICABLE

    # Missing attribute -> INDETERMINATE
    res_missing = ConditionEvaluatorV1.evaluate_policy(
        dsl_version="1.0",
        effect="PERMIT",
        raw_conditions={
            "dsl_version": "1.0",
            "root_group": {
                "logical_operator": "ALL_OF",
                "rules": [{"attribute_path": "resource.university_id", "operator": "EQUALS", "expected_value": str(uuid.uuid4())}],
            },
        },
        attribute_bag={"resource.university_id": MISSING_ATTRIBUTE},
    )
    assert res_missing.outcome == PolicyOutcome.INDETERMINATE

    # Obsolete DSL version -> INDETERMINATE (S43-29)
    res_obsolete = ConditionEvaluatorV1.evaluate_policy(
        dsl_version="0.9",
        effect="PERMIT",
        raw_conditions={"dsl_version": "1.0", "root_group": {"logical_operator": "ALL_OF", "rules": []}},
        attribute_bag={},
    )
    assert res_obsolete.outcome == PolicyOutcome.INDETERMINATE
    assert res_obsolete.reason_code == "UNSUPPORTED_DSL_VERSION"


def test_s43_21_35_42_proxy_forwarding_traversal_and_limits():
    """S43-21, S43-35, S43-42: Proxy traversal security invariants."""
    trusted = parse_trusted_proxy_networks(["172.16.0.0/12", "127.0.0.1/32"])

    # S43-21: Untrusted peer spoofing X-Forwarded-For -> ignored; direct peer IP returned
    ip = extract_verified_client_ip_strict_proxy("203.0.113.55", "10.10.1.5", trusted, max_hops=5)
    assert str(ip) == "203.0.113.55"

    # Valid trusted proxy chain: right-to-left skips 172.16.0.10 and returns 198.51.100.42
    ip2 = extract_verified_client_ip_strict_proxy("127.0.0.1", "10.0.0.1, 198.51.100.42, 172.16.0.10", trusted, max_hops=5)
    assert str(ip2) == "198.51.100.42"

    # S43-35: Ambiguous forwarding chain (all hops are trusted proxies)
    with pytest.raises(AmbiguousProxyChainException):
        extract_verified_client_ip_strict_proxy("127.0.0.1", "172.16.0.5, 172.16.0.10", trusted, max_hops=5)

    # S43-42: Excessive proxy hops (>5)
    with pytest.raises(ExcessiveProxyHopsException):
        extract_verified_client_ip_strict_proxy(
            "127.0.0.1",
            "198.51.100.1, 198.51.100.2, 198.51.100.3, 198.51.100.4, 172.16.0.2, 172.16.0.3",
            trusted,
            max_hops=5,
        )

    # Empty / malformed headers
    with pytest.raises(EmptyForwardedHeaderException):
        extract_verified_client_ip_strict_proxy("127.0.0.1", "", trusted, max_hops=5)
    with pytest.raises(MalformedForwardedHeaderException):
        extract_verified_client_ip_strict_proxy("127.0.0.1", "not-an-ip, 172.16.0.1", trusted, max_hops=5)


def test_s43_43_unverified_placeholder_cidr_rejected():
    """S43-43: Placeholder network zone evaluates to False; only VERIFIED zones qualify."""
    placeholder_zone = NetworkZone(
        zone_code="CAMPUS_PLACEHOLDER",
        name="Main Campus Placeholder",
        cidr_blocks=["10.10.0.0/16"],
        is_campus=True,
        verification_status="PLACEHOLDER",
    )
    client_ip = ipaddress.ip_address("10.10.5.25")
    is_campus, verified_cidrs, unverified_cidrs = evaluate_network_zones(client_ip, [placeholder_zone])
    assert is_campus is False
    assert verified_cidrs == []
    assert "10.10.0.0/16" in unverified_cidrs

    # Even direct CIDR_MATCHES rule against unverified placeholder CIDR evaluates to False
    res = ConditionEvaluatorV1.evaluate_policy(
        dsl_version="1.0",
        effect="PERMIT",
        raw_conditions={
            "dsl_version": "1.0",
            "root_group": {
                "logical_operator": "ALL_OF",
                "rules": [{"attribute_path": "environment.client_ip", "operator": "CIDR_MATCHES", "expected_value": "10.10.0.0/16"}],
            },
        },
        attribute_bag={"environment.client_ip": "10.10.5.25"},
        verified_campus_cidrs=verified_cidrs,
        unverified_cidrs=unverified_cidrs,
    )
    assert res.outcome == PolicyOutcome.NOT_APPLICABLE

    # Once VERIFIED, evaluates to PERMIT
    placeholder_zone.verification_status = "VERIFIED"
    is_campus_v, verified_v, unverified_v = evaluate_network_zones(client_ip, [placeholder_zone])
    assert is_campus_v is True
    res_v = ConditionEvaluatorV1.evaluate_policy(
        dsl_version="1.0",
        effect="PERMIT",
        raw_conditions={
            "dsl_version": "1.0",
            "root_group": {
                "logical_operator": "ALL_OF",
                "rules": [{"attribute_path": "environment.client_ip", "operator": "CIDR_MATCHES", "expected_value": "10.10.0.0/16"}],
            },
        },
        attribute_bag={"environment.client_ip": "10.10.5.25"},
        verified_campus_cidrs=verified_v,
        unverified_cidrs=unverified_v,
    )
    assert res_v.outcome == PolicyOutcome.PERMIT


def test_s43_10_24_32_37_sanitizer_redaction_role_hash_and_mfa():
    """S43-10, S43-24, S43-32, S43-37: Anti-spoofing, audit redaction, role vector hash, MFA freshness."""
    clean, stripped = PolicyInformationPoint.sanitize_client_metadata(
        {"is_owner": True, "department_id": "fake", "note": "legit"}
    )
    assert "is_owner" not in clean and "department_id" not in clean
    assert set(stripped) == {"is_owner", "department_id"}
    assert clean == {"note": "legit"}

    redacted = redact_audit_evidence({
        "user_scope": "DEPT_CSE",
        "counseling_notes": "Private medical info",
        "aadhaar_number": "1234-5678-9012",
        "nested": {"password": "secret", "is_campus": True},
    })
    assert redacted["user_scope"] == "DEPT_CSE"
    assert redacted["counseling_notes"] == "[REDACTED]"
    assert redacted["aadhaar_number"] == "[REDACTED]"
    assert redacted["nested"]["password"] == "[REDACTED]"
    assert redacted["nested"]["is_campus"] is True

    r1 = uuid.uuid4()
    r2 = uuid.uuid4()
    h1 = compute_role_vector_hash([(r1, 1), (r2, 2)])
    h2 = compute_role_vector_hash([(r2, 2), (r1, 1)])
    h3 = compute_role_vector_hash([(r1, 1), (r2, 3)])
    assert h1 == h2
    assert h1 != h3

    now = datetime(2026, 12, 4, 12, 0, 0, tzinfo=timezone.utc)
    stale_ctx = derive_session_assurance({"amr": ["pwd", "mfa_totp"], "mfa_time": int(now.timestamp()) - 1200}, now_utc=now)
    assert stale_ctx.assurance_level == "AAL2"
    assert stale_ctx.mfa_freshness_seconds == 1200

    # Content hash determinism
    c1 = compute_canonical_content_hash({"b": 2, "a": 1})
    c2 = compute_canonical_content_hash({"a": 1, "b": 2})
    assert c1 == c2


def test_within_window_inline_and_named():
    """Verify WITHIN_WINDOW evaluation for both inline UTC bounds and named temporal window."""
    now = datetime(2026, 12, 4, 12, 0, 0, tzinfo=timezone.utc)

    # Inline window open
    res_in = ConditionEvaluatorV1.evaluate_policy(
        dsl_version="1.0",
        effect="PERMIT",
        raw_conditions={
            "dsl_version": "1.0",
            "root_group": {
                "logical_operator": "ALL_OF",
                "rules": [
                    {
                        "attribute_path": "environment.system_time",
                        "operator": "WITHIN_WINDOW",
                        "expected_value": ["2026-12-04T10:00:00Z", "2026-12-04T14:00:00Z"],
                    }
                ],
            },
        },
        attribute_bag={"environment.system_time": now},
    )
    assert res_in.outcome == PolicyOutcome.PERMIT

    # Inline window expired
    res_out = ConditionEvaluatorV1.evaluate_policy(
        dsl_version="1.0",
        effect="PERMIT",
        raw_conditions={
            "dsl_version": "1.0",
            "root_group": {
                "logical_operator": "ALL_OF",
                "rules": [
                    {
                        "attribute_path": "environment.system_time",
                        "operator": "WITHIN_WINDOW",
                        "expected_value": ["2026-12-04T08:00:00Z", "2026-12-04T11:00:00Z"],
                    }
                ],
            },
        },
        attribute_bag={"environment.system_time": now},
    )
    assert res_out.outcome == PolicyOutcome.NOT_APPLICABLE

    # Named window open vs missing
    res_named = ConditionEvaluatorV1.evaluate_policy(
        dsl_version="1.0",
        effect="PERMIT",
        raw_conditions={
            "dsl_version": "1.0",
            "root_group": {
                "logical_operator": "ALL_OF",
                "rules": [
                    {
                        "attribute_path": "environment.system_time",
                        "operator": "WITHIN_WINDOW",
                        "expected_value": "MARKS_SUBMISSION",
                    }
                ],
            },
        },
        attribute_bag={"environment.system_time": now},
        temporal_windows={"MARKS_SUBMISSION": True},
    )
    assert res_named.outcome == PolicyOutcome.PERMIT

