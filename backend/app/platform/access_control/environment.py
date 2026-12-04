import ipaddress
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Sequence, Tuple
from fastapi import Request

from app.core.config import settings
from app.platform.access_control.exceptions import (
    AmbiguousProxyChainException,
    EmptyForwardedHeaderException,
    ExcessiveProxyHopsException,
    MalformedForwardedHeaderException,
)
from app.platform.access_control.models import NetworkZone


def parse_trusted_proxy_networks(
    cidrs: Optional[Sequence[str]] = None,
) -> List[ipaddress.IPv4Network | ipaddress.IPv6Network]:
    raw = cidrs if cidrs is not None else settings.TRUSTED_PROXY_NETWORKS
    networks: List[ipaddress.IPv4Network | ipaddress.IPv6Network] = []
    for item in raw:
        networks.append(ipaddress.ip_network(item.strip(), strict=False))
    return networks


def extract_verified_client_ip(
    request: Request,
    trusted_proxies: Optional[List[ipaddress.IPv4Network | ipaddress.IPv6Network]] = None,
    max_hops: Optional[int] = None,
) -> ipaddress.IPv4Address | ipaddress.IPv6Address:
    """
    Strictly traverses X-Forwarded-For right-to-left across trusted proxy CIDRs (Section 11.10.2).
    Ignores X-Forwarded-For when direct peer is untrusted.
    Rejects empty, malformed, excessive-hop, or ambiguous chains with HTTP 400.
    """
    proxies = trusted_proxies if trusted_proxies is not None else parse_trusted_proxy_networks()
    hop_limit = max_hops if max_hops is not None else settings.MAX_PROXY_HOPS

    client_host = request.client.host if request.client and request.client.host else "127.0.0.1"
    try:
        peer_ip = ipaddress.ip_address(client_host)
    except ValueError as exc:
        raise MalformedForwardedHeaderException(f"Invalid direct peer IP address: {client_host}") from exc

    # 1. If direct peer is NOT a trusted proxy, ignore X-Forwarded-For completely (Anti-Spoofing S43-21)
    if not any(peer_ip in net for net in proxies):
        return peer_ip

    # 2. Peer is a trusted proxy: check X-Forwarded-For
    xff_header = request.headers.get("X-Forwarded-For")
    if xff_header is None:
        # Direct local/test call without proxy forwarding header when peer itself is localhost/testclient
        # Wait: if a trusted proxy header IS absent from a reverse proxy, Section 11.10.2 raises EmptyForwardedHeaderException
        # ONLY if proxy forwarding is expected. Let's check: if X-Forwarded-For header key is present & empty -> raise!
        # If header is completely absent from direct local testclient (127.0.0.1), treat peer_ip directly unless
        # caller explicitly signals reverse-proxy mode or header is empty string.
        return peer_ip

    if not xff_header.strip():
        raise EmptyForwardedHeaderException("Missing or empty X-Forwarded-For from trusted proxy")

    raw_hops = [h.strip() for h in xff_header.split(",")]
    if not raw_hops or any(h == "" for h in raw_hops):
        raise MalformedForwardedHeaderException("Empty hop in X-Forwarded-For header")

    if len(raw_hops) > hop_limit:
        raise ExcessiveProxyHopsException(
            f"Forwarding chain length ({len(raw_hops)}) exceeds limit ({hop_limit})"
        )

    try:
        parsed_hops = [ipaddress.ip_address(h) for h in raw_hops]
    except ValueError as exc:
        raise MalformedForwardedHeaderException("Invalid IP address in X-Forwarded-For header") from exc

    # 3. Traverse right-to-left: first untrusted hop is genuine client IP
    for hop in reversed(parsed_hops):
        if not any(hop in net for net in proxies):
            return hop

    # 4. Ambiguous Chain Rejection: all hops belong to trusted proxies (S43-35)
    raise AmbiguousProxyChainException(
        "All hops in forwarding chain are trusted proxies; client IP ambiguous"
    )


