from __future__ import annotations

import numpy as np

from app.core.detector import Detection
from app.core.pose import LEFT_ANKLE, RIGHT_ANKLE, Pose
from app.core.safety_zones import (
    PolygonZone,
    check_machinery_proximity,
    check_zone_intrusions,
    point_in_polygon,
    worker_foot_point,
)


def make_det(name: str, x1: int, y1: int, x2: int, y2: int) -> Detection:
    return Detection(
        class_id=0,
        class_name=name,
        confidence=0.9,
        x1=x1,
        y1=y1,
        x2=x2,
        y2=y2,
        color=(0, 255, 255),
    )


def test_point_in_polygon_inside_and_outside():
    square = [(0.2, 0.2), (0.8, 0.2), (0.8, 0.8), (0.2, 0.8)]
    assert point_in_polygon(0.5, 0.5, square) is True
    assert point_in_polygon(0.1, 0.5, square) is False
    assert point_in_polygon(0.9, 0.9, square) is False


def test_worker_foot_point_prefers_ankles():
    person = make_det("Person", 100, 100, 200, 300)
    kpts = np.zeros((17, 3))
    kpts[LEFT_ANKLE] = (140, 280, 0.9)
    kpts[RIGHT_ANKLE] = (160, 290, 0.9)
    pose = Pose(x1=100, y1=100, x2=200, y2=300, confidence=0.9, keypoints=kpts)

    fx, fy = worker_foot_point(person, pose)
    assert fx == 150.0
    assert fy == 290.0


def test_check_zone_intrusions_detects_intruder():
    zone = PolygonZone(name="Crane Zone", points=[(0.5, 0.5), (1.0, 0.5), (1.0, 1.0), (0.5, 1.0)])
    safe_worker = make_det("Person", 10, 10, 100, 200)       # foot (55, 200) -> (0.055, 0.2)
    intruder = make_det("Person", 700, 600, 800, 800)        # foot (750, 800) -> (0.75, 0.8)

    intrusions = check_zone_intrusions(
        [safe_worker, intruder],
        [None, None],
        [zone],
        frame_width=1000,
        frame_height=1000,
    )
    assert intrusions == {1: ["Crane Zone"]}


def test_machinery_proximity_flags_nearby_worker():
    machinery = make_det("machinery", 200, 200, 300, 300)
    close_worker = make_det("Person", 315, 210, 365, 310)  # within 35% margin (35px)
    far_worker = make_det("Person", 500, 210, 560, 310)

    at_risk = check_machinery_proximity([close_worker, far_worker], [machinery], margin_ratio=0.35)
    assert at_risk == {0}
