from __future__ import annotations

import io
from pathlib import Path
from unittest.mock import AsyncMock

import cv2
import numpy as np

from app.camera.source import ProbeResult
from app.core.config import settings
from app.core.security import hash_password
from app.db.models import Camera, User, Violation


async def _seed_user(db_session, username: str, password: str, role: str, cams=None):
    import json

    u = User(
        username=username,
        password_hash=hash_password(password),
        role=role,
        is_active=True,
        allowed_camera_ids=json.dumps(cams) if cams is not None else None,
    )
    db_session.add(u)
    await db_session.commit()
    await db_session.refresh(u)
    return u


async def _login(test_client, username: str, password: str) -> dict[str, str]:
    r = await test_client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": password},
    )
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _make_valid_avi_bytes(frames: int = 4) -> bytes:
    import tempfile

    with tempfile.NamedTemporaryFile(suffix=".avi", delete=False) as tmp:
        tmp_path = tmp.name
    writer = cv2.VideoWriter(tmp_path, cv2.VideoWriter_fourcc(*"MJPG"), 10.0, (160, 120))
    for _ in range(frames):
        writer.write(np.zeros((120, 160, 3), dtype=np.uint8))
    writer.release()
    data = Path(tmp_path).read_bytes()
    Path(tmp_path).unlink(missing_ok=True)
    return data


async def test_camera_crud_encrypted_creds_duplicate_and_patch(test_client, db_session, monkeypatch):
    monkeypatch.setattr(settings, "AUTH_ENABLED", True)
    monkeypatch.setattr(settings, "CAMERA_CREDENTIALS_KEY", "integration-test-camera-key-123456")
    await _seed_user(db_session, "camadmin", "CamAdminPass!123", "admin")
    await _seed_user(db_session, "camsup", "CamSupPass!123", "supervisor")
    await _seed_user(db_session, "camview", "CamViewPass!123", "viewer")

    admin_h = await _login(test_client, "camadmin", "CamAdminPass!123")
    sup_h = await _login(test_client, "camsup", "CamSupPass!123")
    view_h = await _login(test_client, "camview", "CamViewPass!123")

    create_r = await test_client.post(
        "/api/v1/cameras",
        json={
            "name": "East Hoist RTSP",
            "location": "Sector C Crane",
            "source_type": "rtsp",
            "source_uri": "rtsp://203.0.113.20:554/stream1",
            "username": "nvr_admin",
            "password": "VerySecretCameraPassword!",
            "timeout_seconds": 12.0,
        },
        headers=admin_h,
    )
    assert create_r.status_code == 201
    created = create_r.json()
    cam_id = created["id"]
    assert created["location"] == "Sector C Crane"
    assert created["has_credentials"] is True
    assert created["operational_status"] == "configured"
    assert "***:***" in created["source_uri"]
    assert "VerySecretCameraPassword!" not in create_r.text
    assert "nvr_admin" not in create_r.text

    # DB row must NOT contain plaintext password in source_uri or encrypted_credentials
    db_cam = await db_session.get(Camera, cam_id)
    assert db_cam is not None
    assert "VerySecretCameraPassword!" not in db_cam.source_uri
    assert db_cam.encrypted_credentials and "VerySecretCameraPassword!" not in db_cam.encrypted_credentials

    # Duplicate camera name or source rejected with 409 Conflict
    dup_r = await test_client.post(
        "/api/v1/cameras",
        json={
            "name": "East Hoist RTSP",
            "source_type": "webcam",
            "source_uri": "0",
        },
        headers=admin_h,
    )
    assert dup_r.status_code == 409

    # Site-wide supervisor can see and check status of site-visible camera, but cannot PATCH/DELETE
    list_sup = await test_client.get("/api/v1/cameras", headers=sup_h)
    assert [c["id"] for c in list_sup.json()] == [cam_id]
    assert (
        await test_client.patch(
            f"/api/v1/cameras/{cam_id}",
            json={"name": "Hijack"},
            headers=sup_h,
        )
    ).status_code == 403
    assert (
        await test_client.delete(f"/api/v1/cameras/{cam_id}", headers=view_h)
    ).status_code == 403

    # Admin PATCH updates location and clears stored credentials safely
    patch_r = await test_client.patch(
        f"/api/v1/cameras/{cam_id}",
        json={"location": "Sector C Hoist Updated", "clear_credentials": True},
        headers=admin_h,
    )
    assert patch_r.status_code == 200
    assert patch_r.json()["location"] == "Sector C Hoist Updated"
    assert patch_r.json()["has_credentials"] is False
    assert "***:***" not in patch_r.json()["source_uri"]


