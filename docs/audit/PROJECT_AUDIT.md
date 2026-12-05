# Comprehensive Workspace Audit — SiteGuard

**Project:** SiteGuard — AI-Based Construction Site PPE Compliance and Spatial Safety Monitoring  
**Version Audited:** `3.0.0`  
**Audit Date:** 2026-12-06  
**Workspace Root:** [c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection)

---

## 1. Executive Summary & Codebase Inventory

A line-by-line inspection of the workspace establishes that the project has evolved far beyond the initial upstream `Construction-PPE-Detection` API prototype (last upstream commit `2dedf6e`). While it retains upstream model weights (`Model/ppe.pt`), visual media (`Visuals/*`), legacy scripts (`webcam.py`, `ppe-detection.ipynb`), and baseline module scaffolding, the active application comprises:
- **Backend Python (`app/`)**: `6,887` lines of code across FastAPI routes, computer vision pipeline, camera lifecycle manager, SQLAlchemy async ORM, security/crypto utilities, and alerting.
- **Frontend UI (`app/static/`)**: `2,814` lines of HTML, CSS, and modular JavaScript implementing authentication, live monitoring, danger-zone drawing, fleet management, upload inspection, analytics charts, and incident workflows.
- **Automated Tests (`tests/`)**: `2,019` lines of unit, integration, and security tests (`87` passing test cases).
- **Operational Tooling (`scripts/`, `docker/`, `.github/`)**: ONNX export, inference benchmarking, CLI user provisioning, hardened Docker builds, Dependabot, and CI workflows.

---

## 2. Subsystem Readiness & Status Matrix

| Subsystem | Implementation Status | Verification Evidence | Critical Notes |
|---|---|---|---|
| **Backend Core & Config** (`app/main.py`, `app/core/config.py`) | Fully implemented | `pytest`, live Uvicorn boot | Strict `APP_ENV=prod/staging` validation fails closed on weak JWT/cookie settings; CSP, HSTS (prod), CSRF, and `Cache-Control: no-store` enforced. |
| **Authentication & RBAC** (`app/api/routes/auth.py`, `app/core/security.py`, `app/static/login.html`) | Fully implemented | `test_security_hardening.py`, `test_security_units.py` | Argon2id (`RFC 9106`), PyJWT `HS256` with `jti`/`iss`/`aud`, `RevokedToken` logout revocation, `HttpOnly` cookies + double-submit CSRF, camera-scoped IDOR checks. |
| **Computer Vision Pipeline** (`app/core/detector.py`, `pose.py`, `ppe_assigner.py`, `tracker.py`, `safety_zones.py`, `violation_checker.py`) | Fully implemented | `test_v3_cv_pipeline.py`, `test_safety_zones.py`, `scripts/benchmark.py` | Dual PyTorch + ONNX Runtime inference (`11.78 FPS` vs `6.97 FPS` measured on CPU), Hungarian bipartite tracking (`scipy`), COCO-17 pose matching, ray-casting polygon danger zones, temporal smoothing. |
| **Multi-Camera Management** (`app/camera/*`, `app/api/routes/cameras.py`, `app/core/crypto.py`) | Fully implemented | `test_multi_camera_unit.py`, `test_multi_camera_api.py` | Supports RTSP/IP (with HKDF-CTR-HMAC credential encryption & SSRF protection), host OpenCV webcams, uploaded prerecorded clips, and demo feed; bounded inference lock + reconnect backoff. |
| **Frontend Console** (`app/static/index.html`, `app.js`, `style.css`, `login.html`) | Fully implemented | `node --check`, DOM uniqueness check, `test_security_hardening.py` | Unified `#camera-select` selector, onboarding/edit modal, fleet grid thumbnails (`/snapshot`), danger-zone polygon canvas, Chart.js analytics, CSV/PDF triggers. Full live browser E2E click-through for multi-camera modal awaits manual/Playwright test with admin login. |
| **Database & Schema** (`app/db/models.py`, `app/db/session.py`) | Partially modernized (SQLite-safe) | Live SQLite boot (`ppe_detection.db`), tests | Additive `_add_missing_columns` migration runs on startup. Alembic is installed in `requirements/base.txt` (`alembic>=1.13.0`), **but no `alembic/` migrations directory exists**. |
| **Alerting** (`app/alerts/*`) | Implemented with external runtime dependency | `test_alert_dispatcher.py`, live logs | DB alerts work reliably; `EmailHandler` logs `Unexpected EOF received` if `SENDER_EMAIL` is set in `.env` without valid SMTP relay/credentials. |
| **Deployment & Dependencies** (`docker/*`, `.github/*`) | Implemented | `bandit` (`0` issues), `pip-audit` (`0` CVEs) | `docker-compose.yml` uses Postgres + non-root container (`appuser`); root [requirements.txt](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/requirements.txt) and [yolo_env.yml](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/yolo_env.yml) are legacy upstream manifests alongside modular `requirements/{base,dev,prod}.txt`. |

