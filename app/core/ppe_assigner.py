from __future__ import annotations

import dataclasses
from collections import deque
from dataclasses import dataclass, field
from typing import Literal

import numpy as np

from app.core.detector import Detection
from app.core.pose import FACE_KEYPOINTS, HEAD_KEYPOINTS, TORSO_KEYPOINTS, Pose
from app.core.safety_zones import (
    PolygonZone,
    check_machinery_proximity,
    check_zone_intrusions,
)
from app.core.tracker import box_iou, greedy_match

POSE_MATCH_IOU = 0.3
MIN_ITEM_OVERLAP = 0.3  # fraction of a PPE box that must fall inside the body region


@dataclass
class PersonStatus:
    person: Detection
    pose: Pose | None
    has_hardhat: bool
    has_vest: bool
    has_mask: bool = False
    in_danger_zone: bool = False
    violated_zones: list[str] = field(default_factory=list)
    near_machinery: bool = False

    @property
    def track_id(self) -> int | None:
        return self.person.track_id

    @property
    def risk_level(self) -> Literal["SAFE", "WARNING", "CRITICAL"]:
        if not self.has_hardhat or self.in_danger_zone or self.near_machinery:
            return "CRITICAL"
        if not self.has_vest:
            return "WARNING"
        return "SAFE"

    def compliance_score(self, required_ppe: tuple[str, ...] = ("Hardhat", "Safety Vest")) -> float:
        """Compute worker compliance percentage [0..100] across required PPE & spatial safety."""
        checks: list[bool] = []
        if "Hardhat" in required_ppe:
            checks.append(self.has_hardhat)
        if "Safety Vest" in required_ppe:
            checks.append(self.has_vest)
        if "Mask" in required_ppe:
            checks.append(self.has_mask)
        base = 100.0 if not checks else (sum(checks) / len(checks)) * 100.0
        if self.in_danger_zone or self.near_machinery:
            base = min(base, 40.0)
        return round(base, 1)


def _box(obj: Detection | Pose) -> np.ndarray:
    return np.array([obj.x1, obj.y1, obj.x2, obj.y2], dtype=float)


def head_region(person: Detection, pose: Pose | None) -> np.ndarray:
    """Region where a worn hardhat should appear. Uses face keypoints when available."""
    w = person.x2 - person.x1
    h = person.y2 - person.y1
    pts = pose.visible(HEAD_KEYPOINTS) if pose is not None else np.empty((0, 2))
    if len(pts):
        cx, cy = pts.mean(axis=0)
        size = max(float(np.ptp(pts[:, 0])), 0.25 * w)
        # Hardhat sits above the eyes, so extend further upwards than downwards
        return np.array([cx - size, cy - 1.5 * size, cx + size, cy + 0.75 * size])
    return np.array([person.x1, person.y1 - 0.1 * h, person.x2, person.y1 + 0.3 * h])


def face_region(person: Detection, pose: Pose | None) -> np.ndarray:
    """Region where a worn mask should appear. Uses nose/eye keypoints when available."""
    w = person.x2 - person.x1
    h = person.y2 - person.y1
    pts = pose.visible(FACE_KEYPOINTS) if pose is not None else np.empty((0, 2))
    if len(pts):
        cx, cy = pts.mean(axis=0)
        size = max(float(np.ptp(pts[:, 0])), 0.2 * w)
        return np.array([cx - 0.9 * size, cy - 0.4 * size, cx + 0.9 * size, cy + 1.1 * size])
    return np.array([person.x1, person.y1 + 0.08 * h, person.x2, person.y1 + 0.35 * h])


def torso_region(person: Detection, pose: Pose | None) -> np.ndarray:
    """Region where a worn safety vest should appear. Uses shoulder/hip keypoints when available."""
    w = person.x2 - person.x1
    h = person.y2 - person.y1
    pts = pose.visible(TORSO_KEYPOINTS) if pose is not None else np.empty((0, 2))
    if len(pts) >= 2:
        x1, y1 = pts.min(axis=0)
        x2, y2 = pts.max(axis=0)
        if y2 - y1 < 0.2 * h:  # hips not visible
            y2 = y1 + 0.4 * h
        pad = 0.2 * w
        return np.array([x1 - pad, y1 - 0.05 * h, x2 + pad, y2])
    return np.array([person.x1, person.y1 + 0.2 * h, person.x2, person.y1 + 0.7 * h])


def _overlap_fraction(items: np.ndarray, regions: np.ndarray) -> np.ndarray:
    """(N, M) fraction of each item box's area lying inside each region box."""
    if len(items) == 0 or len(regions) == 0:
        return np.zeros((len(items), len(regions)))
    x1 = np.maximum(items[:, None, 0], regions[None, :, 0])
    y1 = np.maximum(items[:, None, 1], regions[None, :, 1])
    x2 = np.minimum(items[:, None, 2], regions[None, :, 2])
    y2 = np.minimum(items[:, None, 3], regions[None, :, 3])
    inter = np.clip(x2 - x1, 0, None) * np.clip(y2 - y1, 0, None)
    area = (items[:, 2] - items[:, 0]) * (items[:, 3] - items[:, 1])
    return inter / np.maximum(area[:, None], 1e-9)


