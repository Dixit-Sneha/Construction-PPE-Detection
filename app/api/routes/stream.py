from __future__ import annotations

import asyncio
import json

from fastapi import APIRouter, Depends, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_camera_manager
from app.camera.manager import CameraManager
from app.core.config import settings
from app.core.logging import get_logger
from app.core.security import check_camera_access, decode_access_token, require_roles
from app.db.models import Camera, RevokedToken, User
from app.db.session import get_db

logger = get_logger(__name__)
router = APIRouter(tags=["stream"])


async def _mjpeg_generator(manager: CameraManager, camera_id: int, request: Request):
    boundary = b"--frame"
    frame_interval = 1.0 / max(1.0, settings.STREAM_MAX_FPS)
    try:
        while manager.is_running(camera_id):
            if await request.is_disconnected():
                break
            frame = manager.get_latest_frame(camera_id)
            if frame:
                yield (
                    boundary
                    + b"\r\nContent-Type: image/jpeg\r\nContent-Length: "
                    + str(len(frame)).encode()
                    + b"\r\n\r\n"
                    + frame
                    + b"\r\n"
                )
            await asyncio.sleep(frame_interval)
    except asyncio.CancelledError:
        pass


async def _serve_mjpeg_stream(
    camera_id: int,
    request: Request,
    db: AsyncSession,
    user: dict,
):
    cam = await db.get(Camera, camera_id)
    if cam is not None:
        check_camera_access(user, cam)

    manager: CameraManager = get_camera_manager(request)
    if not manager.is_running(camera_id):
        raise HTTPException(status_code=404, detail="Camera not running")

    return StreamingResponse(
        _mjpeg_generator(manager, camera_id, request),
        media_type="multipart/x-mixed-replace; boundary=frame",
        headers={
            "Cache-Control": "no-store, no-cache, must-revalidate, private",
            "Pragma": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/stream/{camera_id}")
async def mjpeg_stream(
    camera_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: dict = Depends(require_roles("admin", "supervisor", "viewer")),
):
    return await _serve_mjpeg_stream(camera_id, request, db, user)


@router.get("/cameras/{camera_id}/stream")
async def camera_mjpeg_stream(
    camera_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: dict = Depends(require_roles("admin", "supervisor", "viewer")),
):
    return await _serve_mjpeg_stream(camera_id, request, db, user)


async def _authenticate_websocket(websocket: WebSocket, db: AsyncSession) -> dict | None:
    if not settings.AUTH_ENABLED:
        return {"sub": "dev-mode", "role": "admin", "cams": None, "uid": None}

    token = websocket.cookies.get(settings.COOKIE_NAME)
    if not token:
        auth_header = websocket.headers.get("authorization", "")
        if auth_header.lower().startswith("bearer "):
            token = auth_header[7:].strip()
    if not token:
        return None

    try:
        claims = decode_access_token(token)
    except HTTPException:
        return None

    if await db.get(RevokedToken, claims.get("jti", "")) is not None:
        return None
    uid = claims.get("uid")
    if uid is not None:
        db_user = await db.get(User, int(uid))
        if db_user is None or not db_user.is_active:
            return None
        claims["role"] = db_user.role
    return claims


@router.websocket("/ws/{camera_id}")
async def websocket_stream(
    websocket: WebSocket,
    camera_id: int,
    db: AsyncSession = Depends(get_db),
):
    user = await _authenticate_websocket(websocket, db)
    if user is None:
        await websocket.close(code=1008, reason="Authentication required")
        return

    cam = await db.get(Camera, camera_id)
    if cam is not None:
        try:
            check_camera_access(user, cam)
        except HTTPException:
            await websocket.close(code=1008, reason="Forbidden")
            return

    await websocket.accept()
    manager: CameraManager = websocket.app.state.camera_manager

    if not manager.is_running(camera_id):
        await websocket.close(code=1008, reason="Camera not running")
        return

    q = manager.subscribe(camera_id)
    try:
        while manager.is_running(camera_id):
            try:
                data = await asyncio.wait_for(q.get(), timeout=5.0)
                await websocket.send_text(json.dumps(data))
            except TimeoutError:
                await websocket.send_text(json.dumps({"ping": True}))
    except (WebSocketDisconnect, Exception):
        pass
    finally:
        manager.unsubscribe(camera_id, q)