---

## 3. Verified Strengths vs. Architectural Gaps

### Verified Strengths
- Genuine working inference pipeline verified end-to-end on `Visuals/ppe-detection-demo.mp4` via ONNX Runtime (`Model/ppe.onnx`) emitting real tracked violations to SQLite.
- Zero `bandit` High/Medium vulnerabilities and zero `pip-audit` package CVEs.
- Honest client-server webcam isolation (server OpenCV enumeration separated from browser devices) and fail-closed SSRF + encrypted credential handling.

### Gaps, Unused Artifacts & Weaknesses Found
1. **Unused Legacy Root Artifacts**:
   - [webcam.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/webcam.py) (standalone 183-line script superseded by `app/`)
   - [yolo_env.yml](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/yolo_env.yml) and root [requirements.txt](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/requirements.txt) (superseded by `requirements/base.txt`, `dev.txt`, `prod.txt`, yet root `requirements.txt` could confuse graders vs `requirements/base.txt`).
   - `.qodo/` empty folder remnant (`agents/`, `workflows/`).
2. **Missing Formal Migration History**: `alembic` is declared in `requirements/base.txt`, and `docker/Dockerfile` copies `alembic.ini*`, yet schema evolution relies solely on additive SQLite/Postgres `ALTER TABLE` statements in `app/db/session.py`.
3. **Unproven Real-World Detection Accuracy**: Precision/recall/mAP on `Model/ppe.pt` depend on the pre-existing upstream weights (`roboflow` dataset); no held-out site validation set with ground-truth PPE labels exists inside the workspace to compute mAP@50 locally.
4. **Hardware Testing Boundary**: Physical LAN RTSP IP camera streams and physical USB webcams were not attached during automated verification.
5. **Dual-Role UX Friction**: `supervisor` can operate cameras (`start`/`stop`/`test`) and view the **Add Camera** UI trigger, while backend registration/editing/deletion remains restricted to `admin` (`test_security_hardening.py`).
6. **Documentation Proliferation**: Intermediate phase reports (`REPOSITORY_CLEANUP_REPORT.md`, `MULTI_CAMERA_IMPLEMENTATION_REPORT.md`, `CAPSTONE_ARCHITECTURE_AND_METHODOLOGY.md`) coexist without final hierarchy consolidation.

---

## 4. Prioritized Action Items

1. **Tier-2 Review & Decision (User Approval Needed)**: Resolve repository licensing (`LICENSE`) and clean redundant/legacy root & documentation files (see [LICENSING_RECOMMENDATION.md](LICENSE_AND_OWNERSHIP_AUDIT.md) and [LICENSING_RECOMMENDATION.md](LICENSING_RECOMMENDATION.md)).
2. **Database Migration Hygiene**: Either generate an initial Alembic revision matching `app/db/models.py` or remove the unused `alembic` dependency/Dockerfile glob.
3. **Empirical Dataset Evaluation**: Run `ultralytics` validation / custom annotated construction test clips to record true precision, recall, F1, and mAP before IEEE paper submission.
4. **Browser E2E & Physical RTSP Validation**: Execute an interactive Playwright walkthrough as `admin` + `supervisor` and verify against an RTSP stream on a local network.
