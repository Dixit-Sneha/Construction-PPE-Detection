# SiteGuard Multi-Camera Onboarding & Streaming System

**Project:** SiteGuard – AI-Based Construction Site PPE Compliance and Spatial Safety Monitoring  
**Version:** 3.0.0

---

## 1. Architecture Overview

SiteGuard uses a modular camera source and bounded processing pipeline built directly on top of the existing FastAPI + OpenCV + YOLOv8/ONNX + SQLAlchemy application:

```
Camera Registry (SQLite/PostgreSQL `cameras` + Encrypted Credentials)
        │
CameraSource Abstraction (app/camera/source.py)
  ├── RTSPSource    (app/camera/rtsp_source.py)    — SSRF-validated IP/RTSP streams + TCP preflight
  ├── WebcamSource  (app/camera/webcam_source.py)  — Host OpenCV webcam devices + safe probe
  └── FileSource    (app/camera/file_source.py)    — Demo Feed adapter & prerecorded clips
        │
CameraManager Lifecycle Engine (app/camera/manager.py)
  ├── Bounded active camera cap (`MAX_ACTIVE_CAMERAS`)
  ├── Shared thread-safe inference executor + `_infer_lock` (`PPEDetector` + `PoseEstimator`)
  ├── Controlled reconnect loop with exponential backoff
  └── Dual JPEG buffers (640×480 live MJPEG + 480×270 fleet snapshot)
        │
Existing PPE Vision & Alerting Pipeline
  ├── Hungarian IoU Tracker & Temporal PPE Smoother
  ├── Polygon Danger Zones & Machinery Proximity Checks
  └── Camera-Attributed Violations, Alerts, Analytics & PDF Reports
```

---

## 2. Camera Source Types

| Source Type | Database Value | Live? | Description |
|---|---|---|---|
| **Site Demo Feed** | `file` (`is_demo=true`) | Prerecorded | Preserved bundled construction site demo video (`Visuals/ppe-detection-demo.mp4`, fallback `test_assets/sample.avi`). Triggered via **Run Demo Video** (`POST /api/v1/demo/start`) or the unified camera selector. |
| **RTSP / IP Network Camera** | `rtsp` | Live | Network cameras (`rtsp://` or `rtsps://`) with SSRF validation, bounded TCP preflight, optional encrypted credentials, and exponential-backoff reconnection. |
| **Server Host Webcam** | `webcam` | Live | Local USB/integrated cameras attached directly to the SiteGuard backend host machine, enumerated via OpenCV (`GET /api/v1/cameras/discover/webcams`). |
| **Prerecorded Video Source** | `file` (`is_demo=false`) | Prerecorded | Uploaded clips stored under `uploads/camera_videos/` or server files within `ALLOWED_MEDIA_DIRS`. Explicitly badged as **Prerecorded** in UI and telemetry. |

> **Important Webcam Distinction:** Browser `navigator.mediaDevices.enumerateDevices()` lists devices attached to the **user's browser**, whereas SiteGuard's CV pipeline runs on the **backend server** using OpenCV. SiteGuard never mixes browser device indices with OpenCV host indices and only lists verified host OpenCV devices.

---

## 3. Existing Selector & Dashboard Integration

- **Unified Primary Selector (`#camera-select`)**: Preserves the original single selector inside Live Monitor and organizes feeds into `<optgroup>` sections (**Demo Feed**, **RTSP / IP Network Cameras**, **Server Local Webcams**, **Prerecorded Video Sources**) with honest status tags.
- **Fleet Management Grid (`#fleet-grid`)**: Responsive card grid displaying status badges (`Configured`, `Connecting`, `Online`, `Reconnecting`, `Offline`, `Stopped`, `Error`), location/zone, redacted source URI, last connection timestamp, diagnostics, bounded snapshot thumbnails, and role-aware controls (**View Feed**, **Test**, **Start/Stop**, **Edit**, **Delete** with confirmation modal).

---

## 4. How to Add & Test a Camera

