from __future__ import annotations

from collections import Counter
from datetime import UTC, datetime

from fpdf import FPDF
from fpdf.enums import XPos, YPos

from app.db.models import Violation


def _safe_text(value: str) -> str:
    return value.encode("latin-1", "replace").decode("latin-1")


def generate_audit_pdf(violations: list[Violation], camera_names: dict[int, str] | None = None) -> bytes:
    """Generate a structured Construction Site PPE Safety Compliance Audit PDF."""
    camera_names = camera_names or {}
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()

    # Header banner
    pdf.set_fill_color(15, 23, 42)
    pdf.rect(0, 0, 210, 32, "F")
    pdf.set_text_color(248, 250, 252)
    pdf.set_font("Helvetica", "B", 16)
    pdf.set_xy(14, 8)
    pdf.cell(0, 8, "Construction Site Safety & PPE Compliance Audit Report")
    pdf.set_font("Helvetica", "", 9)
    pdf.set_xy(14, 18)
    generated_at = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
    pdf.cell(0, 6, f"Generated: {generated_at}  |  SiteGuard - PPE Compliance & Spatial Safety")

    pdf.set_text_color(15, 23, 42)
    pdf.set_y(40)

    total = len(violations)
    resolved = sum(1 for v in violations if v.resolved_at is not None)
    open_count = total - resolved
    by_type = Counter(v.violation_type for v in violations)
    by_severity = Counter(getattr(v, "severity", "HIGH") for v in violations)

    # Executive Summary
    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 8, "1. Executive Summary", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_font("Helvetica", "", 10)
    summary_rows = [
        f"Total Recorded Incidents: {total}",
        f"Open Incidents: {open_count}   |   Resolved Incidents: {resolved}",
        "By Severity: " + (", ".join(f"{k}: {c}" for k, c in by_severity.items()) or "None"),
        "By Category: " + (", ".join(f"{k}: {c}" for k, c in by_type.items()) or "None"),
    ]
    for line in summary_rows:
        pdf.cell(0, 6, _safe_text(line), new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    pdf.ln(5)
    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 8, "2. Incident Log (Latest 100 Entries)", new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    # Table Header
    col_widths = [12, 34, 28, 18, 36, 20, 16, 22]
    headers = ["ID", "Timestamp", "Camera", "Worker", "Violation Type", "Severity", "Conf", "Status"]
    pdf.set_fill_color(30, 41, 59)
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Helvetica", "B", 8)
    for w, h in zip(col_widths, headers, strict=True):
        pdf.cell(w, 7, h, border=1, fill=True)
    pdf.ln()

    pdf.set_text_color(15, 23, 42)
    pdf.set_font("Helvetica", "", 8)
    for v in violations[:100]:
        cam_label = (
            camera_names.get(v.camera_id, f"Cam #{v.camera_id}")
            if v.camera_id is not None
            else "Unattributed"
        )[:15]
        ts = v.timestamp.strftime("%Y-%m-%d %H:%M") if v.timestamp else "-"
        worker = f"#{v.track_id}" if v.track_id is not None else "-"
        status_str = "Resolved" if v.resolved_at else "Open"
        sev = getattr(v, "severity", "HIGH")
        row = [
            str(v.id),
            ts,
            cam_label,
            worker,
            v.violation_type[:20],
            sev,
            f"{v.confidence * 100:.0f}%",
            status_str,
        ]
        for w, val in zip(col_widths, row, strict=True):
            pdf.cell(w, 6, _safe_text(val), border=1)
        pdf.ln()

    return bytes(pdf.output())
