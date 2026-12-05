# Multi-Camera Onboarding & Streaming Implementation Report

**Project:** SiteGuard – AI-Based Construction Site PPE Compliance and Spatial Safety Monitoring  
**Baseline Test Suite Before Changes:** `76 passed in 11.26s`  
**Post-Implementation Test Suite:** `86 passed in 15.03s` (re-verified cleanly via `pytest`, `ruff`, `bandit`, and `git diff --check`)

---

## 1. Files Added & Modified

### Added Files
- [app/core/crypto.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/core/crypto.py) — Authenticated credential encryption (`enc:v1:` HKDF-SHA256 + CTR-PRF + HMAC-SHA256) and RTSP credential splitting/injection/display masking.
- [tests/unit/test_multi_camera_unit.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/tests/unit/test_multi_camera_unit.py) — Unit tests for encryption/tamper checks, RTSP masking, SSRF policies, bounded multi-camera lifecycle isolation, and reconnect backoff/offline transition.
- [tests/integration/test_multi_camera_api.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/tests/integration/test_multi_camera_api.py) — API integration tests for camera CRUD, encrypted DB storage, duplicate rejection, SSRF + rate-limited probes, upload-video registration + deletion cleanup, snapshot/stream auth, analytics filtering, historical null `camera_id`, and demo feed preservation.
- [docs/MULTI_CAMERA_SYSTEM.md](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/docs/MULTI_CAMERA_SYSTEM.md) & [docs/MULTI_CAMERA_IMPLEMENTATION_REPORT.md](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/docs/MULTI_CAMERA_IMPLEMENTATION_REPORT.md)

### Modified Files
- [app/core/config.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/core/config.py) & [.env.example](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/.env.example)
- [app/core/url_validator.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/core/url_validator.py) & [app/core/upload_validator.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/core/upload_validator.py)
- [app/camera/source.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/camera/source.py), [app/camera/rtsp_source.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/camera/rtsp_source.py), [app/camera/webcam_source.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/camera/webcam_source.py), [app/camera/file_source.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/camera/file_source.py), [app/camera/manager.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/camera/manager.py)
- [app/db/models.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/db/models.py) & [app/db/session.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/db/session.py)
- [app/schemas/camera.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/schemas/camera.py) & [app/schemas/violation.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/schemas/violation.py)
- [app/api/routes/cameras.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/api/routes/cameras.py), [app/api/routes/stream.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/api/routes/stream.py), [app/api/routes/inference.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/api/routes/inference.py), [app/api/routes/analytics.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/api/routes/analytics.py), [app/api/routes/violations.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/api/routes/violations.py), [app/core/report_generator.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/core/report_generator.py)
- [app/static/index.html](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/static/index.html), [app/static/app.js](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/static/app.js), [app/static/style.css](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/static/style.css)

---

## 2. Existing Features Preserved

- **Demo Feed (`POST /api/v1/demo/start` & `#btn-demo-start`)**: Preserved intact with `Visuals/ppe-detection-demo.mp4` (`test_assets/sample.avi` fallback), marked `is_demo=True`, and integrated into the existing `#camera-select` dropdown.
- **Detection Pipeline, Auth, RBAC, Danger Zones, Analytics & Exports**: No model changes, no disabled auth, no weakened security headers, and full backward compatibility with `tests/conftest.py` mocked fixtures.

---

## 3. Technology Conflicts Evaluated & Resolved

