# SiteGuard – AI-Based Construction Site PPE Compliance and Spatial Safety Monitoring
## Architecture, Methodology & Technical Reference

---

## 1. Problem Statement & Motivation
Construction sites account for a disproportionate share of workplace fatalities worldwide due to head injuries, lack of high-visibility apparel, unauthorized entry into crane/excavation danger zones, and collisions with heavy machinery. Manual safety supervision cannot scale across concurrent camera feeds in real time.

**SiteGuard AI v3.0** addresses this with an end-to-end, real-time Computer Vision + MLOps safety monitoring platform that:
1. Detects **multi-class PPE** (`Hardhat`, `Safety Vest`, `Mask`, and negative classes) plus **site hazards** (`machinery`, `vehicle`, `Safety Cone`).
2. Uses **COCO-17 Pose Keypoint Estimation** to accurately bind PPE items to each worker's anatomical head, face, and torso regions—preventing false positives such as a hardhat carried in hand.
3. Maintains **persistent per-worker identities** via a **SORT-style Constant-Velocity Tracker with Hungarian Optimal Bipartite Assignment**.
4. Eliminates single-frame flicker using **Temporal Majority-Vote Smoothing** (`PPEStatusSmoother`).
5. Evaluates **Spatial Safety Rules**: normalized **Polygon Danger-Zone Geofencing** (using ankle keypoints via ray-casting) and **Worker–Machinery Proximity Hazard Detection**.
6. Accelerates edge/CPU deployment with **ONNX Runtime** alongside PyTorch, exposes **Prometheus telemetry**, **JWT authentication**, **interactive image/video testing**, **automated PDF/CSV safety audit reports**, and a **real-time WebSocket + Tailwind/Chart.js command center**.

---

## 2. System Architecture

```mermaid
flowchart LR
    CAM["Camera Sources\n(Webcam / RTSP / MP4 / Upload)"] --> CM["Async CameraManager\n(ThreadPool Inference Loop)"]
    CM --> DET["PPEDetector\n(YOLOv8 PyTorch / ONNX Runtime)"]
    CM --> POSE["PoseEstimator\n(YOLO11n-Pose COCO-17)"]
    DET --> TRK["IoUTracker\n(Constant Velocity + Hungarian)"]
    POSE --> ASSIGN["PPE & Spatial Assigner\n(Head/Face/Torso + Geofence + Proximity)"]
    TRK --> ASSIGN
    ASSIGN --> SMOOTH["PPEStatusSmoother\n(Temporal Majority Vote)"]
    SMOOTH --> CHK["ViolationChecker\n(Per-Worker Persistence & Cooldown)"]
    CHK --> DISP["AlertDispatcher\n(DB / SMTP Email / Webhook)"]
    CM --> WS["MJPEG Stream + WebSocket JSON"]
    WS --> UI["Tailwind + Chart.js Command Center"]
    DISP --> DB["SQLAlchemy Async\n(SQLite / PostgreSQL)"]
    DB --> API["FastAPI REST API\n(Analytics, PDF Reports, Zones, Auth)"]
```

---

## 3. Core Algorithms & Mathematical Formulations

### 3.1 Multi-Object Tracking (SORT + Hungarian Assignment)
Each camera maintains an isolated `IoUTracker` (`app/core/tracker.py`):
- **State Prediction**: Constant-velocity linear extrapolation:
  $$\hat{b}_t = b_{t-1} + v_{t-1} \cdot (\Delta t + 1)$$
- **Cost Matrix & Optimal Assignment**: Pairwise Intersection-over-Union ($\text{IoU}$) is computed between predicted track boxes and detected `Person` boxes. Rather than greedy matching, `scipy.optimize.linear_sum_assignment` solves the maximum-weight bipartite matching problem in $O(n^3)$:
  $$\max \sum_{(i,j)} \text{IoU}(i, j) \cdot x_{ij} \quad \text{subject to } \text{IoU}(i,j) \ge \tau_{\text{IoU}}$$
