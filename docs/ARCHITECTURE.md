# SiteGuard System Architecture

This document explains the technical architecture, component interactions, concurrency boundaries, and data flows of **SiteGuard — AI-Based Construction Site PPE Compliance and Spatial Safety Monitoring**.

---

## 1. High-Level System Architecture

```mermaid
flowchart TD
    UI["Browser UI (login.html, index.html, app.js)"] -->|"HttpOnly JWT Cookie + X-CSRF-Token"| MW["FastAPI Gateway & SecurityHeadersMiddleware"]
    MW --> AUTH["Auth & RBAC/IDOR Layer (security.py, rate_limit.py)"]
    AUTH --> API["REST & WebSocket Routers (/api/v1/*)"]
    API --> CM["CameraManager (camera/manager.py)"]
    CM --> SRC["CameraSource Adapters (RTSPSource / WebcamSource / FileSource)"]
    CM --> INF["Bounded Inference Executor (_infer_lock)"]
    INF --> DET["PPEDetector (ONNX Runtime / PyTorch)"]
    INF --> POSE["PoseEstimator (COCO-17 ONNX / PyTorch)"]
    DET --> TRK["IoUTracker (Hungarian Assignment)"]
    POSE --> PA["Anatomical PPE & Spatial Assigner"]
    TRK --> PA
    PA --> SM["PPEStatusSmoother (15-frame Majority Vote)"]
    SM --> VC["ViolationChecker (Persistence & Cooldown)"]
    VC --> AD["AlertDispatcher (DB / Email / Webhook)"]
    API --> DB["Async SQLAlchemy (SQLite / PostgreSQL)"]
    CM --> DB
```

---

## 2. Camera Processing & Inference Pipeline Flow

```mermaid
sequenceDiagram
    participant C as CameraSource
    participant M as CameraManager
    participant I as Inference Executor (_infer_lock)
    participant T as IoUTracker + Smoother + Checker
    participant B as Browser UI

    C->>M: Async read_frame() via capture thread
    M->>I: Execute PPEDetector + PoseEstimator
    I-->>M: Detections + COCO-17 Poses + inference_ms
    M->>T: Update tracks -> Analyze anatomy/zones -> Smooth -> Check violations
    T-->>M: Tracked PersonStatus + ViolationEvent[]
    M->>B: Snapshot (/cameras/{id}/snapshot) & MJPEG (/stream/{id})
    M->>B: WebSocket telemetry (/ws/{id})
```

---

## 3. Concurrency, Thread Safety & Resource Isolation

1. **Async / Blocking OpenCV Boundary**: Synchronous OpenCV capture and encoding execute in background worker threads (`asyncio.to_thread`, `_io_executor`) with explicit RTSP TCP preflight timeouts so FastAPI's asyncio event loop never blocks.
2. **Shared Model Serialization (`_infer_lock`)**: One loaded `PPEDetector` and `PoseEstimator` run inside a bounded `ThreadPoolExecutor(max_workers=MAX_INFERENCE_WORKERS)` guarded by `threading.Lock()` to prevent multi-thread PyTorch model races and duplicated multi-hundred-MB RAM allocation across cameras.
3. **Stream Lifecycle Isolation**: Background capture/inference loops run independently of HTTP MJPEG and WebSocket viewers. Disconnecting a browser stops only that client's stream response.
4. **HTTP/1.1 Connection Pool Protection**: Fleet overview cards poll lightweight bounded JPEGs (`/api/v1/cameras/{id}/snapshot`, `480×270`), reserving persistent MJPEG + WebSocket connections for the active Live Monitor viewport.

---

## 4. Persistence Schema

SQLAlchemy ORM ([app/db/models.py](../app/db/models.py)) defines six core entities:
- `users`: Argon2id hashes, `role` (`admin` / `supervisor` / `viewer`), active flag, and optional `allowed_camera_ids` JSON scope.
- `revoked_tokens`: Revoked JWT `jti` identifiers persisted across restarts until expiry.
- `cameras`: Name, location, source type, redacted URI, `is_demo`, `enabled`, `operational_status`, `last_error`, `last_connected_at`, `timeout_seconds`, encrypted credential blob (`encrypted_credentials`), metadata JSON, and `owner_id`.
- `safety_zones`: Normalized `[0, 1]` polygon geofences linked per camera (`CASCADE` delete).
- `violations`: Camera-attributed safety events (`camera_id` nullable for historical compatibility), track ID, severity, confidence, frame evidence path, and resolution metadata.
- `alert_log`: Delivery audit records per notification handler (`db`, `email`, `webhook`).
