# Implementation Provenance & Contribution Matrix — SiteGuard

**Project:** SiteGuard — AI-Based Construction Site PPE Compliance and Spatial Safety Monitoring  
**Baseline Upstream Commit Inspected:** `2dedf6e` (`Merge pull request #9 from Ansarimajid/pose-and-tracking`)  
**Scope:** File-level forensic comparison between upstream commit `2dedf6e`, intermediate fork commits (`8c72903`, `62ea1e4`), and the current workspace.

---

## 1. Quantitative Transformation Evidence

Inspected via `git diff --stat 2dedf6e`, `git ls-tree -r --name-only 2dedf6e`, and current workspace line counts:
- **Upstream files modified/reworked**: `33` tracked files show **`+5,599` insertions / `-821` deletions** relative to `2dedf6e`.
- **Active Python & Frontend Footprint**: `6,768` backend Python LOC + `2,814` frontend UI LOC + `1,996` test LOC = **`11,578` LOC**.
- **Unmodified Inherited Files**: Upstream binary weights (`Model/ppe.pt`), visual media (`Visuals/*`), test videos (`test_assets/*`), legacy `webcam.py`, `yolo_env.yml`, and baseline tests/boilerplate remain unchanged or minimally adjusted.

---

## 2. File-Level Provenance Classification

Categories follow strict software provenance definitions:
1. **Independently implemented** — Authored from scratch in this project; not present in `2dedf6e`.
2. **Independently reimplemented** — Replaces original module design/logic almost completely while keeping compatible entrypoints.
3. **Modified derivative implementation** — Extends or refactors code originally present in `2dedf6e`.
4. **Integrated third-party component** — Pre-trained/exported external model weights, CDN libraries, or boilerplate templates.
5. **Uncertain provenance** — Historical dataset/training details cannot be independently verified from workspace files alone.
6. **Unused legacy artifact** — Retained from baseline repository but superseded by the active SiteGuard application.

### A. Backend Application (`app/`)

