from __future__ import annotations

import io
import json
from pathlib import Path

import cv2
import numpy as np

from app.core.config import settings
from app.core.detector import Detection
from app.core.security import hash_password
from app.db.models import Camera, User, Violation


async def _seed_user(db_session, username: str, password: str, role: str, cams=None):
    user = User(
        username=username,
        password_hash=hash_password(password),
        role=role,
        is_active=True,
        allowed_camera_ids=json.dumps(cams) if cams is not None else None,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return user


async def _login(test_client, username: str, password: str):
    res = await test_client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": password},
    )
    assert res.status_code == 200
    return res.json()["access_token"], res.cookies


async def test_unauthenticated_blocked_across_sensitive_endpoints(test_client, monkeypatch):
    monkeypatch.setattr(settings, "AUTH_ENABLED", True)
    for path in (
        "/api/v1/cameras",
        "/api/v1/violations",
        "/api/v1/violations/export",
        "/api/v1/violations/report/pdf",
        "/api/v1/analytics/summary",
        "/api/v1/system/telemetry",
        "/api/v1/metrics/prometheus",
        "/frames/camera_1/test.jpg",
        "/uploads/test.jpg",
    ):
        r = await test_client.get(path)
        assert r.status_code == 401, f"Expected 401 on {path}, got {r.status_code}"


async def test_rbac_enforcement_and_privilege_escalation(test_client, db_session, monkeypatch):
    monkeypatch.setattr(settings, "AUTH_ENABLED", True)
    await _seed_user(db_session, "viewer1", "ViewerPass!1234", "viewer")
    await _seed_user(db_session, "sup1", "SupervisorPass!1234", "supervisor")
    await _seed_user(db_session, "admin1", "AdminPass!123456", "admin")

    cam = Camera(name="Gate 1", source_type="webcam", source_uri="0")
    db_session.add(cam)
    await db_session.commit()
    await db_session.refresh(cam)

    v = Violation(camera_id=cam.id, violation_type="NO-Hardhat", severity="CRITICAL", confidence=0.9)
    db_session.add(v)
    await db_session.commit()
    await db_session.refresh(v)

    viewer_tok, _ = await _login(test_client, "viewer1", "ViewerPass!1234")
    sup_tok, _ = await _login(test_client, "sup1", "SupervisorPass!1234")
    admin_tok, _ = await _login(test_client, "admin1", "AdminPass!123456")

    # Viewer can read but cannot mutate or access admin endpoints
    assert (
        await test_client.get("/api/v1/cameras", headers={"Authorization": f"Bearer {viewer_tok}"})
    ).status_code == 200
    assert (
        await test_client.post(
            f"/api/v1/cameras/{cam.id}/start",
            headers={"Authorization": f"Bearer {viewer_tok}"},
        )
    ).status_code == 403
    assert (
        await test_client.patch(
            f"/api/v1/violations/{v.id}/resolve",
            json={"resolution_note": "try"},
            headers={"Authorization": f"Bearer {viewer_tok}"},
        )
    ).status_code == 403
    assert (
        await test_client.post(
            "/api/v1/auth/users",
            json={"username": "evil", "password": "EvilPassword123!", "role": "admin"},
            headers={"Authorization": f"Bearer {viewer_tok}"},
        )
    ).status_code == 403

    # Supervisor can start camera & resolve violation, cannot create camera or user
    assert (
        await test_client.post(
            f"/api/v1/cameras/{cam.id}/start",
            headers={"Authorization": f"Bearer {sup_tok}"},
        )
    ).status_code == 200
    res_v = await test_client.patch(
        f"/api/v1/violations/{v.id}/resolve",
        json={"resolved_by": "spoofed-admin", "resolution_note": "Checked"},
        headers={"Authorization": f"Bearer {sup_tok}"},
    )
    assert res_v.status_code == 200
    assert res_v.json()["resolved_by"] == "sup1"  # server enforces authenticated identity

    assert (
        await test_client.post(
            "/api/v1/cameras",
            json={"name": "Cam X", "source_type": "webcam", "source_uri": "1"},
            headers={"Authorization": f"Bearer {sup_tok}"},
        )
    ).status_code == 403

    # Admin can create camera
    assert (
        await test_client.post(
            "/api/v1/cameras",
            json={"name": "Cam X", "source_type": "webcam", "source_uri": "1"},
            headers={"Authorization": f"Bearer {admin_tok}"},
        )
    ).status_code == 201


