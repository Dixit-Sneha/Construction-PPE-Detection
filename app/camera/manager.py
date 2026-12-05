from __future__ import annotations

import asyncio
import concurrent.futures
import contextlib
import json
import os
import threading
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime

import cv2
import numpy as np

from app.camera.source import CameraSource, OperationalStatus, ProbeResult
from app.core.config import settings
from app.core.crypto import decrypt_camera_credentials, inject_rtsp_credentials
from app.core.detector import Detection, PPEDetector
from app.core.frame_annotator import annotate_frame
from app.core.logging import get_logger
from app.core.pose import Pose, PoseEstimator
from app.core.ppe_assigner import PersonStatus, PPEStatusSmoother, analyze_persons
from app.core.safety_zones import HAZARD_CLASSES, PolygonZone
from app.core.tracker import IoUTracker
from app.core.url_validator import redact_uri
from app.core.violation_checker import ViolationChecker

logger = get_logger(__name__)


@dataclass
class _CameraEntry:
    camera_id: int
    source: CameraSource
    source_type: str = "file"
    is_demo: bool = False
    is_live: bool = True
    task: asyncio.Task | None = None
    latest_frame: bytes | None = None  # Full annotated JPEG for MJPEG stream
    preview_frame: bytes | None = None  # Bounded lightweight JPEG for fleet grid thumbnails
    latest_counts: dict = field(default_factory=dict)
    alert_sent_until: float = 0.0
    tracker: IoUTracker | None = None
    smoother: PPEStatusSmoother | None = None
    zones: list[PolygonZone] = field(default_factory=list)
    operational_status: OperationalStatus = "configured"
    last_error: str | None = None
    last_connected_at: datetime | None = None
    reconnect_attempts: int = 0
    frames_processed: int = 0
    started_at: float = field(default_factory=time.time)