- **Track Confirmation & Lifecycle**: Tracks are confirmed after `TRACK_MIN_HITS` consecutive matches and pruned after `TRACK_MAX_AGE` missed frames.

### 3.2 Pose-Guided Anatomical Region Assignment
Instead of naive person-box overlap, `app/core/ppe_assigner.py` pairs each tracked worker with their COCO-17 pose skeleton (`app/core/pose.py`):
- **Head Region** (Nose `0`, Eyes `1,2`, Ears `3,4`): Centers above the eye line to match worn hardhats while rejecting hardhats held at waist height.
- **Face Region** (Nose `0`, Eyes `1,2`): Targets the lower facial area for `Mask` detection.
- **Torso Region** (Shoulders `5,6`, Hips `11,12`): Targets the upper body for `Safety Vest` detection.
- **Overlap Fraction**: A PPE detection $d$ is assigned to worker $w$ only if:
  $$\frac{\text{Area}(b_d \cap R_w)}{\text{Area}(b_d)} \ge 0.30$$

### 3.3 Temporal Majority-Vote Smoothing
To eliminate transient detector flicker, `PPEStatusSmoother` maintains a sliding `deque` of length $W$ (default `15`) per `track_id` and outputs `True` iff at least $\lceil W / 2 \rceil$ recent frames observed that PPE item.

### 3.4 Polygon Danger-Zone Geofencing & Machinery Proximity
Implemented in `app/core/safety_zones.py`:
- **Ground-Plane Foot Estimation**: Uses mean visible ankle keypoints `(15, 16)` when pose is available, falling back to bottom-center `((x1 + x2)/2, y2)`.
- **Ray-Casting Point-in-Polygon**: Evaluates whether the normalized foot point $(x_n, y_n) \in [0, 1]^2$ lies inside user-drawn restricted zones (crane swing, excavation, high-voltage).
- **Machinery Proximity Buffer**: Expands every detected `machinery` or `vehicle` bounding box by `MACHINERY_PROXIMITY_RATIO` (default `0.35`) and flags overlapping workers as `Machinery-Proximity` (`CRITICAL`).

### 3.5 Per-Worker Violation State Machine
`ViolationChecker` (`app/core/violation_checker.py`) tracks `(camera_id, track_id, violation_type)` independently:
- Evaluates `NO-Hardhat` (`CRITICAL`), `NO-Safety Vest` (`HIGH`), `NO-Mask` (`MEDIUM`), `Zone-Intrusion` (`CRITICAL`), and `Machinery-Proximity` (`CRITICAL`).
- Triggers an alert only when non-compliance persists for `VIOLATION_PERSIST_SECONDS` and respects `ALERT_COOLDOWN_SECONDS` per rule per worker.

---

## 4. Modern Engineering & MLOps Practices
- **ONNX Runtime Acceleration**: Export PyTorch weights via `python scripts/export_onnx.py` and run `INFERENCE_BACKEND=onnx` (or `auto`) with vectorized NumPy preprocessing + OpenCV DNN NMS.
- **Quantitative Benchmarking & Ablation**: Run `python scripts/benchmark.py` to generate mean/p50/p95 latency, FPS, and smoother false-alarm reduction metrics for thesis tables.
- **Observability**: Real-time WebSocket telemetry, `/api/v1/system/telemetry`, and Prometheus-compatible `/api/v1/metrics/prometheus`.
- **Automated Compliance Reporting**: CSV export (`/api/v1/violations/export`) and formatted PDF Safety Audit Report (`/api/v1/violations/report/pdf`).
- **Security**: Optional stateless JWT authentication (`AUTH_ENABLED=true`) with Bearer protection on mutating endpoints.
- **Testing & CI**: Async `pytest` + `httpx.ASGITransport` integration tests with in-memory SQLite, mocked CV models for fast CI, and `ruff` linting.
