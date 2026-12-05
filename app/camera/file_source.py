from __future__ import annotations

import asyncio

import cv2
import numpy as np

from app.camera.source import CameraSource
from app.core.logging import get_logger

logger = get_logger(__name__)


class FileSource(CameraSource):
    source_kind = "file"
    is_live = False

    def __init__(self, path: str, loop_video: bool = True, is_demo: bool = False) -> None:
        super().__init__()
        self.path = path
        self.loop_video = loop_video
        self.is_demo = is_demo
        self.source_kind = "demo" if is_demo else "file"
        self._cap: cv2.VideoCapture | None = None

    def _connect_sync(self) -> tuple[bool, str | None, dict]:
        cap = cv2.VideoCapture(self.path)
        if not cap.isOpened():
            cap.release()
            return False, f"Cannot open prerecorded video source: {self.path}", {}
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
        frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0) or None
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0) or None
        duration = round(frame_count / fps, 2) if (fps > 0 and frame_count > 0) else None
        meta = {
            "width": width,
            "height": height,
            "fps": round(fps, 2) if fps > 0 else None,
            "frame_count": frame_count if frame_count > 0 else None,
            "duration_seconds": duration,
            "prerecorded": True,
            "is_demo": self.is_demo,
            "loop_video": self.loop_video,
        }
        self._cap = cap
        return True, None, meta

    async def connect(self) -> bool:
        self.last_error = None
        ok, err, meta = await asyncio.to_thread(self._connect_sync)
        if not ok:
            self.last_error = err
            logger.error("Cannot open video file: %s", self.path)
            return False
        self.metadata = meta
        logger.info("Video file opened: %s", self.path)
        return True

    def _read_sync(self) -> tuple[bool, np.ndarray | None]:
        assert self._cap is not None
        ret, frame = self._cap.read()
        if not ret and self.loop_video:
            self._cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            ret, frame = self._cap.read()
        return ret, frame if ret else None

    async def read_frame(self) -> np.ndarray | None:
        if self._cap is None or not self._cap.isOpened():
            return None
        ret, frame = await asyncio.to_thread(self._read_sync)
        if not ret or frame is None:
            self.last_error = "Reached end of video stream or failed to decode frame."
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
