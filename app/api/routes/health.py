from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from fastapi.responses import PlainTextResponse

from app.api.deps import get_camera_manager
from app.camera.manager import CameraManager
from app.core.config import settings
from app.core.security import require_roles

router = APIRouter(tags=["health"])


@router.get("/health")
async def health(request: Request):
    """Minimal liveness/readiness endpoint; exposes no internal paths or secrets."""
    try:
        manager: CameraManager = get_camera_manager(request)
        active = sum(1 for cid in manager._entries if manager.is_running(cid))
        detector = getattr(request.app.state, "detector", None)
        model_loaded = detector is not None
        backend = getattr(detector, "backend_used", "pytorch") if detector else "unknown"
        est_fps = getattr(detector, "estimated_fps", 0.0) if detector else 0.0
    except Exception:
        active = 0
        model_loaded = False
        backend = "unknown"
        est_fps = 0.0

    return {
        "status": "ok",
        "model_loaded": model_loaded,
        "cameras_active": active,
        "backend": backend,
        "estimated_fps": est_fps,
        "auth_enabled": settings.AUTH_ENABLED,
    }


@router.get("/metrics")
async def metrics(
    request: Request,
    _user: dict = Depends(require_roles("admin", "supervisor", "viewer")),
):
    try:
        manager: CameraManager = get_camera_manager(request)
        counts_by_camera = {
            str(cid): entry.latest_counts
            for cid, entry in manager._entries.items()
            if manager.is_running(cid)
        }
    except Exception:
        counts_by_camera = {}

    return {
        "cameras": counts_by_camera,
    }


@router.get("/system/telemetry")
async def system_telemetry(
    request: Request,
    _user: dict = Depends(require_roles("admin", "supervisor")),
):
    detector = getattr(request.app.state, "detector", None)
    pose_loaded = getattr(request.app.state, "pose_estimator", None) is not None
    manager: CameraManager | None = getattr(request.app.state, "camera_manager", None)

    active_cameras = (
        sum(1 for cid in manager._entries if manager.is_running(cid)) if manager else 0
    )

    return {
        "version": "3.0.0",
        "inference_backend": getattr(detector, "backend_used", "pytorch") if detector else "none",
        "model_path": settings.MODEL_PATH if settings.APP_ENV != "prod" else "redacted",
        "onnx_model_path": settings.ONNX_MODEL_PATH if settings.APP_ENV != "prod" else "redacted",
        "detection_confidence": settings.DETECTION_CONFIDENCE,
        "pose_enabled": pose_loaded,
        "pose_backend": getattr(getattr(request.app.state, "pose_estimator", None), "backend_used", None),
        "pose_model": settings.POSE_MODEL_PATH if (pose_loaded and settings.APP_ENV != "prod") else ("enabled" if pose_loaded else None),
        "tracking_enabled": settings.ENABLE_TRACKING,
        "required_ppe": list(settings.required_ppe_set),
        "proximity_alerts_enabled": settings.ENABLE_PROXIMITY_ALERTS,
        "danger_zones_enabled": settings.ENABLE_DANGER_ZONES,
        "avg_inference_ms": round(float(getattr(detector, "avg_inference_ms", 0.0) or 0.0), 2) if detector else 0.0,
        "estimated_fps": getattr(detector, "estimated_fps", 0.0) if detector else 0.0,
        "total_inferences": getattr(detector, "total_inferences", 0) if detector else 0,
        "cameras_active": active_cameras,
    }


@router.get("/metrics/prometheus", response_class=PlainTextResponse)
async def prometheus_metrics(
    request: Request,
    _user: dict = Depends(require_roles("admin", "supervisor")),
):
    """Prometheus text exposition metrics for observability."""
    detector = getattr(request.app.state, "detector", None)
    manager: CameraManager | None = getattr(request.app.state, "camera_manager", None)

    active_cams = (
        sum(1 for cid in manager._entries if manager.is_running(cid)) if manager else 0
    )
    avg_ms = float(getattr(detector, "avg_inference_ms", 0.0) or 0.0) if detector else 0.0
    total_inf = int(getattr(detector, "total_inferences", 0) or 0) if detector else 0

    lines = [
        "# HELP ppe_cameras_active Number of currently running camera streams",
        "# TYPE ppe_cameras_active gauge",
        f"ppe_cameras_active {active_cams}",
        "# HELP ppe_inference_latency_ms Average model inference latency in milliseconds",
        "# TYPE ppe_inference_latency_ms gauge",
        f"ppe_inference_latency_ms {avg_ms:.2f}",
        "# HELP ppe_inferences_total Total number of frames processed by the detector",
        "# TYPE ppe_inferences_total counter",
        f"ppe_inferences_total {total_inf}",
    ]

    if manager:
        for cid, entry in manager._entries.items():
            if not manager.is_running(cid):
                continue
            c = entry.latest_counts
            lines.append(
                f'ppe_camera_workers{{camera_id="{cid}"}} {c.get("person_count", 0)}'
            )
            lines.append(
                f'ppe_camera_compliance_percent{{camera_id="{cid}"}} {c.get("compliance_rate", 100.0)}'
            )

    return "\n".join(lines) + "\n"
