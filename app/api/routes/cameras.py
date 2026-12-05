from __future__ import annotations

import asyncio
import inspect
import json
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, Response, UploadFile
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_camera_manager
from app.camera.manager import CameraManager
from app.camera.source import ProbeResult
from app.camera.webcam_source import discover_local_webcams_sync
from app.core.audit import log_security_event
from app.core.config import settings
from app.core.crypto import (
    decrypt_camera_credentials,
    encrypt_camera_credentials,
    format_rtsp_display_uri,
    inject_rtsp_credentials,
    split_rtsp_credentials,
)
from app.core.rate_limit import get_client_ip, rate_limit
from app.core.security import check_camera_access, filter_accessible_cameras, require_roles
from app.core.upload_validator import infer_video_extension, probe_video_file, read_validated_upload
from app.core.url_validator import redact_uri, validate_camera_source
from app.db.models import Camera
from app.db.session import get_db
from app.schemas.camera import (
    CameraConnectionTestRequest,
    CameraConnectionTestResponse,
    CameraCreate,
    CameraResponse,
    CameraStatusResponse,
    CameraUpdate,
    WebcamDeviceInfo,
)

router = APIRouter(prefix="/cameras", tags=["cameras"])


def _safe_live_status(manager: CameraManager, camera_id: int) -> dict[str, Any]:
    raw = manager.get_camera_status(camera_id) if hasattr(manager, "get_camera_status") else None
    return raw if isinstance(raw, dict) else {}


def _to_camera_response(cam: Camera, manager: CameraManager) -> CameraResponse:
    is_running = bool(manager.is_running(cam.id))
    live = _safe_live_status(manager, cam.id)
    has_creds = bool(getattr(cam, "encrypted_credentials", None))
    display_uri = (
        format_rtsp_display_uri(cam.source_uri, has_creds)
        if cam.source_type == "rtsp"
        else redact_uri(cam.source_uri)
    )

    op_status = live.get("operational_status") or getattr(cam, "operational_status", None)
    if not op_status:
        op_status = "online" if is_running else ("stopped" if not cam.is_active else "configured")
    if is_running and op_status in ("configured", "stopped"):
        op_status = "online"

    meta: dict[str, Any] | None = None
    raw_meta = getattr(cam, "metadata_json", None)
    if raw_meta:
        try:
            meta = json.loads(raw_meta)
        except Exception:
            meta = None

    counts = live.get("latest_counts") if is_running and isinstance(live.get("latest_counts"), dict) else None
    return CameraResponse(
        id=cam.id,
        name=cam.name,
        source_type=cam.source_type,
        source_uri=display_uri,
        is_active=cam.is_active,
        created_at=cam.created_at,
        is_running=is_running,
        location=getattr(cam, "location", None),
        is_demo=bool(getattr(cam, "is_demo", False)),
        is_live=cam.source_type != "file",
        enabled=bool(getattr(cam, "enabled", True)),
        operational_status=op_status,
        last_error=live.get("last_error") if is_running else getattr(cam, "last_error", None),
        last_connected_at=live.get("last_connected_at") or getattr(cam, "last_connected_at", None),
        timeout_seconds=float(getattr(cam, "timeout_seconds", 8.0) or 8.0),
        has_credentials=has_creds,
        metadata=meta,
        updated_at=getattr(cam, "updated_at", None),
        counts=counts,
        visibility="private" if cam.owner_id is not None else "site",
    )


def _prepare_source_and_credentials(
    source_type: str,
    raw_uri: str,
    username: str | None,
    password: str | None,
) -> tuple[str, str | None, str | None, str | None]:
    """
    Validate URI and separate any embedded/explicit RTSP credentials from ``source_uri``.

    Returns ``(clean_uri, runtime_uri_for_test, encrypted_blob, error_message)``.
    """
    if source_type == "rtsp":
        clean_uri, uri_user, uri_pass = split_rtsp_credentials(raw_uri)
        eff_user = username if username not in (None, "") else uri_user
        eff_pass = password if password not in (None, "") else uri_pass
        validated_clean = validate_camera_source("rtsp", clean_uri)
        blob = encrypt_camera_credentials(eff_user, eff_pass)
        runtime_uri = inject_rtsp_credentials(validated_clean, eff_user, eff_pass)
        return validated_clean, runtime_uri, blob, None

    validated = validate_camera_source(source_type, raw_uri)
    return validated, validated, None, None