async def test_idor_camera_scope_protection(test_client, db_session, monkeypatch):
    monkeypatch.setattr(settings, "AUTH_ENABLED", True)
    cam1 = Camera(name="Allowed Cam", source_type="webcam", source_uri="0")
    cam2 = Camera(name="Restricted Cam", source_type="webcam", source_uri="1")
    db_session.add_all([cam1, cam2])
    await db_session.commit()
    await db_session.refresh(cam1)
    await db_session.refresh(cam2)

    await _seed_user(db_session, "scoped_sup", "ScopedPass!1234", "supervisor", cams=[cam1.id])
    tok, _ = await _login(test_client, "scoped_sup", "ScopedPass!1234")
    headers = {"Authorization": f"Bearer {tok}"}

    list_r = await test_client.get("/api/v1/cameras", headers=headers)
    assert [c["id"] for c in list_r.json()] == [cam1.id]

    assert (await test_client.get(f"/api/v1/cameras/{cam1.id}", headers=headers)).status_code == 200
    assert (await test_client.get(f"/api/v1/cameras/{cam2.id}", headers=headers)).status_code == 403
    assert (
        await test_client.get(f"/api/v1/violations?camera_id={cam2.id}", headers=headers)
    ).status_code == 403


async def test_logout_revokes_token_and_csrf_enforced_on_cookies(test_client, db_session, monkeypatch):
    monkeypatch.setattr(settings, "AUTH_ENABLED", True)
    await _seed_user(db_session, "sup_cookie", "CookiePass!1234", "supervisor")

    login_res = await test_client.post(
        "/api/v1/auth/login",
        json={"username": "sup_cookie", "password": "CookiePass!1234"},
    )
    assert login_res.status_code == 200
    token = login_res.json()["access_token"]
    csrf_cookie = login_res.cookies.get(settings.CSRF_COOKIE_NAME)
    assert csrf_cookie

    # Cookie-authenticated POST without X-CSRF-Token is blocked (403)
    test_client.cookies.set(settings.COOKIE_NAME, token)
    test_client.cookies.set(settings.CSRF_COOKIE_NAME, csrf_cookie)
    no_csrf = await test_client.post("/api/v1/demo/start")
    assert no_csrf.status_code == 403

    # Logout with Bearer token revokes the jti
    logout_res = await test_client.post(
        "/api/v1/auth/logout",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert logout_res.status_code == 200

    # Reusing the revoked token fails with 401
    reused = await test_client.get(
        "/api/v1/cameras",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert reused.status_code == 401


async def test_login_rate_limiting(test_client, monkeypatch):
    monkeypatch.setattr(settings, "LOGIN_RATE_LIMIT_MAX", 3)
    monkeypatch.setattr(settings, "LOGIN_RATE_LIMIT_WINDOW_SECONDS", 60)

    for _ in range(3):
        r = await test_client.post(
            "/api/v1/auth/login",
            json={"username": "nobody", "password": "wrong-password"},
        )
        assert r.status_code == 401

    limited = await test_client.post(
        "/api/v1/auth/login",
        json={"username": "nobody", "password": "wrong-password"},
    )
    assert limited.status_code == 429


async def test_upload_magic_bytes_and_size_limits(test_client, monkeypatch):
    monkeypatch.setattr(settings, "MAX_IMAGE_UPLOAD_BYTES", 1024)

    # Disguised executable/script with .jpg extension rejected
    fake_jpg = io.BytesIO(b"#!/bin/sh\necho pwned\n")
    r_bad = await test_client.post(
        "/api/v1/inference/image",
        files={"file": ("exploit.jpg", fake_jpg, "image/jpeg")},
    )
    assert r_bad.status_code == 400

    # Oversized valid JPEG rejected with 413
    big_jpg = io.BytesIO(b"\xff\xd8\xff\xe0" + b"0" * 2048)
    r_big = await test_client.post(
        "/api/v1/inference/image",
        files={"file": ("huge.jpg", big_jpg, "image/jpeg")},
    )
    assert r_big.status_code == 413

    # Valid small JPEG succeeds
    test_client._transport.app.state.detector.detect.return_value = [
        Detection(5, "Person", 0.9, 10, 10, 50, 90, (0, 255, 255))
    ]
    img = np.zeros((100, 100, 3), dtype=np.uint8)
    _, enc = cv2.imencode(".jpg", img)
    if len(enc.tobytes()) <= 1024:
        r_ok = await test_client.post(
            "/api/v1/inference/image",
            files={"file": ("ok.jpg", io.BytesIO(enc.tobytes()), "image/jpeg")},
        )
        assert r_ok.status_code == 200


async def test_ssrf_blocked_and_rtsp_credentials_redacted(test_client, db_session, monkeypatch):
    monkeypatch.setattr(settings, "AUTH_ENABLED", True)
    await _seed_user(db_session, "netadmin", "NetAdminPass!123", "admin")
    tok, _ = await _login(test_client, "netadmin", "NetAdminPass!123")
    headers = {"Authorization": f"Bearer {tok}"}

    ssrf = await test_client.post(
        "/api/v1/cameras",
        json={
            "name": "Metadata",
            "source_type": "rtsp",
            "source_uri": "rtsp://169.254.169.254/latest/meta-data",
        },
        headers=headers,
    )
    assert ssrf.status_code == 400

    ok = await test_client.post(
        "/api/v1/cameras",
        json={
            "name": "Perimeter RTSP",
            "source_type": "rtsp",
            "source_uri": "rtsp://camuser:CamSecretPass@203.0.113.42:554/stream1",
        },
        headers=headers,
    )
    assert ok.status_code == 201
    assert "CamSecretPass" not in ok.text
    assert "***:***" in ok.json()["source_uri"]


async def test_security_headers_and_no_secrets_in_login_page(test_client):
    res = await test_client.get("/login")
    assert res.status_code == 200
    assert res.headers.get("x-content-type-options") == "nosniff"
    assert res.headers.get("x-frame-options") == "DENY"
    assert "no-store" in res.headers.get("cache-control", "")
    assert "content-security-policy" in res.headers

    html = res.text
    assert 'type="password"' in html
    assert 'aria-label="Show password"' in html
    assert "admin123" not in html
    assert "supervisor123" not in html
    assert "localStorage" not in html

    app_js = Path("app/static/app.js").read_text(encoding="utf-8")
    assert "localStorage" not in app_js
    assert "pageshow" in app_js


async def test_dashboard_root_redirects_to_login_server_side(test_client, db_session, monkeypatch):
    monkeypatch.setattr(settings, "AUTH_ENABLED", True)
    unauth = await test_client.get("/", follow_redirects=False)
    assert unauth.status_code == 302
    assert unauth.headers["location"].startswith("/login")

    await _seed_user(db_session, "dash_sup", "DashSupPass!123", "supervisor")
    _, cookies = await _login(test_client, "dash_sup", "DashSupPass!123")
    test_client.cookies.set(settings.COOKIE_NAME, cookies.get(settings.COOKIE_NAME))

    authed = await test_client.get("/", follow_redirects=False)
    assert authed.status_code == 200
    assert "SiteGuard" in authed.text
