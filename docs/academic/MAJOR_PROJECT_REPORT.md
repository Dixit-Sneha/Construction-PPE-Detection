# B.Tech CSE Major Project Report — SiteGuard

> **Note for Academic Submission:** Replace bracketed placeholders (`[INSERT ...]`) with your university-specific formatting, roll numbers, and guide details. Do not remove upstream/third-party disclosures where required by academic integrity.

---

## 1. Title Page (Placeholders)
- **Project Title:** SiteGuard — AI-Based Construction Site PPE Compliance and Spatial Safety Monitoring
- **Degree:** Bachelor of Technology (B.Tech) in Computer Science & Engineering
- **Submitted By:** `[INSERT STUDENT NAME(S) & UNIVERSITY ROLL NUMBER(S)]`
- **Project Guide:** `[INSERT GUIDE NAME & DESIGNATION]`
- **Department / Institution:** `[INSERT DEPARTMENT & INSTITUTION NAME]`
- **Academic Year:** `[INSERT ACADEMIC YEAR]`
- **Certificate / Declaration / Acknowledgements:** `[INSERT INSTITUTIONAL CERTIFICATE & SIGNED DECLARATION TEMPLATES]`

## 2. Abstract
SiteGuard is a security-hardened, real-time construction site safety monitoring platform that automates Personal Protective Equipment (PPE) compliance checks (`Hardhat`, `Safety Vest`, `Mask`) alongside spatial hazard detection (polygon danger-zone intrusions and worker–machinery proximity alerts). Built using FastAPI, SQLAlchemy, OpenCV, YOLOv8/ONNX Runtime, and COCO-17 pose estimation, the system incorporates SORT-style Hungarian multi-object tracking, 15-frame temporal majority voting, encrypted persistent RTSP/webcam/video camera onboarding, RBAC + IDOR access controls, and automated CSV/PDF safety audit reporting. Local CPU benchmarking measures a **40.8% inference latency reduction** with ONNX Runtime (`84.86 ms` vs. `143.44 ms` PyTorch, reaching `11.78 FPS`) alongside **`87/87` passing automated verification tests**.

## 3. Introduction
Manual supervision of large construction sites cannot continuously detect PPE non-compliance or crane/machinery boundary breaches across blind spots. Computer vision enables automated 24/7 monitoring, provided the software bridges model inference with trajectory stability, spatial rules, multi-camera resilience, and enterprise web security.

## 4. Problem Definition
1. Prevent transient occlusion false alarms through tracked per-worker temporal smoothing and persistence timers.
2. Accurately associate worn PPE to anatomical body zones (head, face, torso) rather than held equipment.
3. Monitor user-drawn spatial danger zones and heavy machinery proximity buffers simultaneously.
4. Provide authenticated, SSRF-safe, persistent multi-camera onboarding and encrypted RTSP credential handling.

## 5. Objectives
- Integrate dual PyTorch/ONNX PPE detection with optional COCO-17 pose keypoints.
- Implement per-camera Hungarian bipartite tracking (`IoUTracker`) and 15-frame temporal smoothing.
- Support polygon danger-zone drawing/detection and struck-by machinery proximity rules.
- Build persistent RTSP/host-webcam/prerecorded-video/demo camera onboarding with bounded concurrency.
- Harden all APIs and UI surfaces using Argon2id, `HS256` JWTs, CSRF tokens, RBAC, IDOR checks, and Bandit/pip-audit verification.

## 6. Literature Review
*(Summarizes verified DOIs from [RESEARCH_DOSSIER.md](../research/RESEARCH_DOSSIER.md): Nath et al. 2020 [10.1016/j.autcon.2020.103085], Wang et al. 2021 [10.3390/s21103478], Gallo et al. 2022 [10.1109/ACCESS.2022.3215148], Redmon et al. 2016 [10.1109/CVPR.2016.91], Bewley et al. 2016 [10.1109/ICIP.2016.7533003], Kuhn 1955 [10.1002/nav.3800020109], Kim et al. 2019 [10.1016/j.autcon.2018.12.014], Luo et al. 2019 [10.1016/j.autcon.2019.04.001], Biryukov et al. 2021 RFC 9106 [10.17487/RFC9106].)*