async def _run_probe(
    manager: CameraManager,
    source_type: str,
    clean_uri: str,
    *,
    timeout_seconds: float,
    is_demo: bool = False,
    encrypted_credentials: str | None = None,
) -> ProbeResult:
    probe_fn = getattr(manager, "test_connection", None)
    if inspect.iscoroutinefunction(probe_fn):
        res = await probe_fn(
            source_type,
            clean_uri,
            timeout_seconds=timeout_seconds,
            is_demo=is_demo,
            encrypted_credentials=encrypted_credentials,
        )
        if isinstance(res, ProbeResult):
            return res

    # Fallback probe if app.state.camera_manager is a minimal mock
    runtime_uri = clean_uri
    if source_type == "rtsp" and encrypted_credentials:
        u, p = decrypt_camera_credentials(encrypted_credentials)
        runtime_uri = inject_rtsp_credentials(clean_uri, u, p)
    if source_type == "webcam":
        from app.camera.webcam_source import WebcamSource

        return await WebcamSource(int(runtime_uri)).probe()
    if source_type == "rtsp":
        from app.camera.rtsp_source import RTSPSource

        return await RTSPSource(runtime_uri, timeout_seconds=timeout_seconds).probe()
    from app.camera.file_source import FileSource

    return await FileSource(runtime_uri, is_demo=is_demo).probe()


@router.get("", response_model=list[CameraResponse])
async def list_cameras(
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: dict = Depends(require_roles("admin", "supervisor", "viewer")),
):
    result = await db.execute(select(Camera).order_by(Camera.id.asc()))
    cameras = filter_accessible_cameras(user, list(result.scalars().all()))
    manager: CameraManager = get_camera_manager(request)
    return [_to_camera_response(cam, manager) for cam in cameras]


@router.get("/discover/webcams", response_model=list[WebcamDeviceInfo])
async def discover_webcams(
    request: Request,
    _user: dict = Depends(require_roles("admin", "supervisor")),
):
    manager: CameraManager = get_camera_manager(request)
    busy: set[int] = set()
    if hasattr(manager, "active_webcam_indices"):
        raw_busy = manager.active_webcam_indices()
        if isinstance(raw_busy, set):
            busy = raw_busy
    devices = await asyncio.to_thread(discover_local_webcams_sync, 5, busy)
    return [WebcamDeviceInfo(**d) for d in devices]


@router.post("/test-connection", response_model=CameraConnectionTestResponse)
async def test_camera_connection_adhoc(
    body: CameraConnectionTestRequest,
    request: Request,
    user: dict = Depends(require_roles("admin")),
    _: None = Depends(
        rate_limit(
            "camera_test",
            lambda: settings.CAMERA_TEST_RATE_LIMIT_MAX,
            lambda: settings.CAMERA_TEST_RATE_LIMIT_WINDOW_SECONDS,
        )
    ),
):
    try:
        clean_uri, _, enc_blob, _ = _prepare_source_and_credentials(
            body.source_type, body.source_uri, body.username, body.password
        )
    except ValueError as exc:
        log_security_event(
            "SSRF_OR_URI_BLOCKED",
            actor=str(user.get("sub")),
            role=str(user.get("role")),
            client_ip=get_client_ip(request),
            resource="/api/v1/cameras/test-connection",
            outcome="blocked",
            detail=str(exc),
        )
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    manager: CameraManager = get_camera_manager(request)
    probe = await _run_probe(
        manager,
        body.source_type,
        clean_uri,
        timeout_seconds=body.timeout_seconds,
        encrypted_credentials=enc_blob,
    )
    return CameraConnectionTestResponse(
        reachable=probe.reachable,
        status=probe.status,
        message=probe.message,
        latency_ms=probe.latency_ms,
        width=probe.width,
        height=probe.height,
        fps=probe.fps,
        redacted_uri=(
            format_rtsp_display_uri(clean_uri, bool(enc_blob))
            if body.source_type == "rtsp"
            else redact_uri(clean_uri)
        ),
    )


