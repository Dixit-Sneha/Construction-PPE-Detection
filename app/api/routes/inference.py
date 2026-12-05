from __future__ import annotations

import asyncio
import os
import time
import uuid

import cv2
import numpy as np
from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_camera_manager, get_detector
from app.camera.manager import CameraManager
from app.core.audit import log_security_event
from app.core.config import settings
from app.core.detector import PPEDetector
from app.core.frame_annotator import annotate_frame
from app.core.ppe_assigner import PPEStatusSmoother, analyze_persons
from app.core.rate_limit import get_client_ip, rate_limit
from app.core.safety_zones import HAZARD_CLASSES
from app.core.security import require_roles
from app.core.tracker import IoUTracker
from app.core.upload_validator import read_validated_upload
from app.db.models import Camera
from app.db.session import get_db

router = APIRouter(tags=["inference"])


def _ensure_uploads_dir() -> str:
    os.makedirs(settings.UPLOADS_DIR, exist_ok=True)
    return settings.UPLOADS_DIR


@router.post("/inference/image")
async def analyze_image(
    request: Request,
    file: UploadFile = File(...),
    detector: PPEDetector = Depends(get_detector),
    user: dict = Depends(require_roles("admin", "supervisor")),
    _: None = Depends(
        rate_limit(
            "inference",
            lambda: settings.INFERENCE_RATE_LIMIT_MAX,
            lambda: settings.INFERENCE_RATE_LIMIT_WINDOW_SECONDS,
        )
    ),
):
    try:
        raw = await read_validated_upload(
            file, kind="image", max_bytes=settings.MAX_IMAGE_UPLOAD_BYTES
        )
    except HTTPException as exc:
        log_security_event(
            "UPLOAD_REJECTED",
            actor=str(user.get("sub")),
            role=str(user.get("role")),
            client_ip=get_client_ip(request),
            resource="/api/v1/inference/image",
            outcome="blocked",
            detail=str(exc.detail),
        )
        raise

    arr = np.frombuffer(raw, dtype=np.uint8)
    frame = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if frame is None:
        raise HTTPException(status_code=400, detail="Could not decode image file")

    pose_estimator = getattr(request.app.state, "pose_estimator", None)
    loop = asyncio.get_event_loop()

    def _run():
        dets = detector.detect(frame)
        poses = pose_estimator.estimate(frame) if pose_estimator else []
        persons_dets = [d for d in dets if d.class_name == "Person"]
        for idx, p in enumerate(persons_dets, start=1):
            p.track_id = idx
        persons = analyze_persons(
            persons_dets,
            dets,
            poses,
            proximity_ratio=settings.MACHINERY_PROXIMITY_RATIO,
            check_proximity=settings.ENABLE_PROXIMITY_ALERTS,
        )
        return dets, persons

    detections, persons = await loop.run_in_executor(None, _run)
    required_ppe = settings.required_ppe_set

    hardhat_count = sum(1 for d in detections if d.class_name == "Hardhat")
    vest_count = sum(1 for d in detections if d.class_name == "Safety Vest")
    mask_count = sum(1 for d in detections if d.class_name == "Mask")
    person_count = len(persons)
    machinery_count = sum(1 for d in detections if d.class_name.lower() in HAZARD_CLASSES)

    compliance_rate = (
        round(sum(p.compliance_score(required_ppe) for p in persons) / len(persons), 1)
        if persons
        else 100.0
    )
    inference_ms = getattr(detector, "last_inference_ms", 0.0)

    annotated = annotate_frame(
        frame,
        detections,
        hardhat_count,
        vest_count,
        person_count,
        show_email_sent=any(p.risk_level == "CRITICAL" for p in persons),
        persons=persons,
        inference_ms=inference_ms,
        compliance_rate=compliance_rate,
    )

    uploads_dir = _ensure_uploads_dir()
    out_name = f"img_{uuid.uuid4().hex}.jpg"
    out_path = os.path.join(uploads_dir, out_name)
    await loop.run_in_executor(None, cv2.imwrite, out_path, annotated)

    return {
        "annotated_image_url": f"/uploads/{out_name}",
        "inference_ms": inference_ms,
        "backend": getattr(detector, "backend_used", "pytorch"),
        "compliance_rate": compliance_rate,
        "counts": {
            "hardhats": hardhat_count,
            "safety_vests": vest_count,
            "masks": mask_count,
            "persons": person_count,
            "machinery": machinery_count,
            "total_detections": len(detections),
        },
        "workers": [
            {
                "worker_id": p.track_id,
                "has_hardhat": p.has_hardhat,
                "has_vest": p.has_vest,
                "has_mask": p.has_mask,
                "near_machinery": p.near_machinery,
                "has_pose": p.pose is not None,
                "risk_level": p.risk_level,
                "compliance_score": p.compliance_score(required_ppe),
            }
            for p in persons
        ],
        "detections": [
            {
                "class_name": d.class_name,
                "confidence": round(d.confidence, 3),
                "bbox": [d.x1, d.y1, d.x2, d.y2],
            }
            for d in detections
        ],
    }


