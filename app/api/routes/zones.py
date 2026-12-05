from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_camera_manager
from app.camera.manager import CameraManager
from app.core.security import check_camera_access, require_roles
from app.db.models import Camera, SafetyZone
from app.db.session import get_db
from app.schemas.zone import SafetyZoneCreate, SafetyZoneResponse

router = APIRouter(prefix="/cameras/{camera_id}/zones", tags=["zones"])


def _to_zone_response(z: SafetyZone) -> SafetyZoneResponse:
    pts = [(float(p[0]), float(p[1])) for p in json.loads(z.polygon_json)]
    return SafetyZoneResponse(
        id=z.id,
        camera_id=z.camera_id,
        name=z.name,
        zone_type=z.zone_type,
        points=pts,
        is_active=z.is_active,
        created_at=z.created_at,
    )


@router.get("", response_model=list[SafetyZoneResponse])
async def list_zones(
    camera_id: int,
    db: AsyncSession = Depends(get_db),
    user: dict = Depends(require_roles("admin", "supervisor", "viewer")),
):
    cam = await db.get(Camera, camera_id)
    if cam is None:
        raise HTTPException(status_code=404, detail="Camera not found")
    check_camera_access(user, cam)
    result = await db.execute(select(SafetyZone).where(SafetyZone.camera_id == camera_id))
    return [_to_zone_response(z) for z in result.scalars().all()]


@router.post("", response_model=SafetyZoneResponse, status_code=201)
async def create_zone(
    camera_id: int,
    body: SafetyZoneCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: dict = Depends(require_roles("admin", "supervisor")),
):
    cam = await db.get(Camera, camera_id)
    if cam is None:
        raise HTTPException(status_code=404, detail="Camera not found")
    check_camera_access(user, cam)

    zone = SafetyZone(
        camera_id=camera_id,
        name=body.name,
        zone_type=body.zone_type,
        polygon_json=json.dumps([[round(x, 4), round(y, 4)] for x, y in body.points]),
    )
    db.add(zone)
    await db.commit()
    await db.refresh(zone)

    manager: CameraManager = get_camera_manager(request)
    await manager.refresh_zones(camera_id)
    return _to_zone_response(zone)


@router.delete("/{zone_id}", status_code=204)
async def delete_zone(
    camera_id: int,
    zone_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: dict = Depends(require_roles("admin", "supervisor")),
):
    cam = await db.get(Camera, camera_id)
    if cam is None:
        raise HTTPException(status_code=404, detail="Camera not found")
    check_camera_access(user, cam)

    zone = await db.get(SafetyZone, zone_id)
    if zone is None or zone.camera_id != camera_id:
        raise HTTPException(status_code=404, detail="Zone not found")
    await db.delete(zone)
    await db.commit()

    manager: CameraManager = get_camera_manager(request)
    await manager.refresh_zones(camera_id)