@router.post("/upload-video", response_model=CameraResponse, status_code=201)
async def register_uploaded_video_camera(
    request: Request,
    file: UploadFile = File(...),
    name: str = Form(..., min_length=1, max_length=100),
    location: str | None = Form(None),
    visibility: str = Form("site"),
    db: AsyncSession = Depends(get_db),
    user: dict = Depends(require_roles("admin")),
    _: None = Depends(
        rate_limit(
            "inference",
            lambda: settings.INFERENCE_RATE_LIMIT_MAX,
            lambda: settings.INFERENCE_RATE_LIMIT_WINDOW_SECONDS,
        )
    ),
):
    if "file" not in settings.supported_source_types_set:
        raise HTTPException(status_code=400, detail="File camera sources are disabled on this server.")
    if visibility not in ("site", "private"):
        raise HTTPException(status_code=400, detail="Invalid camera visibility.")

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
            resource="/api/v1/cameras/upload-video",
            outcome="blocked",
            detail=str(exc.detail),
        )
        raise

    ext = infer_video_extension(raw)
    cam_videos_dir = Path(settings.UPLOADS_DIR) / "camera_videos"
    cam_videos_dir.mkdir(parents=True, exist_ok=True)
    safe_name = f"cam_{uuid.uuid4().hex}{ext}"
    target_path = cam_videos_dir / safe_name

    await asyncio.to_thread(target_path.write_bytes, raw)
    try:
        meta = await asyncio.to_thread(
            probe_video_file, target_path, settings.CAMERA_VIDEO_MAX_DURATION_SECONDS
        )
    except ValueError as exc:
        target_path.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    rel_uri = f"{settings.UPLOADS_DIR}/camera_videos/{safe_name}".replace("\\", "/")
    meta["prerecorded"] = True
    meta["uploaded"] = True
    meta["size_bytes"] = len(raw)

    dup = (
        await db.execute(select(Camera).where(func.lower(Camera.name) == name.strip().lower()))
    ).scalar_one_or_none()
    if dup is not None:
        target_path.unlink(missing_ok=True)
        raise HTTPException(status_code=409, detail="A camera with this name already exists.")

    cam = Camera(
        name=name.strip(),
        location=location.strip() if location else None,
        source_type="file",
        source_uri=rel_uri,
        is_demo=False,
        enabled=True,
        operational_status="configured",
        metadata_json=json.dumps(meta),
        owner_id=user.get("uid") if visibility == "private" else None,
    )
    db.add(cam)
    await db.commit()
    await db.refresh(cam)

    log_security_event(
        "CAMERA_CREATED",
        actor=str(user.get("sub")),
        role=str(user.get("role")),
        client_ip=get_client_ip(request),
        resource=f"camera:{cam.id}",
        outcome="success",
        detail="type=file(uploaded)",
    )
    manager: CameraManager = get_camera_manager(request)
    return _to_camera_response(cam, manager)


@router.post("", response_model=CameraResponse, status_code=201)
async def create_camera(
    body: CameraCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: dict = Depends(require_roles("admin")),
):
    try:
        clean_uri, _, enc_blob, _ = _prepare_source_and_credentials(
            body.source_type, body.source_uri, body.username, body.password
        )
    except ValueError as exc:
        log_security_event(
            "SSRF_OR_URI_BLOCKED",
            actor=str(user.get("sub")),
            role=str(user.get("role")),
            client_ip=get_client_ip(request),
            resource="/api/v1/cameras",
            outcome="blocked",
            detail=str(exc),
        )
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    dup_name = (
        await db.execute(select(Camera).where(func.lower(Camera.name) == body.name.strip().lower()))
    ).scalar_one_or_none()
    if dup_name is not None:
        raise HTTPException(status_code=409, detail="A camera with this name already exists.")

    dup_src = (
        await db.execute(
            select(Camera).where(
                Camera.source_type == body.source_type,
                Camera.source_uri == clean_uri,
            )
        )
    ).scalar_one_or_none()
    if dup_src is not None:
        raise HTTPException(
            status_code=409,
            detail=f"This source is already registered as '{dup_src.name}'.",
        )

    cam = Camera(
        name=body.name.strip(),
        location=body.location.strip() if body.location else None,
        source_type=body.source_type,
        source_uri=clean_uri,
        is_demo=False,
        enabled=body.enabled,
        operational_status="configured",
        timeout_seconds=body.timeout_seconds,
        encrypted_credentials=enc_blob,
        metadata_json=json.dumps({"prerecorded": body.source_type == "file"}),
        owner_id=user.get("uid") if body.visibility == "private" else None,
    )
    db.add(cam)
    await db.commit()
    await db.refresh(cam)

    log_security_event(
        "CAMERA_CREATED",
        actor=str(user.get("sub")),
        role=str(user.get("role")),
        client_ip=get_client_ip(request),
        resource=f"camera:{cam.id}",
        outcome="success",
        detail=f"type={cam.source_type}",
    )
    manager: CameraManager = get_camera_manager(request)
    return _to_camera_response(cam, manager)


