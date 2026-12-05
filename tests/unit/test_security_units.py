from __future__ import annotations

from datetime import UTC, datetime, timedelta

import jwt
import pytest
from fastapi import HTTPException

from app.core.config import Settings, settings, validate_security_config
from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from app.core.upload_validator import safe_resolve_under
from app.core.url_validator import redact_uri, validate_camera_source


def test_argon2id_hashing_and_verification():
    pw_hash = hash_password("StrongSiteGuard!99")
    assert pw_hash.startswith("$argon2id$")
    assert verify_password("StrongSiteGuard!99", pw_hash) is True
    assert verify_password("wrong-password", pw_hash) is False
    assert verify_password("StrongSiteGuard!99", "not-a-valid-hash") is False


def test_jwt_rejects_tampered_expired_and_wrong_issuer():
    token, jti, _ = create_access_token("alice", role="supervisor")
    claims = decode_access_token(token)
    assert claims["sub"] == "alice"
    assert claims["jti"] == jti
    assert claims["iss"] == settings.JWT_ISSUER
    assert claims["aud"] == settings.JWT_AUDIENCE

    # Tampered signature
    tampered = token[:-4] + "XXXX"
    with pytest.raises(HTTPException) as exc:
        decode_access_token(tampered)
    assert exc.value.status_code == 401

    # Expired token
    now = datetime.now(UTC)
    expired = jwt.encode(
        {
            "sub": "alice",
            "role": "supervisor",
            "jti": "expired1",
            "iss": settings.JWT_ISSUER,
            "aud": settings.JWT_AUDIENCE,
            "iat": now - timedelta(hours=2),
            "exp": now - timedelta(minutes=5),
        },
        settings.effective_jwt_secret,
        algorithm="HS256",
    )
    with pytest.raises(HTTPException):
        decode_access_token(expired)

    # Wrong issuer
    wrong_iss = jwt.encode(
        {
            "sub": "alice",
            "role": "admin",
            "jti": "wrongiss",
            "iss": "evil-issuer",
            "aud": settings.JWT_AUDIENCE,
            "iat": now,
            "exp": now + timedelta(minutes=10),
        },
        settings.effective_jwt_secret,
        algorithm="HS256",
    )
    with pytest.raises(HTTPException):
        decode_access_token(wrong_iss)


def test_production_config_fails_closed():
    insecure_auth_off = Settings(
        APP_ENV="prod",
        AUTH_ENABLED=False,
        JWT_SECRET_KEY="x" * 40,
        COOKIE_SECURE=True,
    )
    with pytest.raises(RuntimeError, match="AUTH_ENABLED"):
        validate_security_config(insecure_auth_off)

    weak_secret = Settings(
        APP_ENV="prod",
        AUTH_ENABLED=True,
        JWT_SECRET_KEY="change-me",
        COOKIE_SECURE=True,
    )
    with pytest.raises(RuntimeError, match="JWT_SECRET_KEY"):
        validate_security_config(weak_secret)

    wildcard_cors = Settings(
        APP_ENV="prod",
        AUTH_ENABLED=True,
        JWT_SECRET_KEY="A_very_strong_random_secret_key_for_prod_123456",
        COOKIE_SECURE=True,
        CORS_ALLOWED_ORIGINS="*",
    )
    with pytest.raises(RuntimeError, match="Wildcard CORS"):
        validate_security_config(wildcard_cors)

    valid_prod = Settings(
        APP_ENV="prod",
        AUTH_ENABLED=True,
        JWT_SECRET_KEY="A_very_strong_random_secret_key_for_prod_123456",
        COOKIE_SECURE=True,
        CORS_ALLOWED_ORIGINS="https://safety.example.com",
    )
    validate_security_config(valid_prod)


def test_ssrf_and_uri_redaction():
    assert redact_uri("rtsp://camuser:SuperSecret!@203.0.113.10:554/stream") == (
        "rtsp://***:***@203.0.113.10:554/stream"
    )
    # Public IP RTSP passes
    assert validate_camera_source("rtsp", "rtsp://203.0.113.10:554/live") == "rtsp://203.0.113.10:554/live"

    # Cloud metadata, loopback, private LAN, and wrong protocols blocked
    for bad in (
        "rtsp://169.254.169.254/latest/meta-data",
        "rtsp://127.0.0.1:6379/0",
        "rtsp://10.0.0.5/stream",
        "rtsp://192.168.1.50/cam",
        "http://203.0.113.10/video",
        "file:///etc/passwd",
    ):
        with pytest.raises(ValueError):
            validate_camera_source("rtsp", bad)

    # Media file path traversal blocked
    with pytest.raises(ValueError):
        validate_camera_source("file", "../../pyproject.toml")

    # Allowed asset file passes
    assert validate_camera_source("file", "test_assets/sample.avi") == "test_assets/sample.avi"

    # Invalid webcam index blocked
    with pytest.raises(ValueError):
        validate_camera_source("webcam", "999")


def test_safe_resolve_under_blocks_traversal():
    with pytest.raises(HTTPException) as exc:
        safe_resolve_under("violation_frames", "../../pyproject.toml")
    assert exc.value.status_code == 404
