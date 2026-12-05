# Project Structure — SiteGuard

Verified repository layout excluding ignored local runtime directories (`.venv/`, `.git/`, `__pycache__/`, `violation_frames/`, `uploads/`, `*.db`):

```text
Construction-PPE-Detection/
├── app/
│   ├── main.py                      # FastAPI app factory, lifespan, SecurityHeadersMiddleware, / & /login gates
│   ├── alerts/                      # Alert delivery handlers (DB, Email, Webhook, Dispatcher)
│   │   ├── base.py                  # Abstract AlertHandler & AlertResult
│   │   ├── db_handler.py            # Async SQLAlchemy violation + alert_log persistence
│   │   ├── dispatcher.py            # Concurrent alert fan-out with error isolation
│   │   ├── email_handler.py         # Optional async SMTP alert sender with evidence attachment
│   │   └── webhook_handler.py       # Optional JSON webhook dispatcher (Slack / generic HTTP)
│   ├── api/
│   │   ├── deps.py                  # App-state dependency accessors (detector, camera_manager)
│   │   └── routes/                  # Modular /api/v1 routers
│   │       ├── analytics.py         # Per-camera & site summary and time-series endpoints
│   │       ├── auth.py              # Login, logout revocation, /me, admin user provisioning
│   │       ├── cameras.py           # Camera CRUD, probes, webcam scan, video upload, snapshot, start/stop
│   │       ├── files.py             # Authenticated violation frame & upload output serving
│   │       ├── health.py            # Health liveness, runtime metrics, telemetry, Prometheus exposition
│   │       ├── inference.py         # Single image, batch video upload inspector & /demo/start
│   │       ├── stream.py            # Authenticated MJPEG streams & WebSocket telemetry
│   │       ├── violations.py        # Filtering, resolution, CSV export & PDF audit reports
│   │       └── zones.py             # Camera polygon danger-zone CRUD + live refresh
│   ├── camera/
│   │   ├── source.py                # CameraSource ABC, ProbeResult, OperationalStatus enum
│   │   ├── rtsp_source.py           # RTSP/RTSPS source with TCP preflight & OpenCV timeout options
│   │   ├── webcam_source.py         # Host OpenCV webcam capture & non-disruptive hardware scan
│   │   ├── file_source.py           # Demo feed adapter & prerecorded video loop source
│   │   └── manager.py               # Bounded multi-camera lifecycle, inference lock & reconnect loop
│   ├── core/
│   │   ├── config.py                # Pydantic settings & fail-closed prod/staging validator
│   │   ├── security.py              # Argon2id, PyJWT HS256, CSRF double-submit, RBAC, IDOR checks
│   │   ├── crypto.py                # HKDF-SHA256 + CTR-PRF + HMAC-SHA256 RTSP credential encryption
│   │   ├── url_validator.py         # SSRF blocking, DNS-rebinding checks & media path confinement
│   │   ├── upload_validator.py      # Streaming upload size cap, magic-byte & video duration checks
│   │   ├── rate_limit.py            # Thread-safe sliding-window IP rate limiter
│   │   ├── audit.py                 # Structured security audit logging (without secret exposure)
│   │   ├── detector.py              # Dual PyTorch / ONNX Runtime YOLOv8 PPE detector
│   │   ├── pose.py                  # Dual PyTorch / ONNX Runtime COCO-17 pose estimator
│   │   ├── tracker.py               # Constant-velocity prediction + Hungarian IoU tracker
│   │   ├── ppe_assigner.py          # Pose-aligned head/face/torso PPE binding & smoother
│   │   ├── safety_zones.py          # Ray-casting polygon containment, ankle contact & machinery proximity
│   │   ├── violation_checker.py     # Per-track persistence & cooldown violation evaluator
│   │   ├── frame_annotator.py       # Bounding boxes, skeleton overlays, danger zones & HUD banners
│   │   ├── report_generator.py      # Automated fpdf2 PDF compliance audit report builder
│   │   └── logging.py               # Root & module logging formatter
│   ├── db/
│   │   ├── models.py                # SQLAlchemy 2.0 ORM tables (users, cameras, zones, violations, etc.)
│   │   └── session.py               # Async engine, session factory & additive schema column migrations
│   ├── schemas/                     # Pydantic v2 request/response schemas (alert, camera, violation, zone)
│   └── static/                      # Enterprise web console (login.html, index.html, app.js, style.css)
├── docker/                          # Production & development Dockerfiles (non-root appuser)
├── docs/                            # Technical, security, testing, audit, research & academic docs
├── legacy/                          # Archived baseline reference scripts (webcam.py, yolo_env.yml, old reqs)
├── Model/                           # Weights: ppe.pt (PyTorch), ppe.onnx, yolo11n-pose.onnx
├── requirements/                    # Split manifests: base.txt, dev.txt, prod.txt
├── scripts/                         # CLI utilities: export_onnx.py, benchmark.py, create_user.py
├── test_assets/                     # Compact sample test clips (sample.avi, sample.mp4)
├── tests/
│   ├── unit/                        # Isolated unit tests (CV, crypto, SSRF, security, manager)
│   └── integration/                 # FastAPI ASGI HTTP + in-memory SQLite integration suites
├── Visuals/                         # Demo video & documentation media assets
├── .github/                         # CI tests/Bandit/pip-audit workflow, Docker build, Dependabot, templates
├── DESIGN.md                        # Visual system & interaction design tokens
├── PRODUCT.md                       # Functional scope & role workflows
├── LICENSE                          # Scoped copyright & license statement
├── THIRD_PARTY_NOTICES.md           # Preserved upstream MIT & dependency license notices
├── pyproject.toml                   # Package metadata, Ruff lint & Pytest configuration
└── yolo11n-pose.pt                  # Ultralytics COCO-17 pose checkpoint
```