@router.get("/{camera_id}", response_model=CameraResponse)
async def get_camera(
    camera_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: dict = Depends(require_roles("admin", "supervisor", "viewer")),
):
    cam = await db.get(Camera, camera_id)
    if cam is None:
        raise HTTPException(status_code=404, detail="Camera not found")
    check_camera_access(user, cam)
    manager: CameraManager = get_camera_manager(request)
    return _to_camera_response(cam, manager)


async def _apply_camera_update(
    camera_id: int,
    body: CameraUpdate,
    request: Request,
    db: AsyncSession,
    user: dict,
) -> CameraResponse:
    cam = await db.get(Camera, camera_id)
    if cam is None:
        raise HTTPException(status_code=404, detail="Camera not found")
    check_camera_access(user, cam)

    manager: CameraManager = get_camera_manager(request)
    restart_needed = False

    if body.name is not None:
        new_name = body.name.strip()
        dup = (
            await db.execute(
                select(Camera).where(
                    func.lower(Camera.name) == new_name.lower(),
                    Camera.id != camera_id,
                )
            )
        ).scalar_one_or_none()
        if dup is not None:
            raise HTTPException(status_code=409, detail="A camera with this name already exists.")
        cam.name = new_name

    if body.location is not None:
        cam.location = body.location.strip() or None
    if body.timeout_seconds is not None:
        cam.timeout_seconds = body.timeout_seconds
    if body.visibility is not None:
        cam.owner_id = user.get("uid") if body.visibility == "private" else None

    if body.source_uri is not None:
        try:
            clean_uri, _, enc_blob, _ = _prepare_source_and_credentials(
                cam.source_type, body.source_uri, body.username, body.password
            )
        except ValueError as exc:
            log_security_event(
                "SSRF_OR_URI_BLOCKED",
                actor=str(user.get("sub")),
                role=str(user.get("role")),
                client_ip=get_client_ip(request),
                resource=f"camera:{camera_id}",
                outcome="blocked",
                detail=str(exc),
            )
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        cam.source_uri = clean_uri
        if enc_blob is not None:
            cam.encrypted_credentials = enc_blob
        restart_needed = True
    elif cam.source_type == "rtsp" and (body.username is not None or body.password is not None):
        existing_u, existing_p = decrypt_camera_credentials(cam.encrypted_credentials)
        new_u = body.username if body.username is not None else existing_u
        new_p = body.password if body.password is not None else existing_p
        cam.encrypted_credentials = encrypt_camera_credentials(new_u, new_p)
        restart_needed = True

    if body.clear_credentials:
        cam.encrypted_credentials = None
        restart_needed = True

    if body.enabled is not None:
        cam.enabled = body.enabled
        if not body.enabled:
            restart_needed = True

    if restart_needed and manager.is_running(camera_id):
        await manager.stop_camera(camera_id)
        cam.is_active = False
        cam.operational_status = "stopped"

    cam.updated_at = datetime.now(UTC)
    await db.commit()
    await db.refresh(cam)

    log_security_event(
        "CAMERA_UPDATED",
        actor=str(user.get("sub")),
        role=str(user.get("role")),
        client_ip=get_client_ip(request),
        resource=f"camera:{camera_id}",
        outcome="success",
    )
    return _to_camera_response(cam, manager)


@router.put("/{camera_id}", response_model=CameraResponse)
async def update_camera_put(
    camera_id: int,
    body: CameraUpdate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: dict = Depends(require_roles("admin")),
):
    return await _apply_camera_update(camera_id, body, request, db, user)


@router.patch("/{camera_id}", response_model=CameraResponse)
async def update_camera_patch(
    camera_id: int,
    body: CameraUpdate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: dict = Depends(require_roles("admin")),
):
    return await _apply_camera_update(camera_id, body, request, db, user)


