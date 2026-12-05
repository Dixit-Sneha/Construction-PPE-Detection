from __future__ import annotations

import io

import cv2
import numpy as np

from app.core.config import settings
from app.core.detector import Detection
from app.db.models import Camera, Violation


async def _seed_camera(db_session):
    cam = Camera(name="North Gate", source_type="webcam", source_uri="0")
    db_session.add(cam)
    await db_session.commit()
    await db_session.refresh(cam)
    return cam


async def test_frame_url_normalization_fix(test_client, db_session):
    cam = await _seed_camera(db_session)
    v = Violation(
        camera_id=cam.id,
        violation_type="NO-Hardhat",
        severity="CRITICAL",
        confidence=0.92,
        frame_path="violation_frames\\camera_1\\violation_123.jpg",
    )
    db_session.add(v)
    await db_session.commit()

    r = await test_client.get("/api/v1/violations")
    assert r.status_code == 200
    assert r.json()["items"][0]["frame_url"] == "/frames/camera_1/violation_123.jpg"


async def test_resolve_violation_and_pdf_report(test_client, db_session):
    cam = await _seed_camera(db_session)
    v = Violation(
        camera_id=cam.id,
        violation_type="NO-Safety Vest",
        severity="HIGH",
        confidence=0.88,
    )
    db_session.add(v)
    await db_session.commit()
    await db_session.refresh(v)

    res = await test_client.patch(
        f"/api/v1/violations/{v.id}/resolve",
        json={"resolved_by": "Supervisor A", "resolution_note": "Issued vest"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["resolved_at"] is not None
    assert body["resolved_by"] == "Supervisor A"

    pdf_res = await test_client.get("/api/v1/violations/report/pdf")
    assert pdf_res.status_code == 200
    assert pdf_res.headers["content-type"] == "application/pdf"
    assert pdf_res.content.startswith(b"%PDF")


async def test_safety_zones_crud(test_client, db_session):
    cam = await _seed_camera(db_session)
    create_r = await test_client.post(
        f"/api/v1/cameras/{cam.id}/zones",
        json={
            "name": "Crane Swing",
            "zone_type": "crane",
            "points": [[0.1, 0.1], [0.5, 0.1], [0.5, 0.5], [0.1, 0.5]],
        },
    )
    assert create_r.status_code == 201
    zone_id = create_r.json()["id"]

    list_r = await test_client.get(f"/api/v1/cameras/{cam.id}/zones")
    assert list_r.status_code == 200
    assert len(list_r.json()) == 1
    assert list_r.json()[0]["name"] == "Crane Swing"

    del_r = await test_client.delete(f"/api/v1/cameras/{cam.id}/zones/{zone_id}")
    assert del_r.status_code == 204


async def test_analytics_summary_and_timeseries(test_client, db_session):
    cam = await _seed_camera(db_session)
    db_session.add(
        Violation(camera_id=cam.id, violation_type="Zone-Intrusion", severity="CRITICAL", confidence=0.91)
    )
    await db_session.commit()

    sum_r = await test_client.get("/api/v1/analytics/summary")
    assert sum_r.status_code == 200
    summary = sum_r.json()
    assert summary["total_violations"] == 1
    assert summary["open_violations"] == 1
    assert summary["by_type"]["Zone-Intrusion"] == 1

    ts_r = await test_client.get("/api/v1/analytics/timeseries?bucket=hour")
    assert ts_r.status_code == 200
    assert len(ts_r.json()["series"]) >= 1


async def test_image_upload_inference(test_client, monkeypatch):
    # Configure mocked detector on test app state
    test_client._transport.app.state.detector.detect.return_value = [
        Detection(5, "Person", 0.92, 10, 10, 110, 250, (0, 255, 255)),
        Detection(0, "Hardhat", 0.95, 25, 0, 95, 50, (255, 0, 0)),
    ]
    test_client._transport.app.state.detector.last_inference_ms = 14.5
    test_client._transport.app.state.detector.backend_used = "onnxruntime"

    img = np.zeros((300, 300, 3), dtype=np.uint8)
    _, encoded = cv2.imencode(".jpg", img)

    r = await test_client.post(
        "/api/v1/inference/image",
        files={"file": ("site.jpg", io.BytesIO(encoded.tobytes()), "image/jpeg")},
    )
    assert r.status_code == 200
    data = r.json()
    assert data["counts"]["persons"] == 1
    assert data["counts"]["hardhats"] == 1
    assert data["annotated_image_url"].startswith("/uploads/")


async def test_telemetry_and_prometheus_metrics(test_client):
    tel = await test_client.get("/api/v1/system/telemetry")
    assert tel.status_code == 200
    assert tel.json()["version"] == "3.0.0"

    prom = await test_client.get("/api/v1/metrics/prometheus")
    assert prom.status_code == 200
    assert "ppe_cameras_active" in prom.text


async def test_jwt_auth_enforcement_when_enabled(test_client, monkeypatch):
    monkeypatch.setattr(settings, "AUTH_ENABLED", True)
    monkeypatch.setattr(settings, "ADMIN_PASSWORD", "AdminTestPass!23")
    unauth = await test_client.post(
        "/api/v1/cameras",
        json={"name": "Gate 2", "source_type": "webcam", "source_uri": "0"},
    )
    assert unauth.status_code == 401

    login = await test_client.post(
        "/api/v1/auth/login",
        json={"username": settings.ADMIN_USERNAME, "password": settings.ADMIN_PASSWORD},
    )
    assert login.status_code == 200
    token = login.json()["access_token"]

    authed = await test_client.post(
        "/api/v1/cameras",
        json={"name": "Gate 2", "source_type": "webcam", "source_uri": "0"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert authed.status_code == 201


async def test_supervisor_login_page_and_session(test_client, monkeypatch):
    monkeypatch.setattr(settings, "SUPERVISOR_PASSWORD", "SupTestPass!23")
    page = await test_client.get("/login")
    assert page.status_code == 200
    assert "Sign In — SiteGuard" in page.text

    login = await test_client.post(
        "/api/v1/auth/login",
        json={"username": settings.SUPERVISOR_USERNAME, "password": settings.SUPERVISOR_PASSWORD},
    )
    assert login.status_code == 200
    data = login.json()
    assert data["role"] == "supervisor"

    me = await test_client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {data['access_token']}"},
    )
    assert me.status_code == 200
    assert me.json()["sub"] == settings.SUPERVISOR_USERNAME
    assert me.json()["authenticated"] is True
