from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Literal

import numpy as np

OperationalStatus = Literal[
    "configured",
    "connecting",
    "online",
    "reconnecting",
    "offline",
    "stopped",
    "error",
]


@dataclass
class ProbeResult:
    reachable: bool
    status: OperationalStatus
    message: str
    latency_ms: float | None = None
    width: int | None = None
    height: int | None = None
    fps: float | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


class CameraSource(ABC):
    """Abstract base class for SiteGuard video capture sources."""

    source_kind: str = "generic"
    is_live: bool = True

    def __init__(self) -> None:
        self.last_error: str | None = None
        self.metadata: dict[str, Any] = {}

    @abstractmethod
    async def connect(self) -> bool: ...

    @abstractmethod
    async def read_frame(self) -> np.ndarray | None: ...

    @abstractmethod
    async def release(self) -> None: ...

    @property
    @abstractmethod
    def is_open(self) -> bool: ...

    async def check_connection(self) -> bool:
        return self.is_open

    async def reconnect(self) -> bool:
        await self.release()
        return await self.connect()

    def get_status(self) -> dict[str, Any]:
        return {
            "source_kind": self.source_kind,
            "is_live": self.is_live,
            "is_open": self.is_open,
            "last_error": self.last_error,
            "metadata": dict(self.metadata),
        }

    async def probe(self) -> ProbeResult:
        """Non-destructively verify source connectivity and frame readability."""
        import time

        t0 = time.perf_counter()
        try:
            ok = await self.connect()
            if not ok:
                return ProbeResult(
                    reachable=False,
                    status="offline",
                    latency_ms=round((time.perf_counter() - t0) * 1000.0, 1),
                    message=self.last_error or "Could not open camera source.",
                )
            frame = await self.read_frame()
            latency = round((time.perf_counter() - t0) * 1000.0, 1)
            if frame is None:
                return ProbeResult(
                    reachable=False,
                    status="error",
                    latency_ms=latency,
                    message=self.last_error or "Connected to source, but no decodable video frame arrived.",
                    metadata=dict(self.metadata),
                )
            h, w = frame.shape[:2]
            return ProbeResult(
                reachable=True,
                status="online",
                latency_ms=latency,
                message="Connection verified and frame decoded successfully.",
                width=w,
                height=h,
                fps=self.metadata.get("fps"),
                metadata=dict(self.metadata),
            )
        finally:
            await self.release()