@router.delete("/{camera_id}", status_code=204)
async def delete_camera(
    camera_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: dict = Depends(require_roles("admin")),
):
    cam = await db.get(Camera, camera_id)
    if cam is None:
        raise HTTPException(status_code=404, detail="Camera not found")
    check_camera_access(user, cam)
    manager: CameraManager = get_camera_manager(request)
    await manager.stop_camera(camera_id)

    # Clean up only private camera_videos uploads owned by this camera
    if cam.source_type == "file" and not getattr(cam, "is_demo", False):
        cam_videos_root = (Path(settings.UPLOADS_DIR) / "camera_videos").resolve()
        try:
            candidate = Path(cam.source_uri).resolve()
            if candidate.is_relative_to(cam_videos_root) and candidate.is_file():
                candidate.unlink(missing_ok=True)
        except Exception:
            pass

    await db.delete(cam)
    await db.commit()
    log_security_event(
        "CAMERA_DELETED",
        actor=str(user.get("sub")),
        role=str(user.get("role")),
        client_ip=get_client_ip(request),
        resource=f"camera:{camera_id}",
        outcome="success",
    )


@router.post("/{camera_id}/test", response_model=CameraConnectionTestResponse)
async def test_registered_camera(
    camera_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: dict = Depends(require_roles("admin", "supervisor")),
    _: None = Depends(
        rate_limit(
            "camera_test",
            lambda: settings.CAMERA_TEST_RATE_LIMIT_MAX,
            lambda: settings.CAMERA_TEST_RATE_LIMIT_WINDOW_SECONDS,
        )
    ),
):
    cam = await db.get(Camera, camera_id)
    if cam is None:
        raise HTTPException(status_code=404, detail="Camera not found")
    check_camera_access(user, cam)

    manager: CameraManager = get_camera_manager(request)
    # If already running, do not disturb active VideoCapture handles (critical for webcam/RTSP)
    if manager.is_running(camera_id):
        live = _safe_live_status(manager, camera_id)
        return CameraConnectionTestResponse(
            reachable=True,
            status=live.get("operational_status", "online"),
            message="Camera source is currently active and streaming frames.",
            latency_ms=live.get("latest_counts", {}).get("inference_ms"),
            redacted_uri=format_rtsp_display_uri(
                cam.source_uri, bool(getattr(cam, "encrypted_credentials", None))
            ),
        )

    try:
        validate_camera_source(cam.source_type, cam.source_uri)
    except ValueError as exc:
        cam.operational_status = "error"
        cam.last_error = str(exc)
        await db.commit()
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    probe = await _run_probe(
        manager,
        cam.source_type,
        cam.source_uri,
        timeout_seconds=float(getattr(cam, "timeout_seconds", 8.0) or 8.0),
        is_demo=bool(getattr(cam, "is_demo", False)),
        encrypted_credentials=getattr(cam, "encrypted_credentials", None),
    )

    cam.operational_status = "online" if probe.reachable else probe.status
    cam.last_error = None if probe.reachable else probe.message[:500]
    if probe.reachable:
        cam.last_connected_at = datetime.now(UTC)
    if probe.metadata:
        cam.metadata_json = json.dumps(probe.metadata)
    await db.commit()

    return CameraConnectionTestResponse(
        reachable=probe.reachable,
        status=probe.status,
        message=probe.message,
        latency_ms=probe.latency_ms,
        width=probe.width,
        height=probe.height,
        fps=probe.fps,
        redacted_uri=(
            format_rtsp_display_uri(
                cam.source_uri, bool(getattr(cam, "encrypted_credentials", None))
            )
            if cam.source_type == "rtsp"
            else redact_uri(cam.source_uri)
        ),
    )


