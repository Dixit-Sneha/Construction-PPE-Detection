from __future__ import annotations

import ipaddress
import socket
from pathlib import Path
from urllib.parse import urlparse

from app.core.config import settings
from app.core.crypto import format_rtsp_display_uri

ALLOWED_CAMERA_VIDEO_EXTENSIONS = {".mp4", ".avi", ".mov", ".mkv", ".webm"}

# Cloud metadata & sensitive link-local IPs that are NEVER allowed regardless of private-LAN flags
ALWAYS_BLOCKED_NETWORKS = (
    ipaddress.ip_network("169.254.0.0/16"),   # AWS/GCP/Azure IMDS & link-local IPv4
    ipaddress.ip_network("fe80::/10"),        # link-local IPv6
    ipaddress.ip_network("0.0.0.0/8"),        # unspecified IPv4
    ipaddress.ip_network("224.0.0.0/4"),      # multicast
    ipaddress.ip_network("ff00::/8"),         # IPv6 multicast
)

PRIVATE_AND_LOOPBACK_NETWORKS = (
    ipaddress.ip_network("127.0.0.0/8"),
    ipaddress.ip_network("::1/128"),
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.168.0.0/16"),
    ipaddress.ip_network("fc00::/7"),         # IPv6 ULA
)


def redact_uri(uri: str) -> str:
    """Mask userinfo credentials in RTSP/HTTP URLs before logging or returning to clients."""
    return format_rtsp_display_uri(uri, has_credentials=False)


def _is_ip_blocked(ip_str: str, host_allowed_explicitly: bool) -> str | None:
    ip = ipaddress.ip_address(ip_str)
    for net in ALWAYS_BLOCKED_NETWORKS:
        if ip in net:
            return f"IP address {ip} falls in a forbidden link-local/metadata/multicast range."
    if not settings.ALLOW_PRIVATE_RTSP_HOSTS and not host_allowed_explicitly:
        for net in PRIVATE_AND_LOOPBACK_NETWORKS:
            if ip in net:
                return (
                    f"Private or loopback RTSP target ({ip}) is blocked by SSRF policy."
                )
    return None


def resolve_rtsp_endpoints(uri: str) -> list[tuple[str, int]]:
    """Validate RTSP/RTSPS URL and return verified ``(ip, port)`` endpoints to guard against DNS rebinding."""
    cleaned = uri.strip()
    if any(ch in cleaned for ch in ("\r", "\n", "\x00")):
        raise ValueError("RTSP source_uri contains invalid control characters.")

    parsed = urlparse(cleaned)
    if parsed.scheme.lower() not in ("rtsp", "rtsps"):
        raise ValueError("RTSP source_uri must use the rtsp:// or rtsps:// scheme.")
    if not parsed.hostname:
        raise ValueError("RTSP source_uri must include a valid hostname or IP.")
    if parsed.fragment:
        raise ValueError("RTSP source_uri must not contain fragments.")
    try:
        port = parsed.port or 554
    except ValueError as exc:
        raise ValueError("RTSP source_uri contains an invalid port number.") from exc
    if not (1 <= port <= 65535):
        raise ValueError("RTSP port must be between 1 and 65535.")

    hostname = parsed.hostname.lower()
    host_allowed = hostname in settings.allowed_rtsp_hosts_set

    # Direct IP literal check
    try:
        err = _is_ip_blocked(hostname, host_allowed)
        if err:
            raise ValueError(err)
        ipaddress.ip_address(hostname)
        return [(hostname, port)]
    except ValueError as exc:
        if "blocked" in str(exc) or "forbidden" in str(exc):
            raise

    # Hostname checks (block localhost aliases unless explicitly allowed)
    if hostname in ("localhost", "localhost.localdomain") and not (
        settings.ALLOW_PRIVATE_RTSP_HOSTS or host_allowed
    ):
        raise ValueError("Loopback RTSP hostname is blocked by SSRF policy.")

    resolved: list[tuple[str, int]] = []
    try:
        infos = socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
        for info in infos:
            resolved_ip = info[4][0].split("%")[0]
            err = _is_ip_blocked(resolved_ip, host_allowed)
            if err:
                raise ValueError(err)
            pair = (resolved_ip, port)
            if pair not in resolved:
                resolved.append(pair)
    except socket.gaierror as exc:
        if not host_allowed:
            raise ValueError(f"Could not resolve RTSP hostname {hostname!r}.") from exc

    return resolved


def validate_rtsp_url(uri: str) -> str:
    """Validate RTSP/RTSPS camera URI and block SSRF targets."""
    resolve_rtsp_endpoints(uri)
    return uri.strip()


def validate_media_file_path(uri: str) -> str:
    """Confine file camera sources strictly inside configured ALLOWED_MEDIA_DIRS."""
    raw = uri.strip()
    if not raw or "\x00" in raw or "\r" in raw or "\n" in raw:
        raise ValueError("Invalid media file path.")

    candidate = Path(raw).resolve()
    allowed_roots = [Path(d).resolve() for d in settings.allowed_media_dirs_list]
    if not any(candidate.is_relative_to(root) for root in allowed_roots):
        raise ValueError(
            "File source_uri must reside within an allowed media directory "
            f"({', '.join(settings.allowed_media_dirs_list)})."
        )
    if candidate.suffix.lower() not in ALLOWED_CAMERA_VIDEO_EXTENSIONS:
        raise ValueError(
            f"Unsupported media file format. Allowed: {', '.join(sorted(ALLOWED_CAMERA_VIDEO_EXTENSIONS))}."
        )
    if not candidate.is_file():
        raise ValueError("Media file does not exist.")
    return raw


def validate_camera_source(source_type: str, source_uri: str) -> str:
    """Validate camera source_uri according to source_type to prevent SSRF & path traversal."""
    normalized_type = source_type.strip().lower()
    if normalized_type not in settings.supported_source_types_set:
        raise ValueError(f"Camera source_type {source_type!r} is disabled by server configuration.")
    if normalized_type == "webcam":
        raw = source_uri.strip()
        if not raw.isdigit() or not (0 <= int(raw) <= 16):
            raise ValueError("Webcam source_uri must be an integer device index between 0 and 16.")
        return raw
    if normalized_type == "rtsp":
        return validate_rtsp_url(source_uri)
    if normalized_type == "file":
        return validate_media_file_path(source_uri)
    raise ValueError(f"Unsupported camera source_type: {source_type!r}")
