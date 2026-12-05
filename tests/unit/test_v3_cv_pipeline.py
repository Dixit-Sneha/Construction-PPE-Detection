from __future__ import annotations

from unittest.mock import patch

import numpy as np

from app.core.detector import Detection
from app.core.ppe_assigner import PersonStatus, analyze_persons
from app.core.safety_zones import PolygonZone
from app.core.tracker import IoUTracker, hungarian_match
from app.core.violation_checker import ViolationChecker


def make_det(name: str, x1: int, y1: int, x2: int, y2: int, track_id: int | None = None) -> Detection:
    return Detection(
        class_id=0,
        class_name=name,
        confidence=0.9,
        x1=x1,
        y1=y1,
        x2=x2,
        y2=y2,
        color=(0, 255, 255),
        track_id=track_id,
    )


def test_hungarian_match_optimal_global_assignment():
    iou = np.array([[0.7, 0.65], [0.64, 0.0]])
    # Greedy picks (0,0)=0.7 leaving (1,1)=0.0 -> total 0.7
    # Hungarian picks (0,1)=0.65 and (1,0)=0.64 -> total 1.29
    matches = sorted(hungarian_match(iou, threshold=0.3))
    assert matches == [(0, 1), (1, 0)]


def test_tracker_uses_hungarian_matching():
    tracker = IoUTracker(min_hits=1, use_hungarian=True)
    tracked = tracker.update([make_det("Person", 0, 0, 50, 100)])
    assert len(tracked) == 1
    assert tracked[0].track_id == 1


def test_analyze_persons_detects_mask_and_spatial_hazards():
    worker = make_det("Person", 500, 500, 600, 800, track_id=1)
    hardhat = make_det("Hardhat", 520, 480, 580, 540)
    vest = make_det("Safety Vest", 510, 580, 590, 700)
    mask = make_det("Mask", 525, 535, 575, 575)
    excavator = make_det("machinery", 610, 550, 750, 780)
    zone = PolygonZone(name="Pit", points=[(0.4, 0.7), (0.9, 0.7), (0.9, 1.0), (0.4, 1.0)])

    [status] = analyze_persons(
        [worker],
        [worker, hardhat, vest, mask, excavator],
        poses=[],
        zones=[zone],
        frame_shape=(1000, 1000),
        proximity_ratio=0.35,
    )
    assert status.has_hardhat is True
    assert status.has_vest is True
    assert status.has_mask is True
    assert status.in_danger_zone is True
    assert status.near_machinery is True
    assert status.risk_level == "CRITICAL"


def test_violation_checker_multi_ppe_and_spatial_rules():
    checker = ViolationChecker(
        cooldown_seconds=10,
        persist_seconds=5,
        required_ppe=("Hardhat", "Safety Vest", "Mask"),
    )
    person = make_det("Person", 0, 0, 100, 200, track_id=3)
    status = PersonStatus(
        person=person,
        pose=None,
        has_hardhat=False,
        has_vest=False,
        has_mask=False,
        in_danger_zone=True,
        violated_zones=["Crane Zone"],
        near_machinery=True,
    )

    with patch("time.time", return_value=1000.0):
        assert checker.check_tracks(1, [status]) == []

    with patch("time.time", return_value=1006.0):
        events = checker.check_tracks(1, [status])

    types = {e.violation_type for e in events}
    assert types == {
        "NO-Hardhat",
        "NO-Safety Vest",
        "NO-Mask",
        "Zone-Intrusion",
        "Machinery-Proximity",
    }


def test_pose_estimator_onnx_decoding(monkeypatch):
    from app.core.pose import PoseEstimator

    # Construct instance without loading real model weights to test ONNX tensor decoding
    est = PoseEstimator.__new__(PoseEstimator)
    est.confidence = 0.5
    est.iou_threshold = 0.45

    raw = np.zeros((1, 56, 2), dtype=np.float32)
    # Candidate 0: low confidence (ignored)
    raw[0, 4, 0] = 0.2
    # Candidate 1: person bbox center (320, 320), size (100, 200), conf 0.9, nose at (320, 240)
    raw[0, 0:5, 1] = [320.0, 320.0, 100.0, 200.0, 0.9]
    raw[0, 5:8, 1] = [320.0, 240.0, 0.95]

    poses = est._decode_onnx_predictions(raw, frame_shape=(640, 640), ratio=1.0, pad=(0.0, 0.0))
    assert len(poses) == 1
    assert (poses[0].x1, poses[0].y1, poses[0].x2, poses[0].y2) == (270, 220, 370, 420)
    assert poses[0].keypoints.shape == (17, 3)
    assert round(float(poses[0].keypoints[0, 0]), 1) == 320.0
    assert round(float(poses[0].keypoints[0, 1]), 1) == 240.0
