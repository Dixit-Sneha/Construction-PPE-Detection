from __future__ import annotations

import logging
from typing import Any

from app.core.logging import get_logger

_audit_logger = get_logger("siteguard.security")
_audit_logger.setLevel(logging.INFO)


def log_security_event(
    event_type: str,
    *,
    actor: str = "anonymous",
    role: str = "none",
    client_ip: str = "unknown",
    resource: str | None = None,
    outcome: str = "info",
    detail: str | None = None,
) -> None:
    """
    Emit a structured security audit log entry.
    Never pass passwords, JWT tokens, signing secrets, or raw RTSP credentials here.
    """
    fields: dict[str, Any] = {
        "event": event_type,
        "actor": actor,
        "role": role,
        "ip": client_ip,
        "outcome": outcome,
    }
    if resource:
        fields["resource"] = resource
    if detail:
        fields["detail"] = detail

    msg = " ".join(f"{k}={v!r}" for k, v in fields.items())
    if outcome in ("denied", "blocked", "failure"):
        _audit_logger.warning("SECURITY_AUDIT %s", msg)
    else:
        _audit_logger.info("SECURITY_AUDIT %s", msg)
