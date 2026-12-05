from __future__ import annotations

import asyncio
from unittest.mock import MagicMock

import numpy as np
import pytest

from app.camera.manager import CameraManager
from app.camera.source import CameraSource
from app.core.config import settings
from app.core.crypto import (
    decrypt_camera_credentials,
    decrypt_secret,
    encrypt_camera_credentials,
    encrypt_secret,
    format_rtsp_display_uri,
    inject_rtsp_credentials,
    split_rtsp_credentials,
)
from app.core.url_validator import validate_camera_source


class _FakeCameraSource(CameraSource):
    """Deterministic in-memory CameraSource for multi-camera concurrency & reconnect tests."""

    source_kind = "rtsp"
    is_live = True

    def __init__(self, fail_after: int | None = None, reconnect_ok: bool = True) -> None:
        super().__init__()
        self._open = False
        self.released_count = 0
        self.read_count = 0
        self.fail_after = fail_after
        self.reconnect_ok = reconnect_ok

    async def connect(self) -> bool:
        self._open = True
        return True

    async def read_frame(self) -> np.ndarray | None:
        if not self._open:
            return None
        self.read_count += 1
        if self.fail_after is not None and self.read_count > self.fail_after:
            return None
        return np.zeros((240, 320, 3), dtype=np.uint8)

    async def reconnect(self) -> bool:
        if not self.reconnect_ok:
            self.last_error = "Simulated persistent link loss"
            return False
        self.fail_after = None
        self._open = True
        return True

    async def release(self) -> None:
        if self._open:
            self.released_count += 1
        self._open = False

    @property
    def is_open(self) -> bool:
        return self._open


def test_credential_encryption_roundtrip_and_tamper_detection(monkeypatch):
    monkeypatch.setattr(settings, "CAMERA_CREDENTIALS_KEY", "test-master-camera-key-material-32")

    enc = encrypt_secret("SuperSecretCamPass!99")
    assert enc.startswith("enc:v1:")
    assert "SuperSecretCamPass" not in enc
    assert decrypt_secret(enc) == "SuperSecretCamPass!99"

    # Tampered ciphertext/tag must fail integrity check
    parts = enc.split(":")
    tampered = ":".join(parts[:-1] + ["AAAA" + parts[-1][4:]])
    with pytest.raises(ValueError):
        decrypt_secret(tampered)

    blob = encrypt_camera_credentials("siteop", "CamP@ss#1")
    assert blob is not None
    assert "CamP@ss#1" not in blob
    assert decrypt_camera_credentials(blob) == ("siteop", "CamP@ss#1")


def test_rtsp_credential_splitting_formatting_and_injection():
    clean, user, pw = split_rtsp_credentials("rtsp://camuser:Sec%21Pass@198.51.100.12:554/live?hd=1")
    assert clean == "rtsp://198.51.100.12:554/live?hd=1"
    assert user == "camuser"
    assert pw == "Sec!Pass"

    masked = format_rtsp_display_uri(clean, has_credentials=True)
    assert masked == "rtsp://***:***@198.51.100.12:554/live?hd=1"

    restored = inject_rtsp_credentials(clean, user, pw)
    assert "camuser:Sec%21Pass@198.51.100.12:554" in restored


def test_ssrf_and_source_type_policy_checks(monkeypatch):
    monkeypatch.setattr(settings, "ALLOW_PRIVATE_RTSP_HOSTS", False)
    monkeypatch.setattr(settings, "ALLOWED_RTSP_HOSTS", "192.168.10.50")

    # Forbidden metadata IP blocked even if private LAN allowed
    with pytest.raises(ValueError):
        validate_camera_source("rtsp", "rtsp://169.254.169.254/latest")

    # Control characters rejected
    with pytest.raises(ValueError):
        validate_camera_source("rtsp", "rtsp://203.0.113.10/live\r\ninject")

    # Explicit host allowlist permits approved LAN camera while blocking others
    assert (
        validate_camera_source("rtsp", "rtsp://192.168.10.50:554/h264")
        == "rtsp://192.168.10.50:554/h264"
    )
    with pytest.raises(ValueError):
        validate_camera_source("rtsp", "rtsp://192.168.10.51:554/h264")


async def test_multi_camera_manager_lifecycle_isolation_and_limits(monkeypatch):
    monkeypatch.setattr(settings, "MAX_ACTIVE_CAMERAS", 2)
    monkeypatch.setattr(settings, "CAMERA_MAX_FPS", 30.0)
    monkeypatch.setattr(settings, "ENABLE_TRACKING", False)

    detector = MagicMock()
    detector.detect.return_value = []
    detector.backend_used = "onnxruntime"

    manager = CameraManager(detector, pose_estimator=None)
    sources = {
        1: _FakeCameraSource(),
        2: _FakeCameraSource(),
        3: _FakeCameraSource(),
    }
    monkeypatch.setattr(manager, "_build_source", lambda st, uri, **kw: sources[int(uri)])

    try:
        assert await manager.start_camera(1, "rtsp", "1") is True
        # Duplicate start for camera 1 must be rejected cleanly
        assert await manager.start_camera(1, "rtsp", "1") is False
        assert await manager.start_camera(2, "rtsp", "2") is True
        # Third concurrent camera hits MAX_ACTIVE_CAMERAS=2
        assert await manager.start_camera(3, "rtsp", "3") is False
        assert manager.get_camera_status(3)["operational_status"] == "error"

        # Wait briefly for frames & bounded thumbnails
        for _ in range(25):
            if manager.get_latest_frame(1) and manager.get_snapshot(2):
                break
            await asyncio.sleep(0.05)

        assert manager.is_running(1)
        assert manager.is_running(2)
        assert manager.get_latest_frame(1) is not None
        assert manager.get_snapshot(2) is not None

        # Stopping camera 1 must NOT stop camera 2, and must release source 1
        assert await manager.stop_camera(1) is True
        assert not manager.is_running(1)
        assert sources[1].released_count >= 1
        assert manager.is_running(2)
    finally:
        await manager.stop()
        assert sources[2].released_count >= 1


async def test_camera_reconnect_and_offline_transition(monkeypatch):
    monkeypatch.setattr(settings, "CAMERA_RECONNECT_MAX_ATTEMPTS", 2)
    monkeypatch.setattr(settings, "CAMERA_RECONNECT_BACKOFF_SECONDS", 0.02)
    monkeypatch.setattr(settings, "CAMERA_MAX_FPS", 30.0)
    monkeypatch.setattr(settings, "ENABLE_TRACKING", False)

    detector = MagicMock()
    detector.detect.return_value = []
    detector.backend_used = "pytorch"
    manager = CameraManager(detector, pose_estimator=None)

    failing_src = _FakeCameraSource(fail_after=1, reconnect_ok=False)
    recovering_src = _FakeCameraSource(fail_after=1, reconnect_ok=True)
    mapping = {"fail": failing_src, "recover": recovering_src}
    monkeypatch.setattr(manager, "_build_source", lambda st, uri, **kw: mapping[uri])

    try:
        assert await manager.start_camera(10, "rtsp", "fail") is True
        assert await manager.start_camera(11, "rtsp", "recover") is True

        for _ in range(40):
            if not manager.is_running(10) and recovering_src.read_count >= 3:
                break
            await asyncio.sleep(0.05)

        st_fail = manager.get_camera_status(10)
        assert st_fail["is_running"] is False
        assert st_fail["operational_status"] == "offline"
        assert manager.is_running(11) is True
        assert manager.get_camera_status(11)["operational_status"] == "online"
    finally:
        await manager.stop()
