# Testing & Empirical Evaluation Report — SiteGuard

**Date:** 2026-12-06  
**Environment:** Windows 11, Python `3.12.4`, CPU (`onnxruntime 1.32.0` CPUExecutionProvider, `torch 2.15.0`, `opencv-python 5.1.0.95`), FastAPI `0.165.0`, SQLAlchemy `2.1.9` (`aiosqlite`).

---

## 1. Automated Software & Security Test Suite

Command executed after final source modifications:
```powershell
.\.venv\Scripts\pytest.exe tests/ -q
```
**Observed Result:** **`87 passed`** (`0 failed`, `0 skipped`).

| Suite File | Cases | Verified Scope |
|---|---|---|
| `tests/unit/test_alert_dispatcher.py` | 4 | Fan-out dispatching, failing-handler isolation |
| `tests/unit/test_config.py` | 3 | Settings defaults, environment overrides, DB URL config |
| `tests/unit/test_multi_camera_unit.py` | 5 | HKDF-CTR-HMAC encryption & tamper check, RTSP masking/injection, SSRF policy, bounded concurrency & reconnect/offline lifecycle with `_FakeCameraSource` |
| `tests/unit/test_ppe_assigner.py` | 10 | Keypoint-guided head/torso assignment, vest/hardhat overlap geometry |
| `tests/unit/test_safety_zones.py` | 4 | Ray-casting polygon containment, ankle-priority foot estimation, machinery proximity margins |
| `tests/unit/test_security_units.py` | 5 | Argon2id hashing, JWT algorithm/claims rejection, prod config validation fail-closed checks |
| `tests/unit/test_tracker.py` | 7 | IoU matrix, greedy match, confirmation hits, occlusion survival, track aging |
| `tests/unit/test_v3_cv_pipeline.py` | 5 | Hungarian global matching, Mask/Spatial rules, severity levels, ONNX Pose `(1, 56, N)` tensor decoding |
| `tests/unit/test_violation_checker.py` | 15 | Persistence timing, alert cooldowns, per-camera & per-track isolation |
| `tests/integration/test_api_health.py` | 2 | Liveness (`/api/v1/health`) and metrics (`/api/v1/metrics`) |
| `tests/integration/test_api_v3.py` | 8 | Frame URL normalization, violation resolution + PDF generation, zone CRUD, analytics, upload inference, Prometheus metrics, JWT & `/login` session |
| `tests/integration/test_api_violations.py` | 5 | Violation pagination, filtering, not-found handling, CSV export |
| `tests/integration/test_multi_camera_api.py` | 5 | Persistent camera CRUD + encrypted creds + duplicate `409`, SSRF & rate-limited connection tests, video upload registration & delete cleanup, snapshot auth & demo preservation, filtered analytics & legacy `camera_id=None` |
| `tests/integration/test_security_hardening.py` | 9 | Unauthenticated `401` blocking across endpoints, RBAC privilege boundaries, camera IDOR scoping, token revocation & CSRF enforcement, login rate limiting, upload magic bytes, SSRF redaction, security headers, `/` redirect |

---

## 2. Static Analysis, Dependency & Syntax Checks

| Tool & Command | Result | Scope |
|---|---|---|
| `.\.venv\Scripts\ruff.exe check app/main.py app/api/routes/cameras.py ...` | **All checks passed!** | Lint, imports, bugbear, simplify, upgrades |
| `.\.venv\Scripts\bandit.exe -r app/ -ll -q` | **Exit 0 (0 Medium/High findings)** | Static security AST scan across `app/` |
| `.\.venv\Scripts\pip-audit.exe --local --progress-spinner off` | **No known vulnerabilities found** | All installed packages in `.venv` |
| `node --check app/static/app.js` | **Exit 0** | Client JS syntax validity |
| `git diff --check` | **Exit 0** | Trailing whitespace / conflict markers |

---

## 3. Empirical Inference Backend Benchmark (Measured)

Command executed on workspace demo footage (`Visuals/ppe-detection-demo.mp4`, `20` frames after `3` warmup frames, confidence `0.50`, CPU host):
```powershell
.\.venv\Scripts\python.exe scripts/benchmark.py --frames 20
```