| Component / Path | Classification | Technical Evidence vs. `2dedf6e` |
|---|---|---|
| [app/core/security.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/core/security.py) (310 LOC) | **Independently implemented** | Absent in `2dedf6e`. Implements Argon2id hashing, PyJWT (`HS256`, `jti`/`iss`/`aud`), CSRF double-submit verification, `RevokedToken` DB checks, RBAC, and camera IDOR scoping. |
| [app/api/routes/auth.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/api/routes/auth.py) (286 LOC) | **Independently implemented** | Absent in `2dedf6e`. Full login, logout revocation, `/auth/me`, timing-attack padding, rate limits, and admin user CRUD. |
| [app/core/crypto.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/core/crypto.py) (169 LOC) | **Independently implemented** | Absent in `2dedf6e`. HKDF-SHA256 + CTR-PRF + HMAC-SHA256 credential encryption & RTSP credential splitting/injection. |
| [app/core/url_validator.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/core/url_validator.py) (151 LOC) | **Independently implemented** | Absent in `2dedf6e`. SSRF IP/IMDS/loopback policy, DNS rebinding resolution, and media path confinement. |
| [app/core/upload_validator.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/core/upload_validator.py) (125 LOC) | **Independently implemented** | Absent in `2dedf6e`. Streaming upload size caps, magic-byte file signatures, OpenCV frame probe & duration limits. |
| [app/core/audit.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/core/audit.py) (42 LOC) & [rate_limit.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/core/rate_limit.py) (71 LOC) | **Independently implemented** | Absent in `2dedf6e`. Structured security event logger and sliding-window per-IP rate limiter. |
| [app/core/safety_zones.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/core/safety_zones.py) (115 LOC) & [routes/zones.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/api/routes/zones.py) (94 LOC) | **Independently implemented** | Absent in `2dedf6e`. Ray-casting polygon geofencing, ankle-keypoint ground-plane estimation, machinery proximity checks, and zone CRUD. |
| [app/core/report_generator.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/core/report_generator.py) (97 LOC) | **Independently implemented** | Absent in `2dedf6e`. Automated `fpdf2` safety compliance audit PDF generator. |
| [app/api/routes/analytics.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/api/routes/analytics.py) (180 LOC), [inference.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/api/routes/inference.py) (358 LOC), [files.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/api/routes/files.py) (44 LOC) | **Independently implemented** | Absent in `2dedf6e`. Time-series/per-camera analytics, image & batch video inspectors, demo feed endpoint, authenticated evidence serving. |
| [app/static/login.html](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/static/login.html) (261 LOC), [PRODUCT.md](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/PRODUCT.md), [DESIGN.md](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/DESIGN.md) | **Independently implemented** | Absent in `2dedf6e`. Enterprise sign-in interface and design/product specs. |
| [app/api/routes/cameras.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/api/routes/cameras.py) (780 LOC, `+704/-X`) & [app/camera/manager.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/camera/manager.py) (704 LOC, `+569/-X`) | **Independently reimplemented** | Expanded ~8x beyond upstream stubs; added encrypted RTSP lifecycle, probe APIs, webcam discovery, video upload registration, bounded inference locks, reconnect backoff, dual JPEG buffers, and fleet status sync. |
| [app/static/index.html](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/static/index.html) (641 LOC), [app.js](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/static/app.js) (1479 LOC), [style.css](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/static/style.css) (433 LOC) | **Independently reimplemented** | `+2,614` insertions across UI HTML/JS/CSS replacing minimal prototype with multi-tab enterprise console, interactive polygon drawer, fleet cards, onboarding modal, Chart.js dashboards, and auth lifecycle. |
| [app/main.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/main.py) (220 LOC, `+178`), [app/core/config.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/core/config.py) (`+151`), [app/core/detector.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/core/detector.py) (`+249`) | **Modified derivative implementation** | Preserves core `PPEDetector` class & FastAPI app factory while adding ONNX Runtime CPU/GPU execution + letterbox NMS, fail-closed security middleware, and multi-camera runtime config. |
| [app/core/ppe_assigner.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/core/ppe_assigner.py) (`+101`), [frame_annotator.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/core/frame_annotator.py) (`+164`), [tracker.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/core/tracker.py) (`+35`), [violation_checker.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/core/violation_checker.py) (`+140`) | **Modified derivative implementation** | Built on upstream pose/tracker/violation abstractions; upgraded to Hungarian bipartite matching (`scipy`), multi-PPE (`Mask`, `Safety Vest`), spatial intrusion severity rules, and compliance scoring. |
| [app/db/models.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/db/models.py), [session.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/db/session.py), [routes/stream.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/api/routes/stream.py), [violations.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/api/routes/violations.py), [health.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/api/routes/health.py) | **Modified derivative implementation** | Added `User`, `RevokedToken`, `SafetyZone`, expanded `Camera`/`Violation` columns, authenticated WebSockets/streams, Prometheus metrics, and CSV/PDF exports. |
| [app/alerts/*.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/alerts/dispatcher.py), [app/core/pose.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/core/pose.py), [app/core/logging.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/core/logging.py), [app/schemas/alert.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/schemas/alert.py), [app/api/deps.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/api/deps.py) | **Modified derivative implementation** | Retained largely from upstream `2dedf6e` with targeted security/async adjustments (`alert.py` & `base.py` unchanged). |

### B. Models, Notebooks, Assets, Scripts & Tests

| Component / Path | Classification | Technical Evidence & Provenance Honesty |
|---|---|---|
| `Model/ppe.pt` | **Uncertain provenance / Modified derivative external asset** | Pre-existing in `2dedf6e` (`train_args` shows Colab training path `/content/drive/MyDrive/Sem-VI/...`). You should **not** claim to have trained `Model/ppe.pt` from scratch. |
| `Model/ppe.onnx` | **Modified derivative / Exported artifact** | Exported from `Model/ppe.pt` via `scripts/export_onnx.py` for ONNX Runtime acceleration. |
| `yolo11n-pose.pt` | **Integrated third-party component** | Official pre-trained COCO-17 pose weights from Ultralytics. |
| `Visuals/*`, `test_assets/*` | **Modified derivative / Inherited assets** | Present unchanged from `2dedf6e`. Origin of demo video clips in `Visuals/ppe-detection-demo.mp4` is inherited upstream media (**not** self-recorded site footage). |
| [ppe-detection.ipynb](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/ppe-detection.ipynb) | **Modified derivative / Legacy artifact** | Upstream Colab notebook based on `roboflow-ai/notebooks` template; hardcoded key removed during workspace hardening. |
| [webcam.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/webcam.py), [yolo_env.yml](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/yolo_env.yml), [requirements.txt](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/requirements.txt) | **Unused legacy artifact** | Retained verbatim from upstream `2dedf6e`; superseded by `app/` and `requirements/*.txt`. |
| `scripts/` (`export_onnx.py`, `benchmark.py`, `create_user.py`) | **Independently implemented** | Absent in `2dedf6e`. Authored to support ONNX acceleration, backend ablation benchmarks, and Argon2id CLI seeding. |
| New tests (`test_security_units.py`, `test_safety_zones.py`, `test_v3_cv_pipeline.py`, `test_multi_camera_unit.py`, `test_api_v3.py`, `test_security_hardening.py`, `test_multi_camera_api.py`) | **Independently implemented** | Absent in `2dedf6e`; expanded suite from ~33 baseline unit/API checks to `86` verified tests. |
| Original baseline tests (`test_alert_dispatcher.py`, `test_config.py`, `test_ppe_assigner.py`, `test_tracker.py`, `test_violation_checker.py`, `test_api_health.py`, `test_api_violations.py`) | **Modified derivative implementation** | Retained from `2dedf6e` to maintain regression parity. |

---

## 3. Accurate Academic Contribution Matrix

What you can **honestly and defensibly claim** in your B.Tech report and viva:
- **Fully Claimable as Original Student Engineering Work**:
  - Enterprise security architecture: Argon2id auth, JWT session/revocation store, double-submit CSRF, RBAC + camera-level IDOR isolation, sliding-window rate limits, SSRF DNS/IP/IMDS firewalling, and pure-Python HKDF-CTR-HMAC RTSP credential encryption.
  - Multi-camera lifecycle & streaming engine: resilient RTSP/host-webcam/prerecorded video ingestion, bounded inference executor + lock, reconnect exponential backoff, snapshot + MJPEG split streaming, onboarding/edit modal, and fleet management console.
  - Spatial safety extensions & acceleration: normalized ray-casting polygon danger-zone engine + UI drawer, machinery proximity checks, ONNX Runtime inference path (`1.69x` CPU speedup), per-camera analytics & PDF audit reports, and expanded `86`-test verification suite.
- **Must Be Explicitly Attributed / Not Claimed as Own Creation**:
  - Pre-trained `Model/ppe.pt` YOLOv8 weights, upstream baseline skeleton (`app/alerts/*`, `pose.py`, original tracker/assigner structure), `Visuals/*` demo media, Ultralytics `yolo11n-pose.pt` weights, and Roboflow Colab training notebook boilerplate.