1. Sign in with an **`admin`** account (required for onboarding/editing/deleting sources; `supervisor` may test/start/stop assigned sources; `viewer` may monitor).
2. Click **Add Camera** in Live Monitor.
3. Enter **Camera Name**, optional **Location / Site Zone**, and choose **Access Scope** (`site` or `private`).
4. Select the **Source Type**:
   - **RTSP / IP Network Camera**: Enter `rtsp://...`, timeout seconds, and optional username/password. Click **Test Connection** to run SSRF validation, TCP reachability check, and single-frame decode probe before saving.
   - **Server Host Webcam**: Click **Scan Server Webcams** to discover accessible host indices (active streams are not interrupted during scanning).
   - **Prerecorded Video Source**: Upload an MP4, MOV, AVI, MKV, or WEBM clip (max `MAX_VIDEO_UPLOAD_BYTES` = 50 MB and `CAMERA_VIDEO_MAX_DURATION_SECONDS` = 600 s) or enter an allowed media path.
5. Click **Save Camera**, then select it or click **Start** to begin detection and live streaming.

---

## 5. Backend API Endpoints

All endpoints sit under `/api/v1` and require authentication when `AUTH_ENABLED=true`:

| Method & Path | Roles | Purpose |
|---|---|---|
| `GET /api/v1/cameras` | `admin`, `supervisor`, `viewer` | List permitted cameras with honest live status & redacted URIs |
| `POST /api/v1/cameras` | `admin` | Register camera (separates & encrypts RTSP credentials; blocks duplicates & SSRF) |
| `GET /api/v1/cameras/{id}` | `admin`, `supervisor`, `viewer` | Get single camera details |
| `PUT` / `PATCH /api/v1/cameras/{id}` | `admin` | Edit camera config, update/clear credentials, or enable/disable source |
| `DELETE /api/v1/cameras/{id}` | `admin` | Stop active processing, delete camera record, and clean up private uploads |
| `GET /api/v1/cameras/discover/webcams` | `admin`, `supervisor` | Safely enumerate available backend OpenCV webcam indices |
| `POST /api/v1/cameras/test-connection` | `admin` | Rate-limited pre-save SSRF/TCP/OpenCV connectivity probe |
| `POST /api/v1/cameras/{id}/test` | `admin`, `supervisor` | Rate-limited connectivity probe persisting real status/errors |
| `POST /api/v1/cameras/upload-video` | `admin` | Validate & register an uploaded prerecorded video source |
| `POST /api/v1/cameras/{id}/start` | `admin`, `supervisor` | Start isolated background capture + inference loop |
| `POST /api/v1/cameras/{id}/stop` | `admin`, `supervisor` | Stop background processing and release hardware/network handles |
| `GET /api/v1/cameras/{id}/status` | `admin`, `supervisor`, `viewer` | Live operational status, reconnect attempts, and frame counts |
| `GET /api/v1/cameras/{id}/snapshot` | `admin`, `supervisor`, `viewer` | Bounded thumbnail JPEG (`480×270`, `Cache-Control: no-store`) for fleet cards |
| `GET /api/v1/stream/{id}` & `/cameras/{id}/stream` | `admin`, `supervisor`, `viewer` | Authenticated MJPEG live stream (`Cache-Control: no-store`) |
| `WS /api/v1/ws/{id}` | `admin`, `supervisor`, `viewer` | Per-camera bounded WebSocket detection/worker telemetry |
| `POST /api/v1/demo/start` | `admin`, `supervisor` | Preserved one-click Site Demo Feed launcher |

---

## 6. Database Schema Changes

Additive, non-destructive column extensions to `cameras` (applied via `_add_missing_columns` in `app/db/session.py` alongside ORM models in `app/db/models.py`):

- `location` (`VARCHAR(120)`), `is_demo` (`BOOLEAN`), `enabled` (`BOOLEAN`)
- `operational_status` (`VARCHAR(24)`: `configured | connecting | online | reconnecting | offline | stopped | error`)
- `last_error` (`VARCHAR(500)`), `last_connected_at` (`DATETIME`), `updated_at` (`DATETIME`)
- `timeout_seconds` (`FLOAT`, default `8.0`), `encrypted_credentials` (`TEXT`), `metadata_json` (`TEXT`)
- `violations.camera_id` updated in ORM to allow nullable historical unattributed events cleanly without modifying or deleting existing records.

---

## 7. Streaming Approach & Concurrency

