from __future__ import annotations

import csv
import io
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response, StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.rate_limit import rate_limit
from app.core.report_generator import generate_audit_pdf
from app.core.security import check_camera_access, filter_accessible_cameras, require_roles
from app.db.models import Camera, Violation
from app.db.session import get_db
from app.schemas.violation import (
    ViolationListResponse,
    ViolationResolveRequest,
    ViolationResponse,
)

router = APIRouter(prefix="/violations", tags=["violations"])


def _normalize_frame_url(frame_path: str | None) -> str | None:
    if not frame_path:
        return None
    rel = frame_path.replace("\\", "/").lstrip("/")
    frames_dir = settings.FRAMES_DIR.replace("\\", "/").strip("./")
    if frames_dir and rel.startswith(f"{frames_dir}/"):
        rel = rel[len(frames_dir) + 1 :]
    return f"/frames/{rel}"


def _to_response(v: Violation) -> ViolationResponse:
    return ViolationResponse(
        id=v.id,
        camera_id=v.camera_id,
        violation_type=v.violation_type,
        severity=getattr(v, "severity", "HIGH") or "HIGH",
        confidence=v.confidence,
        timestamp=v.timestamp,
        frame_path=v.frame_path,
        track_id=v.track_id,
        details=getattr(v, "details", None),
        resolved_at=v.resolved_at,
        resolved_by=getattr(v, "resolved_by", None),
        resolution_note=getattr(v, "resolution_note", None),
        frame_url=_normalize_frame_url(v.frame_path),
    )


async def _accessible_camera_ids(db: AsyncSession, user: dict) -> set[int] | None:
    if not settings.AUTH_ENABLED or user.get("role") == "admin":
        return None
    cams = list((await db.execute(select(Camera))).scalars().all())
    return {c.id for c in filter_accessible_cameras(user, cams)}


@router.get("", response_model=ViolationListResponse)
async def list_violations(
    camera_id: int | None = Query(None),
    violation_type: str | None = Query(None),
    severity: str | None = Query(None),
    resolved: bool | None = Query(None),
    from_dt: datetime | None = Query(None, alias="from"),
    to_dt: datetime | None = Query(None, alias="to"),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    user: dict = Depends(require_roles("admin", "supervisor", "viewer")),
):
    allowed_ids = await _accessible_camera_ids(db, user)
    if allowed_ids is not None and camera_id is not None and camera_id not in allowed_ids:
        raise HTTPException(status_code=403, detail="Access to this camera is not permitted")

    q = select(Violation).order_by(Violation.timestamp.desc())
    if allowed_ids is not None:
        q = q.where(Violation.camera_id.in_(allowed_ids)) if allowed_ids else q.where(False)
    if camera_id is not None:
        q = q.where(Violation.camera_id == camera_id)
    if violation_type is not None:
        q = q.where(Violation.violation_type == violation_type)
    if severity is not None:
        q = q.where(Violation.severity == severity)
    if resolved is True:
        q = q.where(Violation.resolved_at.is_not(None))
    elif resolved is False:
        q = q.where(Violation.resolved_at.is_(None))
    if from_dt is not None:
        q = q.where(Violation.timestamp >= from_dt)
    if to_dt is not None:
        q = q.where(Violation.timestamp <= to_dt)

    count_q = select(func.count()).select_from(q.subquery())
    total = (await db.execute(count_q)).scalar_one()

    q = q.offset((page - 1) * page_size).limit(page_size)
    items = (await db.execute(q)).scalars().all()

    return ViolationListResponse(
        total=total,
        page=page,
        page_size=page_size,
        items=[_to_response(v) for v in items],
    )


@router.get("/export")
async def export_violations(
    camera_id: int | None = Query(None),
    db: AsyncSession = Depends(get_db),
    user: dict = Depends(require_roles("admin", "supervisor", "viewer")),
):
    allowed_ids = await _accessible_camera_ids(db, user)
    if allowed_ids is not None and camera_id is not None and camera_id not in allowed_ids:
        raise HTTPException(status_code=403, detail="Access to this camera is not permitted")

    q = select(Violation).order_by(Violation.timestamp.desc())
    if allowed_ids is not None:
        q = q.where(Violation.camera_id.in_(allowed_ids)) if allowed_ids else q.where(False)
    if camera_id is not None:
        q = q.where(Violation.camera_id == camera_id)
    violations = (await db.execute(q)).scalars().all()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
            "id",
            "camera_id",
            "track_id",
            "violation_type",
            "severity",
            "confidence",
            "timestamp",
            "resolved_at",
            "resolved_by",
            "frame_path",
        ]
    )
    for v in violations:
        writer.writerow(
            [
                v.id,
                v.camera_id,
                v.track_id,
                v.violation_type,
                getattr(v, "severity", "HIGH"),
                v.confidence,
                v.timestamp,
                v.resolved_at,
                getattr(v, "resolved_by", None),
                v.frame_path,
            ]
        )

    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=violations.csv"},
    )


@router.get("/report/pdf")
async def export_violations_pdf(
    camera_id: int | None = Query(None),
    db: AsyncSession = Depends(get_db),
    user: dict = Depends(require_roles("admin", "supervisor", "viewer")),
    _: None = Depends(rate_limit("pdf_report", 15, 60)),
):
    allowed_ids = await _accessible_camera_ids(db, user)
    if allowed_ids is not None and camera_id is not None and camera_id not in allowed_ids:
        raise HTTPException(status_code=403, detail="Access to this camera is not permitted")

    q = select(Violation).order_by(Violation.timestamp.desc())
    if allowed_ids is not None:
        q = q.where(Violation.camera_id.in_(allowed_ids)) if allowed_ids else q.where(False)
    if camera_id is not None:
        q = q.where(Violation.camera_id == camera_id)
    violations = (await db.execute(q)).scalars().all()
    cameras = (await db.execute(select(Camera))).scalars().all()
    camera_names = {c.id: c.name for c in cameras}

    pdf_bytes = generate_audit_pdf(list(violations), camera_names)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": "attachment; filename=ppe_safety_audit_report.pdf"},
    )


@router.patch("/{violation_id}/resolve", response_model=ViolationResponse)
async def resolve_violation(
    violation_id: int,
    body: ViolationResolveRequest,
    db: AsyncSession = Depends(get_db),
    user: dict = Depends(require_roles("admin", "supervisor")),
):
    v = await db.get(Violation, violation_id)
    if v is None:
        raise HTTPException(status_code=404, detail="Violation not found")
    cam = await db.get(Camera, v.camera_id) if v.camera_id is not None else None
    if cam is not None:
        check_camera_access(user, cam)

    v.resolved_at = datetime.now(UTC).replace(tzinfo=None)
    # Attribute resolution to the authenticated principal when auth is enabled
    v.resolved_by = (
        str(user.get("sub"))
        if user.get("authenticated")
        else (body.resolved_by or "Safety Officer")
    )
    v.resolution_note = body.resolution_note
    await db.commit()
    await db.refresh(v)
    return _to_response(v)


@router.get("/{violation_id}", response_model=ViolationResponse)
async def get_violation(
    violation_id: int,
    db: AsyncSession = Depends(get_db),
    user: dict = Depends(require_roles("admin", "supervisor", "viewer")),
):
    v = await db.get(Violation, violation_id)
    if v is None:
        raise HTTPException(status_code=404, detail="Violation not found")
    cam = await db.get(Camera, v.camera_id) if v.camera_id is not None else None
    if cam is not None:
        check_camera_access(user, cam)
    return _to_response(v)