@router.post("/inference/video")
async def analyze_video(
    request: Request,
    file: UploadFile = File(...),
    max_frames: int = Query(120, ge=1, le=300),
    detector: PPEDetector = Depends(get_detector),
    user: dict = Depends(require_roles("admin", "supervisor")),
    _: None = Depends(
        rate_limit(
            "inference",
            lambda: settings.INFERENCE_RATE_LIMIT_MAX,
            lambda: settings.INFERENCE_RATE_LIMIT_WINDOW_SECONDS,
        )
    ),
):
    try:
        raw = await read_validated_upload(
            file, kind="video", max_bytes=settings.MAX_VIDEO_UPLOAD_BYTES
        )
    except HTTPException as exc:
        log_security_event(
            "UPLOAD_REJECTED",
            actor=str(user.get("sub")),
            role=str(user.get("role")),
            client_ip=get_client_ip(request),
            resource="/api/v1/inference/video",
            outcome="blocked",
            detail=str(exc.detail),
        )
        raise

    uploads_dir = _ensure_uploads_dir()
    uid = uuid.uuid4().hex
    in_path = os.path.join(uploads_dir, f"in_{uid}.mp4")
    out_name = f"vid_{uid}.mp4"
    out_path = os.path.join(uploads_dir, out_name)

    with open(in_path, "wb") as f:
        f.write(raw)

    pose_estimator = getattr(request.app.state, "pose_estimator", None)
    loop = asyncio.get_event_loop()

    def _process_video() -> dict:
        cap = cv2.VideoCapture(in_path)
        if not cap.isOpened():
            raise ValueError("Cannot open uploaded video file")

        fps = cap.get(cv2.CAP_PROP_FPS) or 20.0
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)) or 640
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)) or 480
        fourcc = cv2.VideoWriter_fourcc(*"mp4v")
        writer = cv2.VideoWriter(out_path, fourcc, min(fps, 30.0), (width, height))

        tracker = IoUTracker(
            iou_threshold=settings.TRACK_IOU_THRESHOLD,
            max_age=settings.TRACK_MAX_AGE,
            min_hits=2,
        )
        smoother = PPEStatusSmoother(window=5)
        required_ppe = settings.required_ppe_set

        frames_processed = 0
        compliance_samples: list[float] = []
        latencies: list[float] = []
        t_start = time.perf_counter()

        try:
            while frames_processed < max_frames:
                ret, frame = cap.read()
                if not ret:
                    break
                dets = detector.detect(frame)
                poses = pose_estimator.estimate(frame) if pose_estimator else []
                tracked = tracker.update([d for d in dets if d.class_name == "Person"])
                persons = smoother.update(
                    analyze_persons(
                        tracked,
                        dets,
                        poses,
                        proximity_ratio=settings.MACHINERY_PROXIMITY_RATIO,
                        check_proximity=settings.ENABLE_PROXIMITY_ALERTS,
                    )
                )
                hardhat_count = sum(1 for d in dets if d.class_name == "Hardhat")
                vest_count = sum(1 for d in dets if d.class_name == "Safety Vest")
                person_count = sum(1 for d in dets if d.class_name == "Person")
                comp = (
                    round(sum(p.compliance_score(required_ppe) for p in persons) / len(persons), 1)
                    if persons
                    else 100.0
                )
                compliance_samples.append(comp)
                inf_ms = getattr(detector, "last_inference_ms", 0.0)
                latencies.append(inf_ms)

                annotated = annotate_frame(
                    frame,
                    dets,
                    hardhat_count,
                    vest_count,
                    person_count,
                    persons=persons,
                    inference_ms=inf_ms,
                    compliance_rate=comp,
                )
                writer.write(annotated)
                frames_processed += 1
        finally:
            cap.release()
            writer.release()
            if os.path.exists(in_path):
                os.remove(in_path)

        total_sec = round(time.perf_counter() - t_start, 2)
        return {
            "frames_processed": frames_processed,
            "unique_workers_tracked": tracker.total_tracks,
            "avg_compliance_rate": round(
                sum(compliance_samples) / len(compliance_samples), 1
            )
            if compliance_samples
            else 100.0,
            "avg_inference_ms": round(sum(latencies) / len(latencies), 2) if latencies else 0.0,
            "processing_seconds": total_sec,
            "annotated_video_url": f"/uploads/{out_name}",
        }

    try:
        summary = await loop.run_in_executor(None, _process_video)
    except ValueError as exc:
        if os.path.exists(in_path):
            os.remove(in_path)
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return summary