- **Primary View vs. Fleet Grid**: Over HTTP/1.1, opening many simultaneous persistent MJPEG connections starves the browser's 6-connection origin pool. Therefore, only the active Live Monitor viewport uses persistent MJPEG (`/stream/{id}`) + WebSocket telemetry (`/ws/{id}`), while fleet overview cards fetch lightweight `/cameras/{id}/snapshot` JPEGs (`480×270`).
- **Shared Model Thread Safety**: One shared `PPEDetector` and optional `PoseEstimator` execute inside a bounded inference `ThreadPoolExecutor(max_workers=MAX_INFERENCE_WORKERS)` serialized with `threading.Lock()` so PyTorch/YOLO never suffers concurrent forward-pass races or OOM from duplicate model instances.
- **Lifecycle Isolation**: Stopping or failing one camera only affects that camera's `asyncio.Task` and source handle; viewer disconnects never shut down background processing needed by violation detection or other viewers.

---

## 8. Security Controls

- **RBAC & IDOR**: `require_roles` + `check_camera_access` enforce access on all endpoints, snapshots, MJPEG streams, WebSockets, analytics, and evidence frames.
- **SSRF Protection (`app/core/url_validator.py`)**: Rejects non-`rtsp`/`rtsps` schemes, control characters, invalid ports, link-local/cloud-metadata/multicast IP ranges (`169.254.0.0/16`, `fe80::/10`, etc.), and blocks loopback/private ranges unless explicitly permitted by `ALLOW_PRIVATE_RTSP_HOSTS=true` or listed in `ALLOWED_RTSP_HOSTS`. Both registration and pre-dial TCP preflight re-resolve hostnames to mitigate DNS rebinding.
- **Credential Encryption at Rest (`app/core/crypto.py`)**: Extracted RTSP credentials are encrypted using pure-stdlib HKDF-SHA256 + SHA-256 CTR + HMAC-SHA256 (Encrypt-then-MAC, versioned `enc:v1:...`), stored only in `cameras.encrypted_credentials`, never returned to the frontend (`source_uri` stores sanitized URI without password and API responses format `***:***`), and reconstructed strictly in memory inside `CameraManager`.
- **Upload Security (`app/core/upload_validator.py`)**: Verifies video magic bytes, limits size (`50 MB`) and duration (`600 s`), generates UUID filenames inside `uploads/camera_videos/`, verifies OpenCV readability, and removes owned files on camera deletion.

---

## 9. Configuration & Resource Limits

Configured cleanly in `.env` / [app/core/config.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/core/config.py):

- `CAMERA_CREDENTIALS_KEY`: Secret key for encrypting stored camera credentials (required in `prod`/`staging`).
- `MAX_ACTIVE_CAMERAS` (`4`), `MAX_INFERENCE_WORKERS` (`1`), `CAMERA_MAX_FPS` (`10.0`), `STREAM_MAX_FPS` (`25.0`)
- `CAMERA_CONNECT_TIMEOUT_SECONDS` (`8.0`), `CAMERA_READ_TIMEOUT_SECONDS` (`5.0`)
- `CAMERA_RECONNECT_MAX_ATTEMPTS` (`5`), `CAMERA_RECONNECT_BACKOFF_SECONDS` (`2.0`)
- `PREVIEW_WIDTH` (`480`), `PREVIEW_HEIGHT` (`270`), `PREVIEW_JPEG_QUALITY` (`70`)
- `CAMERA_VIDEO_MAX_DURATION_SECONDS` (`600`), `CAMERA_TEST_RATE_LIMIT_MAX` (`15` / `60s`)

---

## 10. Troubleshooting & Known Limitations

- **Private LAN RTSP blocked (HTTP 400)**: Set `ALLOW_PRIVATE_RTSP_HOSTS=true` or add specific IPs/hostnames to `ALLOWED_RTSP_HOSTS` in `.env`.
- **No host webcams listed in Docker / headless Linux**: Expected when running inside a Linux container without `/dev/video*` passthrough; use RTSP IP cameras or prerecorded video sources instead.
- **Multi-camera throughput on CPU**: Because `PPEDetector` runs one shared model with bounded inference concurrency (`MAX_INFERENCE_WORKERS=1` by default), effective per-camera FPS scales inversely with active camera count on CPU-only hosts.
- **Physical RTSP / USB cameras**: Real LAN IP camera / physical USB hardware testing requires local hardware on the deployment host; automated tests validate RTSP TCP/OpenCV timeout handling and multi-camera lifecycle against deterministic in-memory/file sources and local unit probes.