| Conflict Discovered | Alternatives Evaluated | Selected Solution & Why |
|---|---|---|
| **Credential encryption at rest without `cryptography` package** (missing in `.venv` & `requirements/base.txt`) | 1) Install new `cryptography` wheel; 2) Base64 obfuscation (rejected as insecure); 3) Pure-stdlib HKDF-SHA256 CTR + HMAC-SHA256 Encrypt-then-MAC | **Option 3**: Zero new dependencies, works offline cleanly, provides authenticated encryption keyed outside the DB (`CAMERA_CREDENTIALS_KEY`), and eliminates plaintext RTSP passwords from `cameras.source_uri`. |
| **Async FastAPI vs. Blocking OpenCV RTSP/VideoCapture** | 1) Direct `cv2.VideoCapture` in default pool (risks 30s+ thread stalls); 2) TCP socket preflight + bounded `OPENCV_FFMPEG_CAPTURE_OPTIONS` + `asyncio.wait_for` in capture threads | **Option 2**: Dead RTSP hosts fail fast within `timeout_seconds`, preserving event loop responsiveness and preventing executor starvation. |
| **Multi-camera preview grid vs. Browser HTTP/1.1 6-connection cap** | 1) N simultaneous persistent MJPEG `<img src="/stream/...">` tags (deadlocks browser API calls); 2) WebRTC SFU server; 3) Persistent MJPEG for focused view + `/cameras/{id}/snapshot` thumbnails for fleet cards | **Option 3**: Preserves existing MJPEG + WebSocket transport for the focused live feed while rendering responsive fleet cards without exhausting browser connection pools. |
| **Concurrent inference on shared PyTorch/ONNX `PPEDetector` + `PoseEstimator`** | 1) Unsynchronized multi-thread `.detect()` calls (races shared metrics & YOLO state); 2) One model per camera (high RAM OOM risk); 3) Dedicated bounded `ThreadPoolExecutor` + `_infer_lock` | **Option 3**: Shares one loaded detector + pose estimator cleanly across cameras with bounded CPU/memory overhead and per-camera `inference_ms` reporting. |
| **Browser Webcam vs. Server OpenCV Webcam** | 1) Relaxing `Permissions-Policy: camera=()` and rewriting frontend to stream WebRTC frames; 2) Honest server-side OpenCV host scanning (`CAP_DSHOW`/default) | **Option 2**: Avoids CSP/Permissions-Policy weakening and matches where OpenCV + YOLO actually execute; clearly labeled as Host OpenCV Webcam in the UI. |
| **SQLite `ALTER TABLE` schema evolution without Alembic directory** | 1) Drop/recreate DB (forbidden); 2) Bootstrap Alembic from scratch; 3) Idempotent additive `ALTER TABLE` statements with SQLite-safe constant defaults in `app/db/session.py` | **Option 3**: Preserves existing SQLite data (`ppe_detection.db`) safely across restarts. |

---

## 4. Dependency & Database Changes

- **Dependencies Changed**: None (`0` packages added or removed).
- **Database Changes**: Additive nullable/defaulted columns on `cameras` (`location`, `is_demo`, `enabled`, `operational_status`, `last_error`, `last_connected_at`, `timeout_seconds`, `encrypted_credentials`, `metadata_json`, `updated_at`); `Violation.camera_id` set `nullable=True` in ORM for historical compatibility. Zero existing records modified or deleted.

---

## 5. Verification Results (Post-Final Edit)

- `.\.venv\Scripts\pytest.exe tests/ -q`: **86 passed in 15.03s** (all 76 baseline tests + 10 new multi-camera unit & integration tests).
- `.\.venv\Scripts\ruff.exe check app/core/ app/camera/ app/db/ app/schemas/camera.py app/schemas/violation.py app/api/routes/ tests/unit/test_multi_camera_unit.py tests/integration/test_multi_camera_api.py`: **All checks passed!**
- `.\.venv\Scripts\bandit.exe -r app/ -ll -q`: **0 Medium/High issues**.
- `node --check app/static/app.js`: Exited `0`.
- `git diff --check`: Exited `0`.

---

## 6. Deferred / Not Implemented & Rollback Guidance

- **Not Implemented (Deliberate Scope Boundaries)**:
  - Browser-side client WebRTC webcam capture (`getUserMedia` upload stream), as all CV inference runs server-side.
  - GPU-batched multi-stream TensorRT/DeepStream pipelines or ONVIF auto-discovery (`WS-Discovery` multicast is outside safe LAN constraints).
  - Real physical RTSP camera hardware / live USB webcam hardware verification (tested with real local OpenCV video decode + TCP preflight + in-memory `_FakeCameraSource` unit harness).
- **Rollback Guidance**:
  - Added database columns on `cameras` are strictly additive (`NULL` / defaulted), so reverting application files (`app/`, `tests/`, `.env.example`, `docs/`) restores prior v3.0 behavior cleanly without breaking existing rows.