@router.post("/demo/start")
async def start_demo_camera(
    request: Request,
    db: AsyncSession = Depends(get_db),
    _user: dict = Depends(require_roles("admin", "supervisor")),
    _: None = Depends(
        rate_limit(
            "inference",
            lambda: settings.INFERENCE_RATE_LIMIT_MAX,
            lambda: settings.INFERENCE_RATE_LIMIT_WINDOW_SECONDS,
        )
    ),
):
    """One-click demo feed using bundled construction PPE video."""
    demo_uri = settings.DEMO_VIDEO_PATH
    if not os.path.exists(demo_uri):
        fallback = os.path.join("test_assets", "sample.avi")
        if os.path.exists(fallback):
            demo_uri = fallback
        else:
            raise HTTPException(status_code=404, detail="No bundled demo video found")

    res = await db.execute(select(Camera).where(Camera.name == "Site Demo Feed"))
    cam = res.scalar_one_or_none()
    if cam is None:
        cam = Camera(
            name="Site Demo Feed",
            location="Demo Site Area",
            source_type="file",
            source_uri=demo_uri,
            is_demo=True,
            enabled=True,
            operational_status="configured",
        )
        db.add(cam)
        await db.commit()
        await db.refresh(cam)
    elif not getattr(cam, "is_demo", False):
        cam.is_demo = True

    manager: CameraManager = get_camera_manager(request)
    if not manager.is_running(cam.id):
        try:
            ok = await manager.start_camera(
                cam.id,
                cam.source_type,
                cam.source_uri,
                is_demo=True,
            )
        except TypeError:
            ok = await manager.start_camera(cam.id, cam.source_type, cam.source_uri)
        if not ok:
            cam.is_active = False
            cam.operational_status = "offline"
            await db.commit()
            raise HTTPException(status_code=400, detail="Failed to start demo feed")
    cam.is_active = True
    cam.operational_status = "online"
    cam.last_error = None
    await db.commit()
    return {"status": "started", "camera_id": cam.id, "name": cam.name}
