# SiteGuard — AI-Based Construction Site PPE Compliance and Spatial Safety Monitoring

![SiteGuard Banner](Visuals/banner.png)

**Production-hardened, multi-camera computer vision and spatial safety platform for construction site supervision.**

[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.165%2B-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![ONNX Runtime](https://img.shields.io/badge/ONNX%20Runtime-CPU%20%2F%20CUDA-005CED)](https://onnxruntime.ai/)
[![Tests](https://img.shields.io/badge/Tests-87%20Passing-15803d)](docs/TESTING.md)
[![License](https://img.shields.io/badge/License-Scoped%20%2B%20MIT%20Notices-d97706)](LICENSE)

**Status:** Active B.Tech CSE Major Project (`v3.0.0`) · Verified Local Implementation (`87/87` tests passing)

---

## Overview & Motivation

Construction sites combine dynamic worker movement, heavy machinery, and restricted hazard zones where missing Personal Protective Equipment (PPE) or spatial boundary breaches can cause severe injury. **SiteGuard** transforms single-stage object detection into an auditable operational safety console designed for site safety supervisors, project administrators, and engineering reviewers.

Instead of firing noisy per-frame alerts whenever a hardhat momentarily occludes, SiteGuard binds PPE detections to worker anatomy using **COCO-17 pose keypoints**, tracks trajectories via **Hungarian bipartite matching**, buffers compliance decisions across a **15-frame temporal majority-vote window**, monitors **polygon danger zones & machinery proximity**, and isolates multi-camera streams behind **Argon2id + JWT + RBAC/IDOR + SSRF security controls**.

![Tracked Pose & PPE Demo](Visuals/demo-tracking-pose.gif)

---

## Verified Implemented Features

- **Real-Time PPE & Spatial Safety Engine**: Multi-class YOLOv8 detection (`Model/ppe.pt` & accelerated `Model/ppe.onnx`) paired with COCO-17 pose keypoint estimation (`yolo11n-pose.pt` & `Model/yolo11n-pose.onnx`).
- **Trajectory Tracking & Temporal Smoothing**: Per-camera constant-velocity `IoUTracker` with optimal Hungarian assignment (`scipy.optimize.linear_sum_assignment`) + 15-frame `PPEStatusSmoother` + configurable persistence/cooldown rules.
- **Polygon Danger Zones & Proximity Alerts**: Interactive UI canvas to draw normalized `[0, 1]` restricted polygons (`SafetyZone`) checked via worker ankle ground-plane ray casting, plus `machinery`/`vehicle` proximity buffers.
- **Persistent Multi-Camera Onboarding & Streaming**: Register, test (`TCP` + frame probe), edit, start, stop, and monitor `RTSP/RTSPS` IP cameras, server OpenCV webcams, uploaded prerecorded clips, and the built-in `Site Demo Feed` via a unified selector and fleet grid.
- **Enterprise Security Hardening**: Argon2id password hashing (`RFC 9106`), `HS256` JWT sessions with `jti` DB revocation, `HttpOnly` cookies + double-submit CSRF, strict `admin`/`supervisor`/`viewer` RBAC & camera IDOR scoping, SSRF DNS-rebinding defense, sliding-window rate limits, and HKDF-SHA256 + CTR-PRF + HMAC-SHA256 encrypted RTSP credentials.
- **Operations Console, Analytics & Reporting**: Responsive web UI (`login.html`, `index.html`), single-image & batch-video upload inspector, per-camera Chart.js analytics, incident resolution workflow, Prometheus exposition, CSV export, and `fpdf2` PDF audit reports.

---

## Detection Classes

Verified directly from `Model/ppe.pt` (`YOLO('Model/ppe.pt').names`) and [app/core/detector.py](app/core/detector.py):

| Class ID | Label | Category | How SiteGuard Interprets Detections |
|---:|---|---|---|
| `0` | `Hardhat` | Compliant PPE | Matched 1-to-1 inside worker `head_region` (anchored by nose/eye/ear keypoints when visible). |
| `1` | `Mask` | Compliant PPE | Matched 1-to-1 inside worker `face_region` when `Mask` is enabled in `REQUIRED_PPE`. |
| `2` | `NO-Hardhat` | Violation Class | Direct negative helmet prediction; tracked mode flags `CRITICAL` violation when `Hardhat` remains absent over `PPE_SMOOTHING_WINDOW`. |
| `3` | `NO-Mask` | Violation Class | Direct negative mask prediction. |
| `4` | `NO-Safety Vest` | Violation Class | Direct negative vest prediction. |
| `5` | `Person` | Subject | Tracked per camera (`min_hits=3`) and paired with `PoseEstimator` skeletons (`POSE_MATCH_IOU=0.3`). |
| `6` | `Safety Cone` | Site Context | Visualized on annotated feeds and included in detection telemetry counts. |
| `7` | `Safety Vest` | Compliant PPE | Matched 1-to-1 inside worker `torso_region` (shoulders/hips). |
| `8` | `machinery` | Spatial Hazard | Included in `HAZARD_CLASSES`; expands safety radius by `MACHINERY_PROXIMITY_RATIO` (`0.35`) to emit `CRITICAL` proximity alerts. |
| `9` | `vehicle` | Spatial Hazard | Evaluated alongside heavy machinery for struck-by proximity breaches. |

Confidence cutoff defaults to `DETECTION_CONFIDENCE=0.50`. See [docs/DETECTION_CLASSES.md](docs/DETECTION_CLASSES.md) and [docs/DETECTION_PIPELINE.md](docs/DETECTION_PIPELINE.md) for overlap ratios and limitations.

---

## Architecture & Data Flow

```mermaid
flowchart LR
    Cam["RTSP / Webcam / Video File"] --> CM["CameraManager (_infer_lock)"]
    CM --> Det["PPEDetector (ONNX / PyTorch)"]
    CM --> Pose["PoseEstimator (COCO-17 ONNX / PyTorch)"]
    Det --> Trk["IoUTracker (Hungarian) -> analyze_persons"]
    Pose --> Trk
    Trk --> Smooth["PPEStatusSmoother (15 frames) -> ViolationChecker"]
    Smooth --> Alerts["AlertDispatcher (DB / Email / Webhook)"]
    CM --> Stream["MJPEG (/stream/{id}) + WebSocket (/ws/{id}) + /snapshot"]
    Stream --> UI["SiteGuard Console (Auth + RBAC + CSRF)"]
```

For full architectural sequence diagrams, concurrency locks, and schema design, read [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) and [docs/MULTI_CAMERA_SYSTEM.md](docs/MULTI_CAMERA_SYSTEM.md).

---

## Technology Stack

- **Backend & API:** Python `>=3.11` (`3.12.4`), FastAPI `0.165+`, Uvicorn, Pydantic Settings v2, Async SQLAlchemy `2.0+` (`aiosqlite` / PostgreSQL `asyncpg`)
- **Vision & Scientific Computing:** Ultralytics YOLOv8 / YOLO11-Pose, ONNX Runtime (`CPUExecutionProvider` / `CUDAExecutionProvider`), PyTorch, OpenCV, NumPy, SciPy
- **Security & Auth:** `argon2-cffi`, `PyJWT`, pure-stdlib HKDF-CTR-HMAC ([app/core/crypto.py](app/core/crypto.py)), sliding-window rate limiting
- **Frontend & Reporting:** HTML5, Tailwind CSS CDN, Chart.js, Lucide Icons, `fpdf2` (PDF), `aiosmtplib` / `httpx` (alerts)
- **QA & Tooling:** `pytest`, `pytest-asyncio`, `httpx` ASGITransport, `ruff`, `bandit`, `pip-audit`, Docker Compose

---

## Project Structure

```text
Construction-PPE-Detection/
├── app/
│   ├── main.py                  # FastAPI entry point, lifespan, SecurityHeadersMiddleware, / & /login gates
│   ├── alerts/                  # DB, async SMTP Email & JSON Webhook dispatchers
│   ├── api/routes/              # /api/v1 routers (auth, cameras, zones, stream, violations, analytics, inference, health, files)
│   ├── camera/                  # CameraSource adapters (RTSP, Webcam, File) & bounded CameraManager
│   ├── core/                    # Detection, Pose, Tracker, Spatial Zones, Security, Crypto, SSRF & PDF Reporting
│   ├── db/                      # Async SQLAlchemy ORM models & additive schema initialization
│   ├── schemas/                 # Pydantic validation schemas
│   └── static/                  # login.html, index.html, app.js, style.css
├── docker/ & docker-compose.yml # Non-root container & PostgreSQL production compose
├── docs/                        # Technical, security, research, academic & testing documentation
├── legacy/                      # Archived upstream reference scripts (webcam.py, yolo_env.yml)
├── Model/                       # ppe.pt, ppe.onnx, yolo11n-pose.onnx
├── requirements/                # base.txt, dev.txt, prod.txt
├── scripts/                     # create_user.py, export_onnx.py, benchmark.py
├── test_assets/ & Visuals/      # Sample clips & demo video feed
└── tests/                       # 87 unit, integration & security tests
```

See the detailed breakdown in [docs/PROJECT_STRUCTURE.md](docs/PROJECT_STRUCTURE.md).

---

## Requirements & Installation

### Minimum vs. Recommended Requirements
- **Minimum:** Python `3.11+`, 4-core CPU (`x86_64`/`ARM64`), `4 GB` RAM, modern web browser, `>=2 GB` free disk space.
- **Recommended:** Python `3.12`, 8-core CPU with AVX2 or NVIDIA CUDA GPU (`CUDAExecutionProvider`), `8 GB+` RAM, PostgreSQL 16 for production, and `CAMERA_CREDENTIALS_KEY` + strong `JWT_SECRET_KEY`.
- **OS Compatibility:** Verified on Windows 11 (`3.12.4`); Linux/Docker supported via `libgl1` & `libglib2.0-0` ([docker/Dockerfile](docker/Dockerfile)). Host webcams (`CAP_DSHOW`/V4L2) require physical camera access on the backend host.

### Local Setup (Windows PowerShell)
```powershell
git clone https://github.com/Dixit-Sneha/Construction-PPE-Detection.git
cd Construction-PPE-Detection

python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements/dev.txt

Copy-Item .env.example .env
```

Create initial Argon2id users (recommended with `AUTH_ENABLED=true` in `.env`):
```powershell
python -m scripts.create_user --username admin --role admin --prompt-password
python -m scripts.create_user --username supervisor --role supervisor --prompt-password
```

Launch the server:
```powershell
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Full setup, Docker, and configuration details: [docs/INSTALLATION.md](docs/INSTALLATION.md) · [docs/CONFIGURATION.md](docs/CONFIGURATION.md).

---

## Usage & API Overview

1. **Authenticate**: Open `http://127.0.0.1:8000` (redirects to `/login` when `AUTH_ENABLED=true`).
2. **Run Demo or Onboard Cameras**: Click **Run Demo Video** (`POST /api/v1/demo/start`), or click **Add Camera** (`admin`) to configure and probe **RTSP/IP** (`POST /api/v1/cameras/test-connection`), **Server Webcams** (`GET /api/v1/cameras/discover/webcams`), or **Prerecorded Clips** (`POST /api/v1/cameras/upload-video`).
3. **Draw Danger Zones**: Plot normalized `[0, 1]` exclusion polygons directly over the stream (`POST /api/v1/cameras/{id}/zones`).
4. **Monitor & Export**: Review filtered time-series analytics (`GET /api/v1/analytics/summary`), resolve incidents (`PATCH /api/v1/violations/{id}/resolve`), and download CSV or PDF audit reports (`GET /api/v1/violations/report/pdf`).

For request/response payloads and error codes across all endpoints, see [docs/USER_GUIDE.md](docs/USER_GUIDE.md) and [docs/API_REFERENCE.md](docs/API_REFERENCE.md).

---

## Testing & Verified Evaluation

```powershell
pytest tests/ -q
ruff check app/core/ app/camera/ app/db/ app/schemas/camera.py app/schemas/violation.py app/api/routes/ app/main.py scripts/
bandit -r app/ -ll
pip-audit --local
python scripts/benchmark.py --frames 20
```

- **Automated Test Suite:** **`87 passed in 16.12s`** across unit, API integration, security hardening, and multi-camera suites.
- **Static Security & Dependencies:** `bandit`: **0 Medium/High issues**; `pip-audit`: **0 known vulnerabilities**.
- **Measured CPU Inference (`Visuals/ppe-detection-demo.mp4`, 20 frames):** Clean idle-CPU runs measured PPE PyTorch `84.01 ms` (`11.90 FPS`, p95 `136.13 ms`) vs. **PPE ONNX Runtime `77.85 ms` (`12.85 FPS`, p95 `96.07 ms`)**, and COCO-17 Pose PyTorch `69.77 ms` (`14.33 FPS`) vs. Pose ONNX Runtime `77.75 ms` (`12.86 FPS`). Under simultaneous active-server CPU load on the `1280×714` site clip (`15,626` frames), PPE measured `200.74 ms` (`4.98 FPS`) PyTorch vs. `194.71 ms` (`5.14 FPS`) ONNX Runtime (`~8.8 FPS` reported on `/api/v1/health`), while simulated 15% dropout smoother ablation achieved **100.0% false-alarm reduction (`16 -> 0` frames)**.

Full evaluation tables & boundaries: [docs/TESTING.md](docs/TESTING.md) · [docs/testing/TESTING_AND_EVALUATION.md](docs/testing/TESTING_AND_EVALUATION.md).

---

## Documentation Index

- **Guides:** [Installation](docs/INSTALLATION.md) · [Configuration](docs/CONFIGURATION.md) · [User Guide](docs/USER_GUIDE.md) · [Multi-Camera System](docs/MULTI_CAMERA_SYSTEM.md) · [Security](docs/SECURITY.md)
- **Technical Reference:** [Architecture](docs/ARCHITECTURE.md) · [Project Structure](docs/PROJECT_STRUCTURE.md) · [API Reference](docs/API_REFERENCE.md) · [Detection Pipeline](docs/DETECTION_PIPELINE.md) · [Detection Classes](docs/DETECTION_CLASSES.md) · [GitHub Metadata](docs/GITHUB_METADATA.md)
- **Governance & Academic:** [Research](docs/RESEARCH.md) · [Limitations](docs/LIMITATIONS.md) · [Roadmap](docs/ROADMAP.md) · [Licensing](docs/LICENSING.md) · [Major Project Report](docs/academic/MAJOR_PROJECT_REPORT.md) · [Viva Preparation](docs/academic/VIVA_PREPARATION.md)

---

## Limitations & Future Scope

- Inherited `Model/ppe.pt` accuracy (`Precision/Recall/mAP@50`) is not evaluated locally against a labeled multi-site validation split.
- Physical LAN RTSP IP cameras and USB webcams require local hardware testing beyond simulated/file/TCP automated checks.
- Proximity monitoring computes 2D image-space bounding-box padding rather than calibrated 3D perspective meters.

Planned upgrades include field-dataset evaluation, 4-point camera homography calibration, Alembic migrations, Redis-backed multi-worker orchestration, and automated browser E2E tests. See [docs/LIMITATIONS.md](docs/LIMITATIONS.md) and [docs/ROADMAP.md](docs/ROADMAP.md).

---

## Sources, References & Acknowledgements

- Nath, N. D., Behzadan, A. H., & Paal, S. G. (2020), *Automation in Construction*, 112, 103085 — [DOI](https://doi.org/10.1016/j.autcon.2020.103085)
- Wang, Z. et al. (2021), *Sensors*, 21(10), 3478 — [DOI](https://doi.org/10.3390/s21103478)
- Gallo, G. et al. (2022), *IEEE Access* — [DOI](https://doi.org/10.1109/ACCESS.2022.3215148)
- Redmon, J. et al. (2016), *IEEE CVPR* — [DOI](https://doi.org/10.1109/CVPR.2016.91)
- Bewley, A. et al. (2016), *IEEE ICIP* (SORT) — [DOI](https://doi.org/10.1109/ICIP.2016.7533003)
- Kuhn, H. W. (1955), *Naval Research Logistics Quarterly* (Hungarian Method) — [DOI](https://doi.org/10.1002/nav.3800020109)
- Kim, D. et al. (2019), *Automation in Construction*, 99, 168–182 — [DOI](https://doi.org/10.1016/j.autcon.2018.12.014)
- Luo, X. et al. (2019), *Automation in Construction*, 104, 1–13 — [DOI](https://doi.org/10.1016/j.autcon.2019.04.001)
- Biryukov, A. et al. (2021), *RFC 9106* (Argon2) — [DOI](https://doi.org/10.17487/RFC9106)

Built with open-source tooling from **FastAPI**, **Ultralytics**, **ONNX Runtime**, **OpenCV**, **SQLAlchemy**, **SciPy**, **Argon2-CFFI**, and **FPDF2**, and initially bootstrapped from the MIT-licensed `Construction-PPE-Detection` reference prototype (`Copyright (c) 2025 Ansari Majid Ali`).

---

## Contributing & License

- See [docs/CONTRIBUTING.md](docs/CONTRIBUTING.md), [CONTRIBUTING.md](CONTRIBUTING.md), and [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md). Security issues: [SECURITY.md](SECURITY.md) (`dixitsneha101@gmail.com`).
- **License:** Original SiteGuard components are `Copyright (c) 2026 Sneha Dixit. All Rights Reserved.` ([LICENSE](LICENSE)). Remaining inherited MIT notices and third-party dependency terms (`ultralytics` **AGPL-3.0**, `fpdf2` **LGPL-3.0-only**) are preserved in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) and summarized in [docs/LICENSING.md](docs/LICENSING.md).
