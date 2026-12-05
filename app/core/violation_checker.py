from __future__ import annotations

import time
from dataclasses import dataclass, field

from app.core.detector import Detection
from app.core.logging import get_logger
from app.core.ppe_assigner import PersonStatus

logger = get_logger(__name__)

VIOLATION_SEVERITY: dict[str, str] = {
    "NO-Hardhat": "CRITICAL",
    "Zone-Intrusion": "CRITICAL",
    "Machinery-Proximity": "CRITICAL",
    "NO-Safety Vest": "HIGH",
    "NO-Mask": "MEDIUM",
}


@dataclass
class ViolationEvent:
    camera_id: int
    violation_type: str
    confidence: float
    frame_path: str | None = None
    track_id: int | None = None
    severity: str = "HIGH"
    details: str | None = None


@dataclass
class _CameraState:
    last_hardhat_time: float = field(default_factory=time.time)
    last_alert_time: float = field(default_factory=lambda: 0.0)


@dataclass
class _TrackState:
    last_seen: float
    last_compliant: dict[str, float] = field(default_factory=dict)
    last_alert: dict[str, float] = field(default_factory=dict)


class ViolationChecker:
    """
    Tracks per-camera and per-worker safety state and emits ViolationEvent
    once a non-compliant condition persists beyond ``persist_seconds`` and
    respects ``cooldown_seconds`` per violation rule.
    """

    # Forget a track's state once it hasn't been seen for this long
    TRACK_STATE_TTL_SECONDS = 60.0

    def __init__(
        self,
        cooldown_seconds: int = 10,
        persist_seconds: int = 10,
        required_ppe: tuple[str, ...] = ("Hardhat", "Safety Vest"),
    ) -> None:
        self.cooldown_seconds = cooldown_seconds
        self.persist_seconds = persist_seconds
        self.required_ppe = required_ppe
        self._states: dict[int, _CameraState] = {}
        self._track_states: dict[tuple[int, int], _TrackState] = {}

    def _get_state(self, camera_id: int) -> _CameraState:
        if camera_id not in self._states:
            self._states[camera_id] = _CameraState()
        return self._states[camera_id]

    def check(
        self,
        camera_id: int,
        detections: list[Detection],
        frame_path: str | None = None,
    ) -> ViolationEvent | None:
        state = self._get_state(camera_id)
        now = time.time()

        hardhat_detected = any(d.class_name == "Hardhat" for d in detections)
        person_detected = any(d.class_name == "Person" for d in detections)

        if hardhat_detected:
            state.last_hardhat_time = now

        # Emit violation if: person present, no hardhat, cooldown elapsed
        if person_detected and not hardhat_detected:
            time_without_hardhat = now - state.last_hardhat_time
            time_since_last_alert = now - state.last_alert_time

            if (
                time_without_hardhat >= self.persist_seconds
                and time_since_last_alert >= self.cooldown_seconds
            ):
                state.last_alert_time = now
                person_detections = [d for d in detections if d.class_name == "Person"]
                confidence = max((d.confidence for d in person_detections), default=0.0)
                logger.info(
                    "Violation detected on camera %d: no hardhat for %.1fs",
                    camera_id,
                    time_without_hardhat,
                )
                return ViolationEvent(
                    camera_id=camera_id,
                    violation_type="NO-Hardhat",
                    confidence=confidence,
                    frame_path=frame_path,
                    severity=VIOLATION_SEVERITY["NO-Hardhat"],
                )

        return None

    def _evaluate_rule(
        self,
        camera_id: int,
        track_id: int,
        confidence: float,
        state: _TrackState,
        rule: str,
        is_compliant: bool,
        now: float,
        frame_path: str | None,
        details: str | None = None,
    ) -> ViolationEvent | None:
        if is_compliant:
            state.last_compliant[rule] = now
            return None

        last_ok = state.last_compliant.setdefault(rule, now)
        last_alert = state.last_alert.get(rule, 0.0)
        elapsed = now - last_ok
        if elapsed >= self.persist_seconds and (now - last_alert) >= self.cooldown_seconds:
            state.last_alert[rule] = now
            logger.info(
                "Violation detected on camera %d: worker #%d %s for %.1fs",
                camera_id,
                track_id,
                rule,
                elapsed,
            )
            return ViolationEvent(
                camera_id=camera_id,
                violation_type=rule,
                confidence=confidence,
                frame_path=frame_path,
                track_id=track_id,
                severity=VIOLATION_SEVERITY.get(rule, "HIGH"),
                details=details,
            )
        return None

    def check_tracks(
        self,
        camera_id: int,
        persons: list[PersonStatus],
        frame_path: str | None = None,
    ) -> list[ViolationEvent]:
        now = time.time()
        events: list[ViolationEvent] = []

        for status in persons:
            if status.track_id is None:
                continue
            key = (camera_id, status.track_id)
            state = self._track_states.get(key)
            if state is None:
                state = self._track_states[key] = _TrackState(last_seen=now)
            state.last_seen = now

            rules: list[tuple[str, bool, str | None]] = []
            if "Hardhat" in self.required_ppe:
                rules.append(("NO-Hardhat", status.has_hardhat, None))
            if "Safety Vest" in self.required_ppe:
                rules.append(("NO-Safety Vest", status.has_vest, None))
            if "Mask" in self.required_ppe:
                rules.append(("NO-Mask", status.has_mask, None))

            # Spatial hazards (persisted at half the PPE timer or minimum 1s for responsiveness)
            rules.append((
                "Zone-Intrusion",
                not status.in_danger_zone,
                f"Entered zones: {', '.join(status.violated_zones)}" if status.violated_zones else None,
            ))
            rules.append((
                "Machinery-Proximity",
                not status.near_machinery,
                "Worker within heavy machinery safety buffer",
            ))

            for rule, is_ok, details in rules:
                ev = self._evaluate_rule(
                    camera_id=camera_id,
                    track_id=status.track_id,
                    confidence=status.person.confidence,
                    state=state,
                    rule=rule,
                    is_compliant=is_ok,
                    now=now,
                    frame_path=frame_path,
                    details=details,
                )
                if ev is not None:
                    events.append(ev)

        self._prune_tracks(now)
        return events

    def _prune_tracks(self, now: float) -> None:
        stale = [
            key
            for key, state in self._track_states.items()
            if now - state.last_seen > self.TRACK_STATE_TTL_SECONDS
        ]
        for key in stale:
            del self._track_states[key]

    def reset(self, camera_id: int) -> None:
        self._states.pop(camera_id, None)
        for key in [k for k in self._track_states if k[0] == camera_id]:
            del self._track_states[key]
