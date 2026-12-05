"""
Benchmark & Ablation Script for BTech CSE Capstone Evaluation.

Measures:
1. PyTorch (.pt) vs ONNX Runtime (.onnx) inference latency (mean, p50, p95 ms) & FPS.
2. Temporal PPEStatusSmoother ablation under simulated missed detections.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time

import cv2
import numpy as np

# Ensure project root is on sys.path when invoked as `python scripts/benchmark.py`
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.core.detector import Detection, PPEDetector
from app.core.pose import PoseEstimator
from app.core.ppe_assigner import PersonStatus, PPEStatusSmoother


def load_sample_frames(video_path: str, limit: int = 30) -> list[np.ndarray]:
    frames: list[np.ndarray] = []
    if os.path.exists(video_path):
        cap = cv2.VideoCapture(video_path)
        while len(frames) < limit and cap.isOpened():
            ret, frame = cap.read()
            if not ret:
                break
            frames.append(frame)
        cap.release()
    if not frames:
        frames = [np.random.randint(0, 255, (480, 640, 3), dtype=np.uint8) for _ in range(limit)]
    return frames


def benchmark_detector(detector: PPEDetector, frames: list[np.ndarray], warmup: int = 3) -> dict:
    for frame in frames[:warmup]:
        detector.detect(frame)

    latencies: list[float] = []
    det_counts: list[int] = []
    for frame in frames:
        t0 = time.perf_counter()
        dets = detector.detect(frame)
        latencies.append((time.perf_counter() - t0) * 1000.0)
        det_counts.append(len(dets))

    arr = np.array(latencies)
    mean_ms = float(arr.mean())
    return {
        "backend": detector.backend_used,
        "frames": len(frames),
        "mean_ms": round(mean_ms, 2),
        "p50_ms": round(float(np.percentile(arr, 50)), 2),
        "p95_ms": round(float(np.percentile(arr, 95)), 2),
        "fps": round(1000.0 / mean_ms, 2) if mean_ms > 0 else 0.0,
        "avg_detections_per_frame": round(float(np.mean(det_counts)), 2),
    }


def run_smoother_ablation(num_frames: int = 100, drop_rate: float = 0.15) -> dict:
    """Compare raw frame-by-frame PPE status vs 15-frame majority-vote smoothing."""
    rng = np.random.default_rng(42)
    person = Detection(5, "Person", 0.9, 10, 10, 110, 260, (0, 255, 255), track_id=1)
    smoother = PPEStatusSmoother(window=15)

    raw_false_alarms = 0
    smoothed_false_alarms = 0
    for _ in range(num_frames):
        # Ground truth: worker IS wearing hardhat & vest, but detector drops 15% of frames
        detected_hh = bool(rng.random() >= drop_rate)
        detected_vest = bool(rng.random() >= drop_rate)
        status = PersonStatus(person=person, pose=None, has_hardhat=detected_hh, has_vest=detected_vest)
        if not status.has_hardhat:
            raw_false_alarms += 1
        [sm] = smoother.update([status])
        if not sm.has_hardhat:
            smoothed_false_alarms += 1

    return {
        "simulated_frames": num_frames,
        "simulated_detection_drop_rate": drop_rate,
        "raw_false_violation_frames": raw_false_alarms,
        "smoothed_false_violation_frames": smoothed_false_alarms,
        "false_alarm_reduction_pct": round(
            ((raw_false_alarms - smoothed_false_alarms) / max(1, raw_false_alarms)) * 100.0, 1
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Benchmark PPE detector backends & smoother")
    parser.add_argument("--video", default="Visuals/ppe-detection-demo.mp4")
    parser.add_argument("--frames", type=int, default=20)
    parser.add_argument("--pt", default="Model/ppe.pt")
    parser.add_argument("--onnx", default="Model/ppe.onnx")
    args = parser.parse_args()

    frames = load_sample_frames(args.video, limit=args.frames)
    results: dict = {"backends": [], "smoother_ablation": run_smoother_ablation()}

    if os.path.exists(args.pt):
        pt_det = PPEDetector(args.pt, confidence=0.5, backend="pytorch")
        results["backends"].append(benchmark_detector(pt_det, frames))

    if os.path.exists(args.onnx):
        onnx_det = PPEDetector(args.pt, confidence=0.5, backend="onnx", onnx_path=args.onnx)
        results["backends"].append(benchmark_detector(onnx_det, frames))

    pose_pt = "yolo11n-pose.pt"
    pose_onnx = "Model/yolo11n-pose.onnx"
    if os.path.exists(pose_pt) and os.path.exists(pose_onnx):
        results["pose_backends"] = []
        for _label, b_mode in (("pytorch", "pytorch"), ("onnxruntime", "onnx")):
            est = PoseEstimator(pose_pt, confidence=0.5, backend=b_mode, onnx_path=pose_onnx)
            for f in frames[:3]:
                est.estimate(f)
            lats = []
            for f in frames:
                t0 = time.perf_counter()
                est.estimate(f)
                lats.append((time.perf_counter() - t0) * 1000.0)
            arr = np.array(lats)
            mean_ms = float(arr.mean())
            results["pose_backends"].append({
                "backend": est.backend_used,
                "frames": len(frames),
                "mean_ms": round(mean_ms, 2),
                "p50_ms": round(float(np.percentile(arr, 50)), 2),
                "p95_ms": round(float(np.percentile(arr, 95)), 2),
                "fps": round(1000.0 / mean_ms, 2) if mean_ms > 0 else 0.0,
            })

    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
