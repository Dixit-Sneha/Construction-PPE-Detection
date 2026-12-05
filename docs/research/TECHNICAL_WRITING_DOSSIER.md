# Technical Writing Dossier (IEEE Conference Structure) — SiteGuard

**Notice on Scientific Integrity:** Every implemented mechanism, benchmark figure, and citation below distinguishes strictly between **implemented workspace features**, **measured local experiments**, **peer-reviewed literature**, and **future work**.

---

## IEEE Paper Draft Structure & Content

### Title
*SiteGuard: A Security-Hardened Multi-Camera Spatiotemporal Architecture for Construction PPE Compliance and Hazard Monitoring*

### Abstract
Automated construction site monitoring using deep learning detectors often suffers from transient false violation alerts, imprecise worker-to-PPE spatial attribution, and architectural vulnerabilities when transitioning from single-video prototypes to networked multi-camera deployments. This paper presents **SiteGuard**, an end-to-end safety monitoring platform built on FastAPI, OpenCV, YOLOv8/ONNX Runtime, and SQLAlchemy. SiteGuard combines multi-class PPE detection (`Hardhat`, `Safety Vest`, `Mask`) with COCO-17 human pose keypoint localization, SORT-style constant-velocity Hungarian bipartite tracking (`scipy`), a 15-frame temporal majority-vote smoother, and normalized ray-casting polygon danger zones alongside machinery proximity buffers. To enable reliable deployment on commodity CPU hosts, we evaluate ONNX Runtime vs. PyTorch execution, observing a **40.8% mean latency reduction** (`143.44 ms` to `84.86 ms`, `11.78 FPS`) on CPU and **`100%` false-violation suppression** in a `100`-frame simulation under `15%` intermittent detector dropout. We further detail system-level mitigations for multi-camera concurrency, browser HTTP/1.1 connection saturation, SSRF attack vectors, and encrypted RTSP credential persistence, verified across an `87`-test automated validation suite.

### I. Introduction
*(Literature-supported context + practical gap)*  
Construction zones exhibit concurrent hazards involving PPE non-compliance and proximity to heavy mobile machinery [1], [7]. While single-stage detectors such as YOLO [4] enable real-time bounding-box localization, naive frame-by-frame alerts generate excessive nuisance alarms during brief occlusion, and open-source vision prototypes frequently overlook RBAC isolation, RTSP credential secrecy, and bounded stream concurrency.

### II. Related Work
Synthesizes vision-based PPE detection [1], [2], edge deployment optimization [3], real-time SORT tracking [5] and Hungarian assignment [6], spatial proximity/workspace monitoring [7], [8], [9], and modern authentication standards [10].

### III. Proposed System Architecture & Methodology
**A. Inference & Pose-Guided PPE Attribution *(Implemented)***
- Dual-backend `PPEDetector` supporting PyTorch (`Model/ppe.pt`) and ONNX Runtime (`Model/ppe.onnx`, letterbox `640×640` preprocessing + class-offset OpenCV `NMSBoxes`).
- Optional `PoseEstimator` (`yolo11n-pose.pt`) extracting 17 COCO keypoints to anchor head, face, torso, and ankle search regions dynamically per tracked worker (`app/core/ppe_assigner.py`).

**B. Trajectory Tracking & Temporal Filtering *(Implemented)***
- `IoUTracker` maintains isolated per-camera states using constant-velocity bounding-box extrapolation (`box + velocity * (age + 1)`) and optimal bipartite assignment (`scipy.optimize.linear_sum_assignment`).
- `PPEStatusSmoother` applies a sliding window (`N=15`) majority vote across confirmed worker tracks before `ViolationChecker` evaluates persistence (`10 s`) and cooldown (`10 s`) thresholds.

**C. Spatial Hazard Geofencing & Proximity *(Implemented)***
- Worker foot position prefers visible ankle keypoints `[15, 16]` normalized to `[0, 1]`, falling back to bounding-box bottom-center (`worker_foot_point`), evaluated via ray-casting `point_in_polygon` against persisted camera danger zones (`SafetyZone`).
- Struck-by proximity checks expand `machinery` and `vehicle` detections by `MACHINERY_PROXIMITY_RATIO=0.35`.

**D. Multi-Camera Lifecycle & Security Hardening *(Implemented)***
- `CameraSource` abstraction (`RTSPSource`, `WebcamSource`, `FileSource`) managed by `CameraManager` with `MAX_ACTIVE_CAMERAS=4`, shared inference lock `_infer_lock`, exponential-backoff reconnects, bounded MJPEG/WebSocket focused views, and `/cameras/{id}/snapshot` fleet thumbnails.
- Security layer enforces Argon2id (`RFC 9106`), `HS256` JWT + token revocation DB table, double-submit CSRF, camera-scoped IDOR checks, DNS-rebinding-aware RTSP SSRF validation, and HKDF-SHA256 + CTR-PRF + HMAC-SHA256 encrypted credential persistence.

### IV. Experimental Setup
- **Hardware & Runtime**: CPU host (Windows 11, Python `3.12.4`, `onnxruntime 1.32.0`, `torch 2.15.0`, `opencv-python 5.1.0.95`).
- **Evaluation Media**: Bundled site demo clip (`Visuals/ppe-detection-demo.mp4`, `20` timed frames after `3` warmup frames, `conf=0.50`) + deterministic `100`-frame trajectory simulation (`drop_rate=0.15`, seed `42`).

### V. Results *(Measured Workspace Data)*
- **Backend Benchmark**: PyTorch (`143.44 ms` mean, `74.75 ms` p50, `255.33 ms` p95, `6.97 FPS`) vs. ONNX Runtime CPU (`84.86 ms` mean, `80.05 ms` p50, `100.34 ms` p95, `11.78 FPS`).
- **Temporal Smoother Simulation**: Reduced raw false-alarm frames from `16/100` to `0/100` under simulated `15%` dropout.
- **Verification & Security Scans**: `87/87` pytest tests passing, `0` Bandit Medium/High findings, `0` known CVEs via `pip-audit`.

### VI. Discussion & Limitations *(Honest Assessment)*
- Inference accuracy (`mAP@50`, precision/recall) depends on upstream pre-trained weights and requires a locally annotated site dataset to quantify rigorously.
- 2D image-space proximity margins vary with camera tilt/perspective and require homography calibration for true metric distance enforcement.
- Multi-camera CPU throughput scales inversely with concurrent streams under serialized inference locking.

### VII. Conclusion & Future Scope
SiteGuard demonstrates that combining ONNX-accelerated YOLO inference, pose-anchored PPE association, Hungarian temporal smoothing, and production-grade web security yields a reliable CPU-feasible safety platform. Future work includes pose ONNX export, labeled multi-site accuracy benchmarking, perspective homography calibration, and physical RTSP/edge Jetson deployment trials.

### References
Identical verified DOI list [1]–[10] from [RESEARCH_DOSSIER.md](RESEARCH_DOSSIER.md).
