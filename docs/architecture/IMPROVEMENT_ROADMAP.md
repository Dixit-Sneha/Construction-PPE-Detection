# SiteGuard Architecture & Improvement Roadmap

**Version:** 3.0.0  
**Purpose:** Prioritized technical roadmap covering architecture, computer vision, multi-camera scaling, security, frontend UX, and analytics.

---

## 1. Software Architecture

| Priority | Improvement Opportunity | Current State | Recommended Architecture Upgrade |
|---|---|---|---|
| **P1** | **Formal Database Migrations** | Additive DDL in `app/db/session.py`; `alembic` installed without `alembic/` folder | Initialize Alembic baseline revision (`env.py` + initial migration) synced with `app/db/models.py` for repeatable PostgreSQL/SQLite upgrades. |
| **P2** | **Non-Blocking Alert Delivery Queue** | `AlertDispatcher` runs sequentially inside the camera `_process_loop` | Decouple `EmailHandler` / `WebhookHandler` onto an async background worker queue (`asyncio.Queue`) so slow SMTP/webhook calls never delay video frame processing. |
| **P3** | **Service Layer Extraction** | Camera orchestration (`cameras.py` 780 LOC) mixes HTTP validation with DB/lifecycle coordination | Extract `CameraRegistryService` to reduce route handler length and isolate transactional logic. |

---

## 2. Computer Vision Pipeline

| Priority | Improvement Opportunity | Current State | Recommended Upgrade |
|---|---|---|---|
| **P1** | **ONNX Export for Pose Estimation** | `PPEDetector` uses `onnxruntime` (`11.78 FPS`), but `PoseEstimator` still uses `ultralytics` PyTorch | Export `yolo11n-pose.pt` to ONNX Runtime (`Model/pose.onnx`) to accelerate full pose+PPE throughput on CPU AND remove runtime `ultralytics` (`AGPL-3.0`) coupling. |
| **P1** | **Labeled Site Validation Dataset** | No ground-truth PPE validation suite bundled locally; only upstream weights + synthetic smoother ablation exist | Curate/annotate a 200–500 frame validation benchmark covering occlusion, low light, and distance scales to publish verified mAP@50, Precision, Recall, and F1 curves. |
| **P2** | **Homography / Bird's-Eye Distance Estimation** | Machinery proximity uses 2D bounding-box expansion (`MACHINERY_PROXIMITY_RATIO=0.35`) | Add optional 4-point perspective calibration per camera to compute approximate ground-plane metric distances rather than 2D image margins. |
| **P3** | **Kalman Filter / ByteTrack Upgrade** | SORT-style constant-velocity box prediction + Hungarian IoU matching | Replace heuristic box extrapolation with a 7-state Kalman filter + low-confidence second-stage association (ByteTrack) to reduce ID switches during brief occlusions. |

---

## 3. Multi-Camera Monitoring & Concurrency

| Priority | Improvement Opportunity | Current State | Recommended Upgrade |
|---|---|---|---|
| **P1** | **Cross-Worker State Store** | `CameraManager` holds live entries & rate limits in single-process memory (`--workers 1`) | Back live camera heartbeats, frame ring buffers, and rate limits with Redis + dedicated worker processes when scaling horizontally beyond 4–6 CPU streams. |
| **P2** | **Adaptive Frame Skip & Dynamic FPS** | Fixed `CAMERA_MAX_FPS=10.0` pacing across cameras | Dynamically throttle inactive/low-motion cameras and prioritize inference slots for cameras currently viewed or showing workers. |
| **P3** | **Hardware RTSP Decoder Acceleration** | CPU OpenCV `VideoCapture` decoding + software JPEG encoding | Support VA-API / NVDEC FFmpeg hardware decode when deployed on GPU/edge Jetson nodes. |

---

## 4. Security Hardening

| Priority | Improvement Opportunity | Current State | Recommended Upgrade |
|---|---|---|---|
| **P1** | **Production Key Rotation & Startup Check for `CAMERA_CREDENTIALS_KEY`** | `CAMERA_CREDENTIALS_KEY` defaults empty in dev (derives from `effective_jwt_secret`); fails in prod only when encrypting | Fail closed at `validate_security_config` in `prod/staging` if `CAMERA_CREDENTIALS_KEY` is missing/weak even before camera onboarding, and document key-rotation CLI (`scripts/rotate_camera_keys.py`). |
| **P2** | **CSP Tightening (Remove CDN + `'unsafe-inline'`)** | Tailwind CDN + `'unsafe-inline'` used for Tailwind runtime & inline modal scripts | Compile Tailwind statically via CLI (`app/static/styles.build.css`), host Chart.js/Lucide locally, and eliminate `'unsafe-inline'`. |
| **P3** | **Password Change & Account Lockout Flows** | Admin can create/disable users; sliding-window per-IP rate limiting protects `/login` | Add per-username exponential cooldown + password-rotation endpoint (`POST /api/v1/auth/change-password`). |

---

## 5. Frontend & Analytics

| Priority | Improvement Opportunity | Current State | Recommended Upgrade |
|---|---|---|---|
| **P1** | **Automated Browser E2E Verification** | Tested via backend `pytest` + `node --check`; manual live test only | Add headless Playwright regression tests exercising login, modal onboarding, RTSP validation error states, zone drawing, and RBAC visibility. |
| **P2** | **Zone-Specific Violation Analytics** | `/analytics/summary` breaks down by type, severity, and camera | Aggregate zone violation counts (`details` / zone ID) cleanly onto a structured `zone_id` foreign key on `Violation` so zone heatmaps & top-offending-zone charts render natively. |
| **P3** | **ARIA Focus Trapping & Toast Announcements** | Semantic HTML `<dialog>`, `:focus-visible`, `aria-label` | Add `aria-live="polite"` region for toast notifications and automatic focus restoration after modal close. |
