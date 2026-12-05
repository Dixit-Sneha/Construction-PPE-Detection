from __future__ import annotations

from collections import Counter, defaultdict

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_camera_manager, get_detector
from app.camera.manager import CameraManager
from app.core.config import settings
from app.core.security import filter_accessible_cameras, require_roles
from app.db.models import Camera, Violation
from app.db.session import get_db

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("/summary")
async def analytics_summary(
    request: Request,
    camera_id: int | None = Query(None),
    db: AsyncSession = Depends(get_db),
    user: dict = Depends(require_roles("admin", "supervisor", "viewer")),
):
    all_cameras = list((await db.execute(select(Camera))).scalars().all())
    cameras = filter_accessible_cameras(user, all_cameras)
    allowed_ids = (
        None
        if (not settings.AUTH_ENABLED or user.get("role") == "admin")
        else {c.id for c in cameras}
    )
    if allowed_ids is not None and camera_id is not None and camera_id not in allowed_ids:
        raise HTTPException(status_code=403, detail="Access to this camera is not permitted")

    q = select(Violation)
    if allowed_ids is not None:
        q = q.where(Violation.camera_id.in_(allowed_ids)) if allowed_ids else q.where(False)
    if camera_id is not None:
        q = q.where(Violation.camera_id == camera_id)
    violations = list((await db.execute(q)).scalars().all())
    cam_map = {c.id: c.name for c in cameras}

    total = len(violations)
    resolved = sum(1 for v in violations if v.resolved_at is not None)
    open_count = total - resolved
    avg_conf = round(sum(v.confidence for v in violations) / total, 4) if total else 0.0

    by_type = dict(Counter(v.violation_type for v in violations))
    by_severity = dict(Counter(getattr(v, "severity", "HIGH") or "HIGH" for v in violations))
    by_camera = dict(
        Counter(
            (cam_map.get(v.camera_id, f"Camera #{v.camera_id}") if v.camera_id is not None else "Unattributed")
            for v in violations
        )
    )

    manager: CameraManager = get_camera_manager(request)
    detector = get_detector(request)

    active_rates = [
        entry.latest_counts.get("compliance_rate")
        for cid, entry in manager._entries.items()
        if manager.is_running(cid)
        and (camera_id is None or cid == camera_id)
        and entry.latest_counts.get("compliance_rate") is not None
        and (allowed_ids is None or cid in allowed_ids)
    ]
    live_compliance = round(sum(active_rates) / len(active_rates), 1) if active_rates else 100.0

    cameras_by_status: dict[str, int] = Counter()
    camera_summaries: list[dict] = []
    for c in cameras:
        running = bool(manager.is_running(c.id))
        live = (
            manager.get_camera_status(c.id)
            if hasattr(manager, "get_camera_status")
            else {}
        )
        status = (
            live.get("operational_status")
            if isinstance(live, dict) and live.get("operational_status")
            else ("online" if running else getattr(c, "operational_status", "configured") or "configured")
        )
        if running and status in ("configured", "stopped"):
            status = "online"
        cameras_by_status[status] += 1

        cam_v = [v for v in violations if v.camera_id == c.id]
        cam_open = sum(1 for v in cam_v if v.resolved_at is None)
        live_counts = live.get("latest_counts", {}) if (running and isinstance(live, dict)) else {}
        camera_summaries.append(
            {
                "camera_id": c.id,
                "name": c.name,
                "location": getattr(c, "location", None),
                "source_type": c.source_type,
                "is_demo": bool(getattr(c, "is_demo", False)),
                "is_running": running,
                "operational_status": status,
                "total_violations": len(cam_v),
                "open_violations": cam_open,
                "live_compliance_rate": live_counts.get("compliance_rate"),
            }
        )

    cameras_active = sum(
        1
        for cid in manager._entries
        if manager.is_running(cid) and (allowed_ids is None or cid in allowed_ids)
    )

    return {
        "total_violations": total,
        "open_violations": open_count,
        "resolved_violations": resolved,
        "resolution_rate": round((resolved / total) * 100.0, 1) if total else 100.0,
        "avg_confidence": avg_conf,
        "by_type": by_type,
        "by_severity": by_severity,
        "by_camera": by_camera,
        "live_compliance_rate": live_compliance,
        "cameras_total": len(cameras),
        "cameras_active": cameras_active,
        "cameras_online": cameras_by_status.get("online", 0),
        "cameras_offline": cameras_by_status.get("offline", 0) + cameras_by_status.get("error", 0),
        "cameras_by_status": dict(cameras_by_status),
        "camera_summaries": camera_summaries,
        "telemetry": {
            "backend": getattr(detector, "backend_used", "pytorch"),
            "avg_inference_ms": round(float(getattr(detector, "avg_inference_ms", 0.0) or 0.0), 2),
            "estimated_fps": getattr(detector, "estimated_fps", 0.0),
            "total_inferences": getattr(detector, "total_inferences", 0),
        },
    }


@router.get("/timeseries")
async def analytics_timeseries(
    bucket: str = Query("hour", pattern="^(hour|day)$"),
    camera_id: int | None = Query(None),
    db: AsyncSession = Depends(get_db),
    user: dict = Depends(require_roles("admin", "supervisor", "viewer")),
):
    all_cameras = list((await db.execute(select(Camera))).scalars().all())
    cameras = filter_accessible_cameras(user, all_cameras)
    allowed_ids = (
        None
        if (not settings.AUTH_ENABLED or user.get("role") == "admin")
        else {c.id for c in cameras}
    )
    if allowed_ids is not None and camera_id is not None and camera_id not in allowed_ids:
        raise HTTPException(status_code=403, detail="Access to this camera is not permitted")

    q = select(Violation).order_by(Violation.timestamp.asc())
    if allowed_ids is not None:
        q = q.where(Violation.camera_id.in_(allowed_ids)) if allowed_ids else q.where(False)
    if camera_id is not None:
        q = q.where(Violation.camera_id == camera_id)
    violations = list((await db.execute(q)).scalars().all())

    fmt = "%Y-%m-%d %H:00" if bucket == "hour" else "%Y-%m-%d"
    buckets: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))

    for v in violations:
        if v.timestamp is None:
            continue
        key = v.timestamp.strftime(fmt)
        buckets[key]["total"] += 1
        buckets[key][v.violation_type] += 1

    series = [
        {
            "bucket": k,
            "total": counts["total"],
            "breakdown": {t: c for t, c in counts.items() if t != "total"},
        }
        for k, counts in sorted(buckets.items())
    ]
    return {"bucket": bucket, "series": series}
