from __future__ import annotations

import re

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.security import check_camera_access, require_roles
from app.core.upload_validator import safe_resolve_under
from app.db.models import Camera
from app.db.session import get_db

router = APIRouter(tags=["files"])

_CAMERA_PREFIX_RE = re.compile(r"^camera_(\d+)/")


@router.get("/frames/{file_path:path}")
async def get_violation_frame(
    file_path: str,
    db: AsyncSession = Depends(get_db),
    user: dict = Depends(require_roles("admin", "supervisor", "viewer")),
):
    match = _CAMERA_PREFIX_RE.match(file_path.replace("\\", "/").lstrip("/"))
    if match:
        cam = await db.get(Camera, int(match.group(1)))
        if cam is not None:
            check_camera_access(user, cam)

    target = safe_resolve_under(settings.FRAMES_DIR, file_path)
    return FileResponse(target, headers={"Cache-Control": "no-store"})


@router.get("/uploads/{filename}")
async def get_uploaded_output(
    filename: str,
    _user: dict = Depends(require_roles("admin", "supervisor", "viewer")),
):
    if "/" in filename or "\\" in filename:
        raise HTTPException(status_code=404, detail="File not found")
    target = safe_resolve_under(settings.UPLOADS_DIR, filename)
    return FileResponse(target, headers={"Cache-Control": "no-store"})