@router.get("/{camera_id}/status", response_model=CameraStatusResponse)
async def get_camera_status(
    camera_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: dict = Depends(require_roles("admin", "supervisor", "viewer")),
):
    cam = await db.get(Camera, camera_id)
    if cam is None:
        raise HTTPException(status_code=404, detail="Camera not found")
    check_camera_access(user, cam)
    manager: CameraManager = get_camera_manager(request)
    is_running = bool(manager.is_running(camera_id))
    live = _safe_live_status(manager, camera_id)
    op_status = live.get("operational_status") or getattr(cam, "operational_status", "configured")
    if is_running and op_status in ("configured", "stopped"):
        op_status = "online"

    return CameraStatusResponse(
        camera_id=camera_id,
        is_running=is_running,
        enabled=bool(getattr(cam, "enabled", True)),
        is_demo=bool(getattr(cam, "is_demo", False)),
        is_live=cam.source_type != "file",
        operational_status=op_status,
        last_error=live.get("last_error") if is_running else getattr(cam, "last_error", None),
        last_connected_at=live.get("last_connected_at") or getattr(cam, "last_connected_at", None),
        reconnect_attempts=int(live.get("reconnect_attempts", 0) or 0),
        frames_processed=int(live.get("frames_processed", 0) or 0),
        latest_counts=live.get("latest_counts") if isinstance(live.get("latest_counts"), dict) else {},
    )


@router.get("/{camera_id}/snapshot")
async def get_camera_snapshot(
    camera_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: dict = Depends(require_roles("admin", "supervisor", "viewer")),
):
    cam = await db.get(Camera, camera_id)
    if cam is None:
        raise HTTPException(status_code=404, detail="Camera not found")
    check_camera_access(user, cam)

    manager: CameraManager = get_camera_manager(request)
    if not manager.is_running(camera_id):
        raise HTTPException(status_code=404, detail="Camera snapshot unavailable while stopped")
    jpeg = manager.get_snapshot(camera_id) if hasattr(manager, "get_snapshot") else manager.get_latest_frame(camera_id)
    if not isinstance(jpeg, (bytes, bytearray)) or not jpeg:
        raise HTTPException(status_code=404, detail="Snapshot not yet buffered")
    return Response(
        content=bytes(jpeg),
        media_type="image/jpeg",
        headers={"Cache-Control": "no-store, no-cache, must-revalidate, private"},
    )


@router.post("/{camera_id}/start")
async def start_camera(
    camera_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: dict = Depends(require_roles("admin", "supervisor")),
):
    cam = await db.get(Camera, camera_id)
    if cam is None:
        raise HTTPException(status_code=404, detail="Camera not found")
    check_camera_access(user, cam)
    if not getattr(cam, "enabled", True):
        raise HTTPException(status_code=400, detail="Camera is disabled. Enable it before starting.")

    try:
        validate_camera_source(cam.source_type, cam.source_uri)
    except ValueError as exc:
        cam.operational_status = "error"
        cam.last_error = str(exc)
        await db.commit()
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    manager: CameraManager = get_camera_manager(request)
    try:
        ok = await manager.start_camera(
            camera_id,
            cam.source_type,
            cam.source_uri,
            timeout_seconds=float(getattr(cam, "timeout_seconds", 8.0) or 8.0),
            is_demo=bool(getattr(cam, "is_demo", False)),
            encrypted_credentials=getattr(cam, "encrypted_credentials", None),
        )
    except TypeError:
        # Backward compatibility for minimal MagicMocks with exact 3-arg signature
        ok = await manager.start_camera(camera_id, cam.source_type, cam.source_uri)

    if not ok:
        live = _safe_live_status(manager, camera_id)
        err_msg = live.get("last_error") or "Failed to start camera (check source connectivity)"
        cam.is_active = False
        cam.operational_status = live.get("operational_status") or "offline"
        cam.last_error = str(err_msg)[:500]
        await db.commit()
        raise HTTPException(status_code=400, detail=err_msg)

    cam.is_active = True
    cam.operational_status = "online"
    cam.last_error = None
    cam.last_connected_at = datetime.now(UTC)
    await db.commit()
    return {"status": "started", "camera_id": camera_id}


@router.post("/{camera_id}/stop")
async def stop_camera(
    camera_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: dict = Depends(require_roles("admin", "supervisor")),
):
    cam = await db.get(Camera, camera_id)
    if cam is None:
        raise HTTPException(status_code=404, detail="Camera not found")
    check_camera_access(user, cam)

    manager: CameraManager = get_camera_manager(request)
    await manager.stop_camera(camera_id)
    cam.is_active = False
    cam.operational_status = "stopped"
    cam.last_error = None
    await db.commit()
    return {"status": "stopped", "camera_id": camera_id}
