from __future__ import annotations

import os
from email import encoders
from email.mime.base import MIMEBase
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

import aiosmtplib

from app.alerts.base import AlertHandler
from app.core.config import settings
from app.core.logging import get_logger
from app.core.violation_checker import ViolationEvent

logger = get_logger(__name__)


def _resolve_frame_file(frame_path: str | None) -> str | None:
    if not frame_path:
        return None
    if os.path.exists(frame_path):
        return frame_path
    candidate = os.path.join(settings.FRAMES_DIR, frame_path)
    return candidate if os.path.exists(candidate) else None


class EmailHandler(AlertHandler):
    handler_type = "email"

    async def send(self, violation: ViolationEvent) -> bool:
        if not settings.SENDER_EMAIL or not settings.EMAIL_PASSWORD:
            logger.warning("Email not configured, skipping alert")
            return False

        message = MIMEMultipart()
        message["From"] = settings.SENDER_EMAIL
        message["To"] = settings.RECEIVER_EMAIL
        message["Subject"] = (
            f"[{violation.severity}] {violation.violation_type} on Camera {violation.camera_id}"
        )

        worker_line = (
            f"Worker ID: #{violation.track_id}\n" if violation.track_id is not None else ""
        )
        details_line = f"Details: {violation.details}\n" if violation.details else ""
        body = (
            f"A safety violation was detected on Camera {violation.camera_id}.\n"
            f"Violation type: {violation.violation_type} (Severity: {violation.severity})\n"
            f"{worker_line}"
            f"{details_line}"
            f"Confidence: {violation.confidence:.0%}\n"
            "Please review the attached frame."
        )
        message.attach(MIMEText(body, "plain"))

        resolved_path = _resolve_frame_file(violation.frame_path)
        if resolved_path:
            with open(resolved_path, "rb") as f:
                part = MIMEBase("application", "octet-stream")
                part.set_payload(f.read())
                encoders.encode_base64(part)
                part.add_header(
                    "Content-Disposition",
                    f"attachment; filename={os.path.basename(resolved_path)}",
                )
                message.attach(part)

        try:
            await aiosmtplib.send(
                message,
                hostname=settings.SMTP_HOST,
                port=settings.SMTP_PORT,
                username=settings.SENDER_EMAIL,
                password=settings.EMAIL_PASSWORD,
                start_tls=True,
            )
            logger.info(
                "Email alert sent for camera %d (%s)",
                violation.camera_id,
                violation.violation_type,
            )
            return True
        except Exception as exc:
            logger.error("Failed to send email alert: %s", exc)
            return False