## 7. Existing System & Limitations
Initial open-source PPE prototypes (including the MIT-licensed `Construction-PPE-Detection` starting reference) operated as unauthenticated single-stream endpoints lacking pose-aligned assignment, polygon zones, ONNX optimization, encrypted camera credential storage, SSRF protection, and multi-camera lifecycle bounds.

## 8. Proposed System
SiteGuard extends that reference into an enterprise multi-camera platform using a layered architecture:
- **Capture & Lifecycle Layer** (`app/camera/`)
- **Vision & Spatial Engine** (`app/core/detector.py`, `pose.py`, `tracker.py`, `ppe_assigner.py`, `safety_zones.py`, `violation_checker.py`)
- **Security & Persistence Layer** (`app/core/security.py`, `crypto.py`, `url_validator.py`, `upload_validator.py`, `app/db/models.py`)
- **API & Presentation Layer** (`app/api/routes/*`, `app/static/*`)

## 9. System Requirements
- **Software**: Python `>=3.11` (tested `3.12.4`), FastAPI `0.165`, SQLAlchemy `2.1`, OpenCV `5.1`, ONNX Runtime `1.32`, Ultralytics `8.4`, PyJWT `2.15`, Argon2-CFFI `25.1`, SciPy `1.18`, FPDF2 `2.9`.
- **Hardware**: Multi-core x86_64/ARM64 CPU (optional NVIDIA CUDA GPU for faster throughput), `>=4 GB` RAM, optional RTSP/USB cameras.

## 10. Architecture Diagram & Module Interaction
```
Client Browser (login.html -> index.html + app.js)
   │  HTTPS/HTTP + HttpOnly JWT Cookie + X-CSRF-Token
   ▼
FastAPI Gateway + SecurityHeadersMiddleware
   ├── Auth/RBAC/IDOR + RateLimiter
   ├── CameraManager (MAX_ACTIVE_CAMERAS=4, _infer_lock, Reconnect Backoff)
   │     ├── RTSPSource / WebcamSource / FileSource
   │     ├── PPEDetector (ONNX/PyTorch) + PoseEstimator (COCO-17)
   │     └── IoUTracker -> analyze_persons -> PPEStatusSmoother -> ViolationChecker
   ├── AlertDispatcher (DB + Email + Webhook) & fpdf2 ReportGenerator
   └── SQLite / PostgreSQL (`users`, `revoked_tokens`, `cameras`, `safety_zones`, `violations`, `alert_log`)
```

## 11. Methodology
1. **Detection & Preprocessing**: `640×640` letterboxing + ONNXRuntime float32 inference + class-offset OpenCV `NMSBoxes` (`iou=0.45`, `conf=0.50`).
2. **Tracking**: Constant-velocity prediction + Hungarian assignment (`scipy.optimize.linear_sum_assignment`).
3. **Pose-Guided PPE Binding**: Computes `head_region`, `face_region`, and `torso_region` from COCO-17 keypoints; verifies fractional overlap `>= 0.30`.
4. **Spatial Rules**: Normalizes ankle foot point `[15, 16]` for ray-casting `point_in_polygon`; checks `MACHINERY_PROXIMITY_RATIO=0.35`.
5. **Temporal Confirmation**: 15-frame majority vote + per-track/rule `VIOLATION_PERSIST_SECONDS=10` and `ALERT_COOLDOWN_SECONDS=10`.

## 12. Implementation Highlights
Covers [security.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/core/security.py), [crypto.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/core/crypto.py), [url_validator.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/core/url_validator.py), [manager.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/camera/manager.py), [cameras.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/api/routes/cameras.py), and [app.js](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/static/app.js).