async def test_connection_testing_ssrf_and_rate_limit(test_client, db_session, monkeypatch):
    monkeypatch.setattr(settings, "AUTH_ENABLED", True)
    monkeypatch.setattr(settings, "CAMERA_TEST_RATE_LIMIT_MAX", 3)
    await _seed_user(db_session, "testadmin", "TestAdminPass!123", "admin")
    await _seed_user(db_session, "testview", "TestViewPass!123", "viewer")
    admin_h = await _login(test_client, "testadmin", "TestAdminPass!123")
    view_h = await _login(test_client, "testview", "TestViewPass!123")

    # Viewer forbidden on ad-hoc connection test
    assert (
        await test_client.post(
            "/api/v1/cameras/test-connection",
            json={"source_type": "file", "source_uri": "test_assets/sample.avi"},
            headers=view_h,
        )
    ).status_code == 403

    # SSRF target blocked with 400
    ssrf_r = await test_client.post(
        "/api/v1/cameras/test-connection",
        json={"source_type": "rtsp", "source_uri": "rtsp://169.254.169.254/latest"},
        headers=admin_h,
    )
    assert ssrf_r.status_code == 400

    # Real local bundled sample.avi probe verifies readable video frames
    ok_file = await test_client.post(
        "/api/v1/cameras/test-connection",
        json={"source_type": "file", "source_uri": "test_assets/sample.avi"},
        headers=admin_h,
    )
    assert ok_file.status_code == 200
    data = ok_file.json()
    assert data["reachable"] is True
    assert data["status"] == "online"

    # Registered camera /test persists honest offline outcome
    cam = Camera(name="Unreachable NVR", source_type="rtsp", source_uri="rtsp://203.0.113.99:554/stream")
    db_session.add(cam)
    await db_session.commit()
    await db_session.refresh(cam)

    mgr = test_client._transport.app.state.camera_manager
    mgr.test_connection = AsyncMock(
        return_value=ProbeResult(reachable=False, status="offline", message="Connection refused", latency_ms=15.2)
    )
    test_reg = await test_client.post(f"/api/v1/cameras/{cam.id}/test", headers=admin_h)
    assert test_reg.status_code == 200
    assert test_reg.json()["reachable"] is False
    assert test_reg.json()["status"] == "offline"

    st_r = await test_client.get(f"/api/v1/cameras/{cam.id}/status", headers=admin_h)
    assert st_r.status_code == 200
    assert st_r.json()["operational_status"] == "offline"
    assert st_r.json()["last_error"] == "Connection refused"

    # Rate limit enforced after 4 probes
    limited = await test_client.post(f"/api/v1/cameras/{cam.id}/test", headers=admin_h)
    assert limited.status_code == 429


async def test_upload_video_camera_registration_validation_and_cleanup(test_client, tmp_path, monkeypatch):
    uploads_dir = tmp_path / "uploads"
    monkeypatch.setattr(settings, "UPLOADS_DIR", str(uploads_dir))
    monkeypatch.setattr(settings, "ALLOWED_MEDIA_DIRS", f"Visuals,test_assets,{uploads_dir}")

    # Invalid magic bytes rejected
    bad_r = await test_client.post(
        "/api/v1/cameras/upload-video",
        data={"name": "Bad Clip"},
        files={"file": ("evil.mp4", io.BytesIO(b"not a real video"), "video/mp4")},
    )
    assert bad_r.status_code == 400

    # Valid AVI video registers prerecorded file camera and removes file on DELETE
    avi_bytes = _make_valid_avi_bytes()
    good_r = await test_client.post(
        "/api/v1/cameras/upload-video",
        data={"name": "Crane Site Recording", "location": "South Gate"},
        files={"file": ("clip.avi", io.BytesIO(avi_bytes), "video/x-msvideo")},
    )
    assert good_r.status_code == 201
    cam = good_r.json()
    assert cam["source_type"] == "file"
    assert cam["is_live"] is False
    assert cam["metadata"]["prerecorded"] is True

    stored_path = Path(cam["source_uri"])
    assert stored_path.is_file()

    del_r = await test_client.delete(f"/api/v1/cameras/{cam['id']}")
    assert del_r.status_code == 204
    assert not stored_path.exists()


