from __future__ import annotations

import asyncio
import os
import socket
import time

import cv2
import numpy as np

from app.camera.source import CameraSource, ProbeResult
from app.core.config import settings
from app.core.logging import get_logger
from app.core.url_validator import redact_uri, resolve_rtsp_endpoints

logger = get_logger(__name__)


def _tcp_preflight(url: str, timeout_seconds: float) -> tuple[bool, str | None]:
    """
    Validate DNS/SSRF rules right before dialing and verify TCP reachability
    with bounded timeout so dead hosts fail fast without blocking FFmpeg threads.
    """
    try:
        endpoints = resolve_rtsp_endpoints(url)
    except ValueError as exc:
        return False, str(exc)

    if not endpoints:
        return False, "No resolvable network endpoints returned for RTSP host."

    last_err = "TCP connection failed"
    for ip, port in endpoints:
        try:
            with socket.create_connection((ip, port), timeout=timeout_seconds):
                return True, None
        except OSError as exc:
            last_err = f"TCP connect timed out or refused on port {port} ({type(exc).__name__})"
    return False, last_err


class RTSPSource(CameraSource):
    source_kind = "rtsp"
    is_live = True

    def __init__(
        self,
        url: str,
        timeout_seconds: float | None = None,
        read_timeout_seconds: float | None = None,
    ) -> None:
        super().__init__()
        self.url = url
        self.timeout_seconds = float(timeout_seconds or settings.CAMERA_CONNECT_TIMEOUT_SECONDS)
        self.read_timeout_seconds = float(read_timeout_seconds or settings.CAMERA_READ_TIMEOUT_SECONDS)
        self._cap: cv2.VideoCapture | None = None

    def _open_sync(self) -> tuple[bool, str | None, dict]:
        ok_tcp, tcp_err = _tcp_preflight(self.url, self.timeout_seconds)
        if not ok_tcp:
            return False, tcp_err or "Network host unreachable.", {}

        # Force TCP RTSP transport where supported by OpenCV FFmpeg backend to reduce UDP packet loss
        prev_opts = os.environ.get("OPENCV_FFMPEG_CAPTURE_OPTIONS")
        os.environ["OPENCV_FFMPEG_CAPTURE_OPTIONS"] = (
            f"rtsp_transport;tcp|stimeout;{int(self.timeout_seconds * 1_000_000)}"
        )
        cap: cv2.VideoCapture | None = None
        try:
            cap = cv2.VideoCapture(self.url, cv2.CAP_FFMPEG)
            if not cap.isOpened():
                cap.release()
                cap = cv2.VideoCapture(self.url)

            if cap.isOpened():
                cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
                if hasattr(cv2, "CAP_PROP_OPEN_TIMEOUT_MSEC"):
                    cap.set(cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, int(self.timeout_seconds * 1000))
                if hasattr(cv2, "CAP_PROP_READ_TIMEOUT_MSEC"):
                    cap.set(cv2.CAP_PROP_READ_TIMEOUT_MSEC, int(self.read_timeout_seconds * 1000))
                meta = {
                    "width": int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0) or None,
                    "height": int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0) or None,
                    "fps": round(float(cap.get(cv2.CAP_PROP_FPS) or 0.0), 2) or None,
                }
                self._cap = cap
                return True, None, meta

            cap.release()
            return False, "RTSP server accepted TCP, but stream failed to initialize (check path/credentials).", {}
        except Exception as exc:
            if cap is not None:
                cap.release()
            return False, f"Failed to initialize RTSP capture ({type(exc).__name__}).", {}
        finally:
            if prev_opts is None:
                os.environ.pop("OPENCV_FFMPEG_CAPTURE_OPTIONS", None)
            else:
                os.environ["OPENCV_FFMPEG_CAPTURE_OPTIONS"] = prev_opts

    async def connect(self) -> bool:
        self.last_error = None
        safe_url = redact_uri(self.url)
        try:
            ok, err, meta = await asyncio.wait_for(
                asyncio.to_thread(self._open_sync),
                timeout=self.timeout_seconds + 2.0,
            )
        except TimeoutError:
            self.last_error = f"RTSP connection timed out after {self.timeout_seconds:.1f}s."
            logger.error("RTSP connect timeout (%s)", safe_url)
            return False

        if not ok:
            self.last_error = err or "Cannot open RTSP stream."
            logger.error("Cannot open RTSP stream %s: %s", safe_url, self.last_error)
            return False

        self.metadata = meta
        logger.info("RTSP stream opened: %s", safe_url)
        return True

    async def read_frame(self) -> np.ndarray | None:
        if self._cap is None or not self._cap.isOpened():
            return None
        try:
            ret, frame = await asyncio.wait_for(
                asyncio.to_thread(self._cap.read),
                timeout=self.read_timeout_seconds + 1.0,
            )
        except TimeoutError:
            self.last_error = f"Timed out reading frame from RTSP stream ({self.read_timeout_seconds:.1f}s)."
            return None
        if not ret or frame is None:
            self.last_error = "RTSP stream stopped returning frames."
            return None
        return frame

    async def release(self) -> None:
        if self._cap is not None:
            cap = self._cap
            self._cap = None
            await asyncio.to_thread(cap.release)

    @property
    def is_open(self) -> bool:
        return self._cap is not None and self._cap.isOpened()

    async def probe(self) -> ProbeResult:
        t0 = time.perf_counter()
        ok = await self.connect()
        if not ok:
            await self.release()
            return ProbeResult(
                reachable=False,
                status="offline",
                latency_ms=round((time.perf_counter() - t0) * 1000.0, 1),
                message=self.last_error or "RTSP stream unreachable.",
            )
        try:
            frame = await self.read_frame()
            latency = round((time.perf_counter() - t0) * 1000.0, 1)
            if frame is None:
                return ProbeResult(
                    reachable=False,
                    status="error",
                    latency_ms=latency,
                    message=self.last_error or "Connected to RTSP port, but failed to decode a video frame.",
                    metadata=dict(self.metadata),
                )
            h, w = frame.shape[:2]
            return ProbeResult(
                reachable=True,
                status="online",
                latency_ms=latency,
                message="RTSP stream verified and frame decoded.",
                width=w,
                height=h,
                fps=self.metadata.get("fps"),
                metadata=dict(self.metadata),
            )
        finally:
            await self.release()