## 13. Database Design
Six normalized relational tables in [models.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/db/models.py):
- `users` (`id`, `username`, `password_hash`, `role`, `is_active`, `allowed_camera_ids`, `created_at`)
- `revoked_tokens` (`jti`, `username`, `expires_at`, `revoked_at`)
- `cameras` (`id`, `name`, `location`, `source_type`, `source_uri`, `is_demo`, `enabled`, `is_active`, `operational_status`, `last_error`, `last_connected_at`, `timeout_seconds`, `encrypted_credentials`, `metadata_json`, `owner_id`, `created_at`, `updated_at`)
- `safety_zones` (`id`, `camera_id`, `name`, `zone_type`, `polygon_json`, `is_active`, `created_at`)
- `violations` (`id`, `camera_id`, `violation_type`, `severity`, `confidence`, `timestamp`, `frame_path`, `track_id`, `details`, `resolved_at`, `resolved_by`, `resolution_note`)
- `alert_log` (`id`, `violation_id`, `handler_type`, `sent_at`, `success`, `error_msg`)

## 14. API Design
REST + WebSocket endpoints under `/api/v1`: `/auth/*`, `/cameras/*` (CRUD, `/test`, `/test-connection`, `/discover/webcams`, `/upload-video`, `/start`, `/stop`, `/status`, `/snapshot`, `/stream`), `/cameras/{id}/zones/*`, `/violations/*` (list, resolve, CSV export, PDF report), `/analytics/*`, `/inference/*`, `/demo/start`, `/health`, `/metrics/prometheus`.

## 15. Testing
`pytest` suite (`87/87` passing), Bandit (`0` Medium/High issues), `pip-audit` (`0` vulnerabilities), Ruff lint (`0` errors). Full breakdown in [TESTING_AND_EVALUATION.md](../testing/TESTING_AND_EVALUATION.md).

## 16. Results & Empirical Evaluation
- **PyTorch CPU (`Model/ppe.pt`)**: `143.44 ms` mean (`6.97 FPS`)
- **ONNX Runtime CPU (`Model/ppe.onnx`)**: `84.86 ms` mean (`11.78 FPS`, **40.8% faster**)
- **Simulated 15% Detection Drop Smoother Ablation**: `16 -> 0` false violation frames (`100%` reduction)

## 17. Discussion
Explains engineering trade-offs (shared inference lock vs duplicate models, `/snapshot` fleet cards vs persistent MJPEG connection starvation, pure-stdlib credential crypto vs missing `cryptography` wheel).

## 18. Limitations
- Model `Model/ppe.pt` inherited from upstream baseline; no local annotated test set to measure real-world `mAP@50`.
- Physical RTSP/USB cameras untested locally due to hardware absence.
- 2D proximity uses bounding-box padding rather than calibrated 3D camera homography.
- Runtime `ultralytics` dependency introduces `AGPL-3.0` licensing considerations.

## 19. Conclusion
SiteGuard achieves a robust, well-tested, security-hardened software engineering transformation suitable for real construction safety workflows and academic capstone defense.

## 20. Future Scope
ONNX export of COCO-17 pose model, field-labeled accuracy evaluation dataset, 4-point perspective calibration, Redis-backed multi-worker camera orchestration, and Jetson/TensorRT edge deployment.

## 21. References
Verified DOI citations `[1]`–`[10]` listed in [RESEARCH_DOSSIER.md](../research/RESEARCH_DOSSIER.md).

## 22. Appendices
- **Appendix A:** Environment variables (`.env.example`)
- **Appendix B:** CLI scripts (`scripts/create_user.py`, `scripts/export_onnx.py`, `scripts/benchmark.py`)
- **Appendix C:** Provenance & Upstream Attribution ([IMPLEMENTATION_PROVENANCE.md](../audit/IMPLEMENTATION_PROVENANCE.md))