class CameraManager:
    def __init__(self, detector: PPEDetector, pose_estimator: PoseEstimator | None = None) -> None:
        self.detector = detector
        self.pose_estimator = pose_estimator
        self._entries: dict[int, _CameraEntry] = {}
        self._status_cache: dict[int, dict] = {}
        self._checker = ViolationChecker(
            cooldown_seconds=settings.ALERT_COOLDOWN_SECONDS,
            persist_seconds=settings.VIOLATION_PERSIST_SECONDS,
            required_ppe=settings.required_ppe_set,
        )
        self._ws_subscribers: dict[int, list[asyncio.Queue]] = {}
        self._infer_lock = threading.Lock()
        self._infer_executor = concurrent.futures.ThreadPoolExecutor(
            max_workers=max(1, settings.MAX_INFERENCE_WORKERS),
            thread_name_prefix="siteguard-infer",
        )
        self._io_executor = concurrent.futures.ThreadPoolExecutor(
            max_workers=max(2, settings.MAX_ACTIVE_CAMERAS),
            thread_name_prefix="siteguard-io",
        )

    def _build_source(
        self,
        source_type: str,
        source_uri: str,
        *,
        timeout_seconds: float | None = None,
        is_demo: bool = False,
        encrypted_credentials: str | None = None,
    ) -> CameraSource:
        runtime_uri = source_uri
        if source_type == "rtsp" and encrypted_credentials:
            username, password = decrypt_camera_credentials(encrypted_credentials)
            runtime_uri = inject_rtsp_credentials(source_uri, username, password)

        if source_type == "webcam":
            from app.camera.webcam_source import WebcamSource

            return WebcamSource(int(runtime_uri))
        if source_type == "rtsp":
            from app.camera.rtsp_source import RTSPSource

            return RTSPSource(runtime_uri, timeout_seconds=timeout_seconds)
        if source_type == "file":
            from app.camera.file_source import FileSource

            return FileSource(runtime_uri, is_demo=is_demo)
        raise ValueError(f"Unknown source_type: {source_type!r}")

    async def start(self) -> None:
        """Restore active cameras from DB on startup."""
        try:
            from sqlalchemy import select

            from app.db.models import Camera
            from app.db.session import AsyncSessionLocal

            async with AsyncSessionLocal() as session:
                result = await session.execute(
                    select(Camera).where(Camera.is_active == True, Camera.enabled == True)  # noqa: E712
                )
                cameras = result.scalars().all()
                for cam in cameras[: settings.MAX_ACTIVE_CAMERAS]:
                    try:
                        ok = await self.start_camera(
                            cam.id,
                            cam.source_type,
                            cam.source_uri,
                            timeout_seconds=getattr(cam, "timeout_seconds", None),
                            is_demo=getattr(cam, "is_demo", False),
                            encrypted_credentials=getattr(cam, "encrypted_credentials", None),
                        )
                        if not ok:
                            await self._persist_camera_status(
                                cam.id,
                                is_active=False,
                                operational_status="offline",
                                last_error="Source unreachable on startup restore.",
                            )
                    except Exception as exc:
                        logger.warning("Startup restore failed for camera %d: %s", cam.id, exc)
                        await self._persist_camera_status(
                            cam.id,
                            is_active=False,
                            operational_status="error",
                            last_error=f"Startup failed: {type(exc).__name__}",
                        )
        except Exception as exc:
            logger.warning("Could not restore active cameras from DB: %s", exc)

    async def stop(self) -> None:
        for entry in list(self._entries.values()):
            if entry.task:
                entry.task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await entry.task
            await entry.source.release()
        self._entries.clear()
        self._ws_subscribers.clear()
        self._infer_executor.shutdown(wait=False, cancel_futures=True)
        self._io_executor.shutdown(wait=False, cancel_futures=True)

    async def _persist_camera_status(
        self,
        camera_id: int,
        *,
        is_active: bool | None = None,
        operational_status: str | None = None,
        last_error: str | None = ...,
        last_connected_at: datetime | None = None,
    ) -> None:
        try:
            from app.db.models import Camera
            from app.db.session import AsyncSessionLocal

            async with AsyncSessionLocal() as session:
                cam = await session.get(Camera, camera_id)
                if cam is None:
                    return
                if is_active is not None:
                    cam.is_active = is_active
                if operational_status is not None:
                    cam.operational_status = operational_status
                if last_error is not ...:
                    cam.last_error = last_error
                if last_connected_at is not None:
                    cam.last_connected_at = last_connected_at
                await session.commit()
        except Exception as exc:
            logger.debug("Skipping DB status sync for camera %d: %s", camera_id, exc)

    async def _load_camera_zones(self, camera_id: int) -> list[PolygonZone]:
        if not settings.ENABLE_DANGER_ZONES:
            return []
        try:
            from sqlalchemy import select

            from app.db.models import SafetyZone
            from app.db.session import AsyncSessionLocal

            async with AsyncSessionLocal() as session:
                res = await session.execute(
                    select(SafetyZone).where(
                        SafetyZone.camera_id == camera_id,
                        SafetyZone.is_active == True,  # noqa: E712
                    )
                )
                rows = res.scalars().all()
                zones: list[PolygonZone] = []
                for row in rows:
                    pts = [(float(p[0]), float(p[1])) for p in json.loads(row.polygon_json)]
                    zones.append(
                        PolygonZone(id=row.id, name=row.name, zone_type=row.zone_type, points=pts)
                    )
                return zones
        except Exception as exc:
            logger.debug("Could not load zones for camera %d: %s", camera_id, exc)
            return []

    async def refresh_zones(self, camera_id: int) -> None:
        entry = self._entries.get(camera_id)
        if entry is not None:
            entry.zones = await self._load_camera_zones(camera_id)

    def active_camera_count(self) -> int:
        return sum(1 for cid in self._entries if self.is_running(cid))

    def active_webcam_indices(self) -> set[int]:
        indices: set[int] = set()
        for cid, entry in self._entries.items():
            if self.is_running(cid) and entry.source_type == "webcam":
                idx = getattr(entry.source, "index", None)
                if isinstance(idx, int):
                    indices.add(idx)
        return indices

    async def test_connection(
        self,
        source_type: str,
        source_uri: str,
        *,
        timeout_seconds: float | None = None,
        is_demo: bool = False,
        encrypted_credentials: str | None = None,
    ) -> ProbeResult:
        try:
            source = self._build_source(
                source_type,
                source_uri,
                timeout_seconds=timeout_seconds,
                is_demo=is_demo,
                encrypted_credentials=encrypted_credentials,
            )
            return await source.probe()
        except Exception as exc:
            return ProbeResult(
                reachable=False,
                status="error",
                message=f"Connection test failed: {exc}",
            )

    async def _launch_camera(
        self,
        camera_id: int,
        source_type: str,
        source_uri: str,
        *,
        timeout_seconds: float | None = None,
        is_demo: bool = False,
        encrypted_credentials: str | None = None,
    ) -> bool:
        if (
            camera_id in self._entries
            and self._entries[camera_id].task
            and not self._entries[camera_id].task.done()
        ):
            logger.warning("Camera %d already running", camera_id)
            return False

        if self.active_camera_count() >= settings.MAX_ACTIVE_CAMERAS:
            err = f"Maximum concurrent camera limit ({settings.MAX_ACTIVE_CAMERAS}) reached."
            self._status_cache[camera_id] = {
                "operational_status": "error",
                "last_error": err,
                "is_running": False,
            }
            logger.warning("Cannot start camera %d: %s", camera_id, err)
            return False

        self._status_cache[camera_id] = {
            "operational_status": "connecting",
            "last_error": None,
            "is_running": False,
        }

        try:
            source = self._build_source(
                source_type,
                source_uri,
                timeout_seconds=timeout_seconds,
                is_demo=is_demo,
                encrypted_credentials=encrypted_credentials,
            )
        except Exception as exc:
            err = f"Invalid source configuration: {exc}"
            self._status_cache[camera_id] = {
                "operational_status": "error",
                "last_error": err,
                "is_running": False,
            }
            return False

        connected = await source.connect()
        if not connected:
            err = source.last_error or f"Could not connect to {redact_uri(source_uri)}"
            self._status_cache[camera_id] = {
                "operational_status": "offline",
                "last_error": err,
                "is_running": False,
            }
            return False

        now_utc = datetime.now(UTC)
        zones = await self._load_camera_zones(camera_id)
        entry = _CameraEntry(
            camera_id=camera_id,
            source=source,
            source_type=source_type,
            is_demo=is_demo,
            is_live=getattr(source, "is_live", source_type != "file"),
            zones=zones,
            operational_status="online",
            last_error=None,
            last_connected_at=now_utc,
        )
        if settings.ENABLE_TRACKING:
            entry.tracker = IoUTracker(
                iou_threshold=settings.TRACK_IOU_THRESHOLD,
                max_age=settings.TRACK_MAX_AGE,
                min_hits=settings.TRACK_MIN_HITS,
            )
            entry.smoother = PPEStatusSmoother(window=settings.PPE_SMOOTHING_WINDOW)

        self._entries[camera_id] = entry
        self._status_cache[camera_id] = {
            "operational_status": "online",
            "last_error": None,
            "last_connected_at": now_utc,
            "is_running": True,
        }
        entry.task = asyncio.create_task(
            self._process_loop(entry), name=f"camera-{camera_id}"
        )
        logger.info("Camera %d processing started (zones=%d, type=%s)", camera_id, len(zones), source_type)
        return True

    async def start_camera(
        self,
        camera_id: int,
        source_type: str,
        source_uri: str,
        *,
        timeout_seconds: float | None = None,
        is_demo: bool = False,
        encrypted_credentials: str | None = None,
    ) -> bool:
        return await self._launch_camera(
            camera_id,
            source_type,
            source_uri,
            timeout_seconds=timeout_seconds,
            is_demo=is_demo,
            encrypted_credentials=encrypted_credentials,
        )

    async def stop_camera(self, camera_id: int) -> bool:
        entry = self._entries.get(camera_id)
        if entry is None:
            self._status_cache[camera_id] = {
                "operational_status": "stopped",
                "last_error": None,
                "is_running": False,
            }
            return False
        if entry.task:
            entry.task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await entry.task
        await entry.source.release()
        self._entries.pop(camera_id, None)
        self._checker.reset(camera_id)
        self._status_cache[camera_id] = {
            "operational_status": "stopped",
            "last_error": None,
            "last_connected_at": entry.last_connected_at,
            "is_running": False,
        }
        logger.info("Camera %d stopped", camera_id)
        return True

    def _infer(self, frame: np.ndarray) -> tuple[list[Detection], list[Pose], float]:
        t0 = time.perf_counter()
        with self._infer_lock:
            detections = self.detector.detect(frame)
            poses = self.pose_estimator.estimate(frame) if self.pose_estimator else []
        inf_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        return detections, poses, inf_ms

    def _encode_jpegs(self, annotated: np.ndarray) -> tuple[bytes, bytes]:
        main_img = cv2.resize(annotated, (640, 480))
        _, full_jpeg = cv2.imencode(".jpg", main_img, [cv2.IMWRITE_JPEG_QUALITY, 75])
        prev_img = cv2.resize(
            annotated,
            (settings.PREVIEW_WIDTH, settings.PREVIEW_HEIGHT),
        )
        _, prev_jpeg = cv2.imencode(
            ".jpg",
            prev_img,
            [cv2.IMWRITE_JPEG_QUALITY, settings.PREVIEW_JPEG_QUALITY],
        )
        return full_jpeg.tobytes(), prev_jpeg.tobytes()

    async def _handle_reconnect(self, entry: _CameraEntry) -> bool:
        max_attempts = max(0, settings.CAMERA_RECONNECT_MAX_ATTEMPTS)
        for attempt in range(1, max_attempts + 1):
            entry.reconnect_attempts = attempt
            entry.operational_status = "reconnecting"
            entry.last_error = f"Reconnecting (attempt {attempt}/{max_attempts})..."
            backoff = min(30.0, settings.CAMERA_RECONNECT_BACKOFF_SECONDS * (2 ** (attempt - 1)))
            await asyncio.sleep(backoff)

            ok = await entry.source.reconnect()
            if ok:
                entry.operational_status = "online"
                entry.last_error = None
                entry.last_connected_at = datetime.now(UTC)
                entry.reconnect_attempts = 0
                logger.info("Camera %d reconnected on attempt %d", entry.camera_id, attempt)
                await self._persist_camera_status(
                    entry.camera_id,
                    operational_status="online",
                    last_error=None,
                    last_connected_at=entry.last_connected_at,
                )
                return True

        entry.operational_status = "offline"
        entry.last_error = (
            entry.source.last_error
            or f"Stream disconnected after {max_attempts} reconnect attempts."
        )
        await self._persist_camera_status(
            entry.camera_id,
            is_active=False,
            operational_status="offline",
            last_error=entry.last_error,
        )
        return False

    async def _process_loop(self, entry: _CameraEntry) -> None:
        from app.alerts.db_handler import DatabaseHandler
        from app.alerts.dispatcher import AlertDispatcher
        from app.alerts.email_handler import EmailHandler
        from app.alerts.webhook_handler import WebhookHandler

        handlers = [DatabaseHandler()]
        if settings.SENDER_EMAIL:
            handlers.append(EmailHandler())
        if settings.WEBHOOK_URL:
            handlers.append(WebhookHandler(settings.WEBHOOK_URL))
        dispatcher = AlertDispatcher(handlers)

        camera_id = entry.camera_id
        loop = asyncio.get_running_loop()
        required_ppe = settings.required_ppe_set
        min_frame_interval = 1.0 / max(1.0, settings.CAMERA_MAX_FPS)

        try:
            while True:
                tick_start = time.perf_counter()
                frame = await entry.source.read_frame()
                if frame is None:
                    reconnected = await self._handle_reconnect(entry)
                    if not reconnected:
                        break
                    continue

                if entry.operational_status != "online":
                    entry.operational_status = "online"
                    entry.last_error = None

                detections, poses, inference_ms = await loop.run_in_executor(
                    self._infer_executor, self._infer, frame
                )

                persons: list[PersonStatus] | None = None
                if entry.tracker is not None and entry.smoother is not None:
                    tracked = entry.tracker.update(
                        [d for d in detections if d.class_name == "Person"]
                    )
                    analyzed = analyze_persons(
                        tracked,
                        detections,
                        poses,
                        zones=entry.zones if settings.ENABLE_DANGER_ZONES else None,
                        frame_shape=frame.shape[:2],
                        proximity_ratio=settings.MACHINERY_PROXIMITY_RATIO,
                        check_proximity=settings.ENABLE_PROXIMITY_ALERTS,
                    )
                    persons = entry.smoother.update(analyzed)

                hardhat_count = sum(1 for d in detections if d.class_name == "Hardhat")
                vest_count = sum(1 for d in detections if d.class_name == "Safety Vest")
                mask_count = sum(1 for d in detections if d.class_name == "Mask")
                person_count = sum(1 for d in detections if d.class_name == "Person")
                machinery_count = sum(
                    1 for d in detections if d.class_name.lower() in HAZARD_CLASSES
                )

                fps = round(1000.0 / inference_ms, 1) if inference_ms > 0 else 0.0

                compliance_rate: float | None = None
                if persons:
                    compliance_rate = round(
                        sum(p.compliance_score(required_ppe) for p in persons) / len(persons), 1
                    )
                elif person_count > 0:
                    compliance_rate = round(min(100.0, (hardhat_count / person_count) * 100.0), 1)

                entry.frames_processed += 1
                entry.latest_counts = {
                    "camera_id": camera_id,
                    "hardhat_count": hardhat_count,
                    "vest_count": vest_count,
                    "mask_count": mask_count,
                    "person_count": person_count,
                    "machinery_count": machinery_count,
                    "total_detections": len(detections),
                    "compliance_rate": compliance_rate if compliance_rate is not None else 100.0,
                    "inference_ms": inference_ms,
                    "fps": fps,
                    "backend": getattr(self.detector, "backend_used", "pytorch"),
                    "operational_status": entry.operational_status,
                }
                if persons is not None and entry.tracker is not None:
                    entry.latest_counts.update({
                        "unique_person_count": entry.tracker.total_tracks,
                        "non_compliant_count": sum(1 for p in persons if not p.has_hardhat),
                        "zone_intrusions_count": sum(1 for p in persons if p.in_danger_zone),
                        "proximity_alerts_count": sum(1 for p in persons if p.near_machinery),
                        "persons": [
                            {
                                "track_id": p.track_id,
                                "has_hardhat": p.has_hardhat,
                                "has_vest": p.has_vest,
                                "has_mask": p.has_mask,
                                "in_danger_zone": p.in_danger_zone,
                                "violated_zones": p.violated_zones,
                                "near_machinery": p.near_machinery,
                                "has_pose": p.pose is not None,
                                "risk_level": p.risk_level,
                                "compliance_score": p.compliance_score(required_ppe),
                            }
                            for p in persons
                        ],
                    })

                if persons is not None:
                    violations = self._checker.check_tracks(camera_id, persons)
                else:
                    violation = self._checker.check(camera_id, detections)
                    violations = [violation] if violation is not None else []

                if violations:
                    frame_dir = os.path.join(settings.FRAMES_DIR, f"camera_{camera_id}")
                    os.makedirs(frame_dir, exist_ok=True)
                    fname = f"violation_{int(time.time() * 1000)}.jpg"
                    abs_frame_path = os.path.join(frame_dir, fname)
                    rel_frame_path = f"camera_{camera_id}/{fname}"
                    annotated_snap = annotate_frame(
                        frame,
                        detections,
                        hardhat_count,
                        vest_count,
                        person_count,
                        True,
                        persons=persons,
                        zones=entry.zones,
                        inference_ms=inference_ms,
                        compliance_rate=compliance_rate,
                    )
                    await loop.run_in_executor(
                        self._io_executor, cv2.imwrite, abs_frame_path, annotated_snap
                    )
                    entry.alert_sent_until = time.time() + 3.0
                    for violation in violations:
                        violation.frame_path = rel_frame_path
                        await dispatcher.dispatch(violation)

                show_alert = time.time() < entry.alert_sent_until
                annotated = annotate_frame(
                    frame,
                    detections,
                    hardhat_count,
                    vest_count,
                    person_count,
                    show_alert,
                    persons=persons,
                    zones=entry.zones,
                    inference_ms=inference_ms,
                    compliance_rate=compliance_rate,
                )
                full_bytes, prev_bytes = await loop.run_in_executor(
                    self._io_executor, self._encode_jpegs, annotated
                )
                entry.latest_frame = full_bytes
                entry.preview_frame = prev_bytes

                await self._broadcast(camera_id, entry.latest_counts)

                elapsed = time.perf_counter() - tick_start
                sleep_for = max(0.0, min_frame_interval - elapsed)
                await asyncio.sleep(sleep_for)

        except asyncio.CancelledError:
            pass
        except Exception as exc:
            entry.operational_status = "error"
            entry.last_error = f"Processing error: {type(exc).__name__}"
            logger.exception("Error in camera %d processing loop: %s", camera_id, exc)
            await self._persist_camera_status(
                camera_id,
                is_active=False,
                operational_status="error",
                last_error=entry.last_error,
            )
        finally:
            await entry.source.release()
            final_status = (
                "stopped"
                if entry.operational_status == "online"
                else entry.operational_status
            )
            self._status_cache[camera_id] = {
                "operational_status": final_status,
                "last_error": entry.last_error,
                "last_connected_at": entry.last_connected_at,
                "is_running": False,
            }
            if self._entries.get(camera_id) is entry:
                self._entries.pop(camera_id, None)

    async def _broadcast(self, camera_id: int, data: dict) -> None:
        queues = self._ws_subscribers.get(camera_id, [])
        for q in list(queues):
            if q.full():
                with contextlib.suppress(asyncio.QueueEmpty):
                    q.get_nowait()  # drop oldest telemetry packet so newest frame counts win
            with contextlib.suppress(asyncio.QueueFull):
                q.put_nowait(data)

    def subscribe(self, camera_id: int) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=max(1, settings.CAMERA_FRAME_QUEUE_SIZE * 5))
        self._ws_subscribers.setdefault(camera_id, []).append(q)
        return q

    def unsubscribe(self, camera_id: int, q: asyncio.Queue) -> None:
        subs = self._ws_subscribers.get(camera_id, [])
        if q in subs:
            subs.remove(q)

    def get_latest_frame(self, camera_id: int) -> bytes | None:
        entry = self._entries.get(camera_id)
        return entry.latest_frame if entry else None

    def get_snapshot(self, camera_id: int) -> bytes | None:
        entry = self._entries.get(camera_id)
        if not entry:
            return None
        return entry.preview_frame or entry.latest_frame

    def is_running(self, camera_id: int) -> bool:
        entry = self._entries.get(camera_id)
        return entry is not None and entry.task is not None and not entry.task.done()

    def get_camera_status(self, camera_id: int) -> dict:
        entry = self._entries.get(camera_id)
        if entry is not None and entry.task is not None and not entry.task.done():
            return {
                "is_running": True,
                "operational_status": entry.operational_status,
                "last_error": entry.last_error,
                "last_connected_at": entry.last_connected_at,
                "reconnect_attempts": entry.reconnect_attempts,
                "frames_processed": entry.frames_processed,
                "is_live": entry.is_live,
                "latest_counts": dict(entry.latest_counts),
            }
        cached = self._status_cache.get(camera_id, {})
        return {
            "is_running": False,
            "operational_status": cached.get("operational_status"),
            "last_error": cached.get("last_error"),
            "last_connected_at": cached.get("last_connected_at"),
            "reconnect_attempts": 0,
            "frames_processed": 0,
            "is_live": False,
            "latest_counts": {},
        }
