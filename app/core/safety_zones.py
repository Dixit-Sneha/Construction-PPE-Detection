from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from app.core.detector import Detection
from app.core.pose import ANKLE_KEYPOINTS, Pose

HAZARD_CLASSES = {"machinery", "vehicle"}


@dataclass
class PolygonZone:
    """Normalized polygon geofence in [0, 1] image coordinates."""

    name: str
    points: list[tuple[float, float]]
    zone_type: str = "restricted"
    id: int | None = None

    def to_pixel_points(self, width: int, height: int) -> np.ndarray:
        """Convert normalized points to integer (N, 2) pixel coordinates."""
        if not self.points:
            return np.empty((0, 2), dtype=np.int32)
        pts = np.array(
            [[int(round(x * width)), int(round(y * height))] for x, y in self.points],
            dtype=np.int32,
        )
        return pts


def point_in_polygon(px: float, py: float, polygon: list[tuple[float, float]]) -> bool:
    """Ray-casting point-in-polygon check (works in either pixel or normalized space)."""
    n = len(polygon)
    if n < 3:
        return False

    inside = False
    x1, y1 = polygon[0]
    for i in range(1, n + 1):
        x2, y2 = polygon[i % n]
        if min(y1, y2) < py <= max(y1, y2) and px <= max(x1, x2):
            x_intersect = (py - y1) * (x2 - x1) / (y2 - y1) + x1 if y1 != y2 else x1
            if x1 == x2 or px <= x_intersect:
                inside = not inside
        x1, y1 = x2, y2
    return inside


def worker_foot_point(person: Detection, pose: Pose | None = None) -> tuple[float, float]:
    """
    Estimate ground-plane contact point for a worker.
    Prefers visible ankle keypoints; falls back to bottom-center of the bounding box.
    """
    if pose is not None:
        ankles = pose.visible(ANKLE_KEYPOINTS)
        if len(ankles) > 0:
            return float(ankles[:, 0].mean()), float(ankles[:, 1].max())
    return (person.x1 + person.x2) / 2.0, float(person.y2)


def check_zone_intrusions(
    persons: list[Detection],
    poses: list[Pose | None],
    zones: list[PolygonZone],
    frame_width: int,
    frame_height: int,
) -> dict[int, list[str]]:
    """Return mapping of person index -> list of violated zone names."""
    intrusions: dict[int, list[str]] = {}
    if not persons or not zones or frame_width <= 0 or frame_height <= 0:
        return intrusions

    for idx, (person, pose) in enumerate(zip(persons, poses, strict=False)):
        fx, fy = worker_foot_point(person, pose)
        nx, ny = fx / frame_width, fy / frame_height
        violated = [z.name for z in zones if point_in_polygon(nx, ny, z.points)]
        if violated:
            intrusions[idx] = violated
    return intrusions


def _boxes_overlap_with_margin(
    person: Detection, hazard: Detection, margin_ratio: float
) -> bool:
    """Check whether a person box intersects a hazard box expanded by margin_ratio."""
    hw = max(1.0, float(hazard.x2 - hazard.x1))
    hh = max(1.0, float(hazard.y2 - hazard.y1))
    pad_x = hw * margin_ratio
    pad_y = hh * margin_ratio

    hx1, hy1 = hazard.x1 - pad_x, hazard.y1 - pad_y
    hx2, hy2 = hazard.x2 + pad_x, hazard.y2 + pad_y

    return not (
        person.x2 < hx1 or person.x1 > hx2 or person.y2 < hy1 or person.y1 > hy2
    )


def check_machinery_proximity(
    persons: list[Detection],
    detections: list[Detection],
    margin_ratio: float = 0.35,
) -> set[int]:
    """Return indices of persons inside the safety buffer around machinery or vehicles."""
    hazards = [d for d in detections if d.class_name.lower() in HAZARD_CLASSES]
    if not persons or not hazards:
        return set()

    at_risk: set[int] = set()
    for idx, person in enumerate(persons):
        if any(_boxes_overlap_with_margin(person, hazard, margin_ratio) for hazard in hazards):
            at_risk.add(idx)
    return at_risk