| Inference Backend | Mean Latency (ms) | Median p50 (ms) | Tail p95 (ms) | Throughput (FPS) | Avg Detections / Frame |
|---|---:|---:|---:|---:|---:|
| **PyTorch (`Model/ppe.pt`)** | `143.44 ms` | `74.75 ms` | `255.33 ms` | `6.97 FPS` | `5.00` |
| **ONNX Runtime (`Model/ppe.onnx`, CPUExecutionProvider)** | `84.86 ms` | `80.05 ms` | `100.34 ms` | `11.78 FPS` | `5.45` |

**Measured Observations:**
- Exporting YOLOv8 weights to ONNX Runtime reduced **mean CPU inference latency by 40.8%** (`143.44 ms -> 84.86 ms`), increased throughput **1.69×** (`6.97 -> 11.78 FPS`), and cut **p95 tail latency by 60.7%** (`255.33 ms -> 100.34 ms`).
- Note that `PoseEstimator` also supports dual PyTorch / ONNX Runtime execution (`Model/yolo11n-pose.onnx`, exported via `scripts/export_onnx.py`): clean-CPU `benchmark.py --frames 20` measured PPE PyTorch `84.01 ms` (`11.90 FPS`, p95 `136.13 ms`) vs. PPE ONNX Runtime `77.85 ms` (`12.85 FPS`, p95 `96.07 ms`), and Pose PyTorch `69.77 ms` (`14.33 FPS`) vs. Pose ONNX Runtime `77.75 ms` (`12.86 FPS`), enabling full ONNX-only runtime execution without importing `ultralytics`.
- Re-running `benchmark.py --frames 20` against the active `1280×714` site clip (`15,626` frames) while the live server simultaneously streamed ONNX inference yielded contended CPU timings: PPE PyTorch `200.74 ms` (`4.98 FPS`, p50 `92.80 ms`, p95 `477.57 ms`, `3.9` avg dets) vs. PPE ONNX Runtime `194.71 ms` (`5.14 FPS`, p50 `200.73 ms`, p95 `304.10 ms`, `4.1` avg dets), and Pose PyTorch `80.60 ms` (`12.41 FPS`, p95 `131.30 ms`) vs. Pose ONNX Runtime `163.42 ms` (`6.12 FPS`, p95 `299.77 ms`).

---

## 4. Temporal Smoother Simulation Ablation (Measured)

Using the deterministic RNG simulation in [scripts/benchmark.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/scripts/benchmark.py#L66-L93) (`100` frames, seed `42`, compliant worker wearing PPE with simulated `15%` detector false-negative frame drop rate):
- **Raw frame-by-frame evaluation**: `16` false violation frames emitted.
- **15-frame `PPEStatusSmoother` majority-vote window**: **`0` false violation frames** (**`100.0%` false-alarm reduction under simulated `15%` random dropout**).
- *Honest Boundary*: This measures suppression of random intermittent frame-drop noise on synthetic tracks; it does not replace real-world precision/recall measurement against a human-annotated multi-site video dataset.

---

## 5. Verification Boundaries & What Could Not Be Verified Locally

- **Detection Accuracy (mAP@50, Precision, Recall) on Custom Field Data**: `Model/ppe.pt` weights were inherited pre-trained from upstream `2dedf6e`; no labeled validation dataset (`images/` + `labels/`) is stored inside the repository to compute held-out mAP locally.
- **Physical RTSP IP Camera & USB Webcam Hardware**: No external LAN RTSP camera or physical USB webcam was connected during automated CI/testing; RTSP probing, timeout bounding, and reconnect/offline transitions were verified via local TCP failure checks, `test_assets/sample.avi` OpenCV probing, and `_FakeCameraSource` unit tests.
- **Full Browser Interactive Click-Through**: Login redirects, API health, and cache headers (`Cache-Control: no-store`) were verified live against `127.0.0.1:8002`; full interactive admin onboarding/zone-drawing tests in Playwright remain future QA work.