def _assign(items: list[Detection], regions: np.ndarray) -> set[int]:
    """Assign each PPE item to at most one person region; return indices of people that got one."""
    if not items or len(regions) == 0:
        return set()
    overlap = _overlap_fraction(np.array([_box(d) for d in items]), regions)
    owners: set[int] = set()
    for row in overlap:
        best = int(np.argmax(row))
        if row[best] >= MIN_ITEM_OVERLAP:
            owners.add(best)
    return owners


def match_poses(persons: list[Detection], poses: list[Pose]) -> list[Pose | None]:
    """Pair each person detection with the pose skeleton covering the same body."""
    matched: list[Pose | None] = [None] * len(persons)
    if not persons or not poses:
        return matched
    iou = box_iou(
        np.array([_box(p) for p in persons]),
        np.array([_box(p) for p in poses]),
    )
    for p_idx, k_idx in greedy_match(iou, POSE_MATCH_IOU):
        matched[p_idx] = poses[k_idx]
    return matched


def analyze_persons(
    persons: list[Detection],
    detections: list[Detection],
    poses: list[Pose],
    zones: list[PolygonZone] | None = None,
    frame_shape: tuple[int, int] | None = None,
    proximity_ratio: float = 0.35,
    check_proximity: bool = True,
) -> list[PersonStatus]:
    """Work out which tracked person is wearing which PPE item and any spatial hazards."""
    matched_poses = match_poses(persons, poses)

    heads = np.array([head_region(p, k) for p, k in zip(persons, matched_poses, strict=False)]).reshape(-1, 4)
    faces = np.array([face_region(p, k) for p, k in zip(persons, matched_poses, strict=False)]).reshape(-1, 4)
    torsos = np.array([torso_region(p, k) for p, k in zip(persons, matched_poses, strict=False)]).reshape(-1, 4)

    with_hardhat = _assign([d for d in detections if d.class_name == "Hardhat"], heads)
    with_vest = _assign([d for d in detections if d.class_name == "Safety Vest"], torsos)
    with_mask = _assign([d for d in detections if d.class_name == "Mask"], faces)

    zone_intrusions: dict[int, list[str]] = {}
    if zones and frame_shape is not None:
        h, w = frame_shape[:2]
        zone_intrusions = check_zone_intrusions(persons, matched_poses, zones, w, h)

    near_machinery = (
        check_machinery_proximity(persons, detections, margin_ratio=proximity_ratio)
        if check_proximity
        else set()
    )

    return [
        PersonStatus(
            person=person,
            pose=pose,
            has_hardhat=i in with_hardhat,
            has_vest=i in with_vest,
            has_mask=i in with_mask,
            in_danger_zone=i in zone_intrusions,
            violated_zones=zone_intrusions.get(i, []),
            near_machinery=i in near_machinery,
        )
        for i, (person, pose) in enumerate(zip(persons, matched_poses, strict=False))
    ]


class PPEStatusSmoother:
    """
    Majority vote of each tracked worker's PPE status over their last ``window`` frames.
    A single missed detection no longer flips a compliant worker to a violation.
    One instance per camera, alongside its tracker.
    """

    def __init__(self, window: int = 15, max_idle_frames: int = 90) -> None:
        self.window = window
        self.max_idle_frames = max_idle_frames
        self._history: dict[int, deque[tuple[bool, bool, bool]]] = {}
        self._last_seen: dict[int, int] = {}
        self._frame = 0

    def update(self, persons: list[PersonStatus]) -> list[PersonStatus]:
        self._frame += 1
        smoothed: list[PersonStatus] = []

        for status in persons:
            if status.track_id is None or self.window <= 1:
                smoothed.append(status)
                continue
            history = self._history.setdefault(status.track_id, deque(maxlen=self.window))
            history.append((status.has_hardhat, status.has_vest, status.has_mask))
            self._last_seen[status.track_id] = self._frame
            n = len(history)
            smoothed.append(
                dataclasses.replace(
                    status,
                    has_hardhat=2 * sum(h for h, _, _ in history) >= n,
                    has_vest=2 * sum(v for _, v, _ in history) >= n,
                    has_mask=2 * sum(m for _, _, m in history) >= n,
                )
            )

        for track_id in [t for t, f in self._last_seen.items() if self._frame - f > self.max_idle_frames]:
            del self._history[track_id]
            del self._last_seen[track_id]
        return smoothed

    def reset(self) -> None:
        self._history.clear()
        self._last_seen.clear()
        self._frame = 0