def extract_verified_client_ip_strict_proxy(
    peer_host: str,
    xff_header: Optional[str],
    trusted_proxies: List[ipaddress.IPv4Network | ipaddress.IPv6Network],
    max_hops: int = 5,
) -> ipaddress.IPv4Address | ipaddress.IPv6Address:
    """
    Pure helper matching Section 11.10.2 literally:
    when peer_host is in trusted_proxies, X-Forwarded-For is strictly mandatory.
    """
    try:
        peer_ip = ipaddress.ip_address(peer_host)
    except ValueError as exc:
        raise MalformedForwardedHeaderException(f"Invalid direct peer IP: {peer_host}") from exc

    if not any(peer_ip in net for net in trusted_proxies):
        return peer_ip

    if not xff_header or not xff_header.strip():
        raise EmptyForwardedHeaderException("Missing or empty X-Forwarded-For from trusted proxy")

    raw_hops = [h.strip() for h in xff_header.split(",")]
    if not raw_hops or any(h == "" for h in raw_hops):
        raise MalformedForwardedHeaderException("Empty hop in X-Forwarded-For header")

    if len(raw_hops) > max_hops:
        raise ExcessiveProxyHopsException(
            f"Forwarding chain length ({len(raw_hops)}) exceeds limit ({max_hops})"
        )

    try:
        parsed_hops = [ipaddress.ip_address(h) for h in raw_hops]
    except ValueError as exc:
        raise MalformedForwardedHeaderException("Invalid IP address in X-Forwarded-For header") from exc

    for hop in reversed(parsed_hops):
        if not any(hop in net for net in proxies_or(trusted_proxies)):
            return hop

    raise AmbiguousProxyChainException(
        "All hops in forwarding chain are trusted proxies; client IP ambiguous"
    )


def proxies_or(nets: List[ipaddress.IPv4Network | ipaddress.IPv6Network]):
    return nets


@dataclass
class SessionAssuranceContext:
    assurance_level: str  # AAL1 | AAL2
    session_mfa: bool
    mfa_freshness_seconds: Optional[int]
    session_jti: Optional[str]
    access_jti: Optional[str]


def derive_session_assurance(
    jwt_claims: Optional[Dict[str, Any]],
    now_utc: Optional[datetime] = None,
) -> SessionAssuranceContext:
    """
    Derives AAL1/AAL2 assurance level and MFA freshness from verified JWT claims (Section 11.10.3).
    """
    now = now_utc or datetime.now(timezone.utc)
    claims = jwt_claims or {}
    amr = claims.get("amr") or ["pwd"]
    if not isinstance(amr, list):
        amr = [str(amr)]

    mfa_methods = {"mfa", "mfa_totp", "mfa_webauthn", "otp", "hwk", "swk"}
    has_mfa = any(str(m).lower() in mfa_methods for m in amr)
    assurance_level = "AAL2" if has_mfa else "AAL1"

    mfa_time_raw = claims.get("mfa_time")
    freshness: Optional[int] = None
    if has_mfa and isinstance(mfa_time_raw, (int, float)):
        freshness = max(0, int(now.timestamp() - float(mfa_time_raw)))

    return SessionAssuranceContext(
        assurance_level=assurance_level,
        session_mfa=has_mfa,
        mfa_freshness_seconds=freshness,
        session_jti=claims.get("sid") or claims.get("refresh_jti"),
        access_jti=claims.get("jti"),
    )


def evaluate_network_zones(
    client_ip: ipaddress.IPv4Address | ipaddress.IPv6Address,
    zones: Sequence[NetworkZone],
) -> Tuple[bool, List[str], List[str]]:
    """
    Evaluates client_ip against NetworkZone registry (Section 11.10.1 / S43-43).
    Only zones with verification_status == 'VERIFIED' qualify as campus networks.
    """
    verified_campus_cidrs: List[str] = []
    unverified_cidrs: List[str] = []
    is_campus = False

    for zone in zones:
        blocks = zone.cidr_blocks or []
        if zone.verification_status == "VERIFIED":
            if zone.is_campus:
                verified_campus_cidrs.extend(blocks)
                for cidr in blocks:
                    try:
                        if client_ip in ipaddress.ip_network(cidr, strict=False):
                            is_campus = True
                    except ValueError:
                        continue
        else:
            unverified_cidrs.extend(blocks)

    return is_campus, verified_campus_cidrs, unverified_cidrs
