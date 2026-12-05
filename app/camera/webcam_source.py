from __future__ import annotations

import asyncio
import sys
from typing import Any

import cv2
import numpy as np

from app.camera.source import CameraSource
from app.core.logging import get_logger

logger = get_logger(__name__)


def _open_webcam_capture(index: int) -> cv2.VideoCapture:
    if sys.platform.startswith("win") and hasattr(cv2, "CAP_DSHOW"):
        cap = cv2.VideoCapture(index, cv2.CAP_DSHOW)
        if cap.isOpened():
            return cap
        cap.release()
    return cv2.VideoCapture(index)


def discover_local_webcams_sync(
    max_index: int = 5,
    busy_indices: set[int] | None = None,
) -> list[dict[str, Any]]:
    """
    Safely enumerate locally attached OpenCV webcam indices on the server host.

    Never opens devices already held by active ``WebcamSource`` instances so running
    streams are undisturbed.
    """
    busy = busy_indices or set()
    devices: list[dict[str, Any]] = []
    for idx in range(0, max_index + 1):
        if idx in busy:
            devices.append(
                {
                    "index": idx,
                    "name": f"Host Webcam #{idx} (Active)",
                    "source_type": "webcam",
                    "source_uri": str(idx),
                    "available": True,
                    "in_use": True,
                    "width": None,
                    "height": None,
                }
            )
            continue

        cap: cv2.VideoCapture | None = None
        try:
            cap = _open_webcam_capture(idx)
            if not cap.isOpened():
                continue
            ret, frame = cap.read()
            width = int(frame.shape[1]) if (ret and frame is not None) else (int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0) or None)
            height = int(frame.shape[0]) if (ret and frame is not None) else (int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0) or None)
            devices.append(
                {
                    "index": idx,
                    "name": f"Host Webcam #{idx}",
                    "source_type": "webcam",
                    "source_uri": str(idx),
                    "available": bool(ret and frame is not None),
                    "in_use": False,
                    "width": width,
                    "height": height,
                }
            )
        except Exception:
            continue
        finally:
            if cap is not None:
                cap.release()
    return devices


class WebcamSource(CameraSource):
    source_kind = "webcam"
    is_live = True

    def __init__(self, index: int = 0) -> None:
        super().__init__()
        self.index = index
        self._cap: cv2.VideoCapture | None = None

    def _connect_sync(self) -> tuple[bool, str | None, dict]:
        cap = _open_webcam_capture(self.index)
        if not cap.isOpened():
            cap.release()
            return False, f"No accessible host webcam found at device index {self.index}.", {}
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        meta = {
            "width": int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0) or None,
            "height": int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0) or None,
            "fps": round(float(cap.get(cv2.CAP_PROP_FPS) or 0.0), 2) or None,
        }
        self._cap = cap
        return True, None, meta

    async def connect(self) -> bool:
        self.last_error = None
        ok, err, meta = await asyncio.to_thread(self._connect_sync)
        if not ok:
            self.last_error = err
            logger.error("Cannot open webcam index %d: %s", self.index, err)
            return False
        self.metadata = meta
        logger.info("Webcam %d opened", self.index)
        return True

    async def read_frame(self) -> np.ndarray | None:
        if self._cap is None or not self._cap.isOpened():
            return None
        ret, frame = await asyncio.to_thread(self._cap.read)
        if not ret or frame is None:
            self.last_error = f"Webcam index {self.index} failed to deliver frame."
            return None
        return frame

    async def release(self) -> None:
        if self._cap is not None:
            cap = self._cap
            self._cap = None
            await asyncio.to_thread(cap.release)
            logger.info("Webcam %d released", self.index)

    @property
    def is_open(self) -> bool:
        return self._cap is not None and self._cap.isOpened()