async def test_stream_snapshot_auth_and_demo_preservation(test_client, db_session, monkeypatch):
    monkeypatch.setattr(settings, "AUTH_ENABLED", True)
    await _seed_user(db_session, "strsup", "StrSupPass!123", "supervisor")
    await _seed_user(db_session, "scopedv", "ScopedVPass!123", "viewer", cams=[])
    sup_h = await _login(test_client, "strsup", "StrSupPass!123")
    scoped_h = await _login(test_client, "scopedv", "ScopedVPass!123")
    test_client.cookies.clear()

    # Demo feed still works cleanly and sets is_demo=True
    demo_r = await test_client.post("/api/v1/demo/start", headers=sup_h)
    assert demo_r.status_code == 200
    demo_id = demo_r.json()["camera_id"]
    demo_cam = await db_session.get(Camera, demo_id)
    assert demo_cam is not None and demo_cam.is_demo is True

    # Unauthenticated snapshot & stream rejected with 401
    assert (await test_client.get(f"/api/v1/cameras/{demo_id}/snapshot")).status_code == 401
    assert (await test_client.get(f"/api/v1/cameras/{demo_id}/stream")).status_code == 401

    # Scoped viewer without access to demo_id blocked with 403
    assert (await test_client.get(f"/api/v1/cameras/{demo_id}/snapshot", headers=scoped_h)).status_code == 403

    # Active running camera snapshot returns JPEG with Cache-Control: no-store
    mgr = test_client._transport.app.state.camera_manager
    mgr.is_running.side_effect = lambda cid: cid == demo_id
    mgr.get_snapshot.return_value = b"\xff\xd8\xff\xe0MOCKJPEG"
    snap_ok = await test_client.get(f"/api/v1/cameras/{demo_id}/snapshot", headers=sup_h)
    assert snap_ok.status_code == 200
    assert snap_ok.headers["content-type"] == "image/jpeg"
    assert "no-store" in snap_ok.headers["cache-control"]

    # Webcam discovery endpoint enforces RBAC (viewer blocked 403, supervisor 200)
    assert (await test_client.get("/api/v1/cameras/discover/webcams", headers=scoped_h)).status_code == 403
    monkeypatch.setattr("app.api.routes.cameras.discover_local_webcams_sync", lambda max_idx=5, busy=None: [])
    disc_r = await test_client.get("/api/v1/cameras/discover/webcams", headers=sup_h)
    assert disc_r.status_code == 200
    assert disc_r.json() == []


async def test_historical_unattributed_violation_and_filtered_analytics(test_client, db_session):
    cam1 = Camera(name="Gate North", source_type="file", source_uri="test_assets/sample.avi")
    cam2 = Camera(name="Gate South", source_type="file", source_uri="test_assets/sample.avi")
    db_session.add_all([cam1, cam2])
    await db_session.commit()
    await db_session.refresh(cam1)
    await db_session.refresh(cam2)

    db_session.add_all([
        Violation(camera_id=cam1.id, violation_type="NO-Hardhat", severity="CRITICAL", confidence=0.9),
        Violation(camera_id=cam2.id, violation_type="NO-Safety Vest", severity="HIGH", confidence=0.8),
        Violation(camera_id=None, violation_type="NO-Mask", severity="MEDIUM", confidence=0.75),
    ])
    await db_session.commit()

    # Unfiltered analytics includes legacy unattributed event and per-camera breakdown
    all_sum = (await test_client.get("/api/v1/analytics/summary")).json()
    assert all_sum["total_violations"] == 3
    assert all_sum["by_camera"]["Unattributed"] == 1
    assert all_sum["cameras_total"] == 2
    assert len(all_sum["camera_summaries"]) == 2

    # Filtered analytics scopes strictly to cam1
    cam1_sum = (await test_client.get(f"/api/v1/analytics/summary?camera_id={cam1.id}")).json()
    assert cam1_sum["total_violations"] == 1
    assert cam1_sum["by_type"] == {"NO-Hardhat": 1}

    # Violations list & PDF audit report handle camera_id=None safely
    v_res = await test_client.get("/api/v1/violations")
    assert v_res.status_code == 200
    assert any(item["camera_id"] is None for item in v_res.json()["items"])

    pdf_res = await test_client.get("/api/v1/violations/report/pdf")
    assert pdf_res.status_code == 200
    assert pdf_res.content.startswith(b"%PDF")
