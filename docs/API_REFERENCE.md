# API Reference — SiteGuard (`/api/v1`)

All REST endpoints are prefixed with `/api/v1` (except `/frames/{file_path}`, `/uploads/{filename}`, `/`, and `/login`). When `AUTH_ENABLED=true`, callers authenticate via either `siteguard_session` `HttpOnly` cookie (with `X-CSRF-Token` on mutations) or `Authorization: Bearer <token>`.

---

## 1. Authentication (`/api/v1/auth`)

| Method & Path | Roles | Purpose | Status Codes |
|---|---|---|---|
| `GET /auth/status` | Public | Returns `{"auth_enabled": bool}` | `200` |
| `POST /auth/login` | Public (rate-limited) | Verify Argon2id credentials, set session/CSRF cookies, return Bearer JWT | `200`, `401`, `429` |
| `POST /auth/logout` | Any authenticated | Insert JWT `jti` into `revoked_tokens`, clear cookies | `200` |
| `GET /auth/me` | Authenticated (or dev) | Return `{sub, role, cams, auth_enabled, authenticated}` | `200`, `401` |
| `GET /auth/users` | `admin` | List users (IDs, roles, camera scope — no password hashes) | `200`, `401`, `403` |
| `POST /auth/users` | `admin` | Provision new user (`username`, `password >=10 chars`, `role`, `allowed_camera_ids`) | `201`, `400`, `403`, `409` |

**Example `POST /api/v1/auth/login` Request:**
```json
{
  "username": "supervisor",
  "password": "<your-password>"
}
```
**Example Response (`200 OK`):**
```json
{
  "access_token": "<jwt-token>",
  "token_type": "bearer",
  "role": "supervisor",
  "username": "supervisor",
  "expires_in": 3600
}
```

---

## 2. Camera Registry & Multi-Camera Lifecycle (`/api/v1/cameras`)

| Method & Path | Roles | Purpose |
|---|---|---|
| `GET /cameras` | `admin`, `supervisor`, `viewer` | List permitted cameras with redacted URIs & live operational status |
| `POST /cameras` | `admin` | Register camera (`rtsp`, `webcam`, `file`); blocks SSRF & duplicate names/URIs (`409`); encrypts RTSP creds at rest |
| `GET /cameras/discover/webcams` | `admin`, `supervisor` | Enumerate available host OpenCV webcam indices without disrupting active devices |
| `POST /cameras/test-connection` | `admin` (rate-limited) | Pre-save SSRF + TCP preflight + frame probe (`reachable`, `latency_ms`, `width`, `height`) |
| `POST /cameras/upload-video` | `admin` (rate-limited) | Multipart upload (`.mp4`/`.avi`/`.mov`/`.mkv`/`.webm`, `<=50 MB`, `<=600s`) registered as prerecorded source (`201`) |
| `GET /cameras/{camera_id}` | `admin`, `supervisor`, `viewer` | Single camera details (IDOR checked) |
| `PUT` / `PATCH /cameras/{camera_id}` | `admin` | Partial/full config edit, update/clear credentials, enable/disable |
| `DELETE /cameras/{camera_id}` | `admin` | Stop stream, delete camera DB row, unlink owned `uploads/camera_videos/` clip (`204`) |
| `POST /cameras/{camera_id}/test` | `admin`, `supervisor` (rate-limited) | Probe saved source connectivity and update honest DB `operational_status` |
| `GET /cameras/{camera_id}/status` | `admin`, `supervisor`, `viewer` | Live status, reconnect attempts, frames processed, and counts |
| `GET /cameras/{camera_id}/snapshot` | `admin`, `supervisor`, `viewer` | Cached bounded thumbnail JPEG (`480×270`, `Cache-Control: no-store`) while running |
| `POST /cameras/{camera_id}/start` | `admin`, `supervisor` | Start background capture + inference loop |
| `POST /cameras/{camera_id}/stop` | `admin`, `supervisor` | Stop loop and release OpenCV handles |

**Example `POST /api/v1/cameras` Error (`400 Bad Request` SSRF Blocked):**
```json
{"detail": "IP address 169.254.169.254 falls in a forbidden link-local/metadata/multicast range."}
```

---

## 3. Streams & Safety Zones

| Method & Path | Roles | Purpose |
|---|---|---|
| `GET /stream/{camera_id}` & `/cameras/{camera_id}/stream` | `admin`, `supervisor`, `viewer` | Authenticated MJPEG (`multipart/x-mixed-replace; boundary=frame`, `Cache-Control: no-store`) |
| `WS /ws/{camera_id}` | `admin`, `supervisor`, `viewer` | Live worker tracking matrix, compliance rate, and FPS telemetry JSON |
| `GET /cameras/{camera_id}/zones` | `admin`, `supervisor`, `viewer` | List saved normalized `[0, 1]` danger-zone polygons |
| `POST /cameras/{camera_id}/zones` | `admin`, `supervisor` | Create polygon zone (`points >= 3`) and refresh active `CameraManager` (`201`) |
| `DELETE /cameras/{camera_id}/zones/{zone_id}` | `admin`, `supervisor` | Delete polygon zone and refresh active loop (`204`) |

---

## 4. Inference, Demo, Violations, Analytics & Files

| Method & Path | Roles | Purpose |
|---|---|---|
| `POST /demo/start` | `admin`, `supervisor` | Launch bundled construction demo feed (`Visuals/ppe-detection-demo.mp4`) |
| `POST /inference/image` | `admin`, `supervisor` (rate-limited) | Single-frame JPEG/PNG/BMP/WEBP upload PPE & pose inspection |
| `POST /inference/video` | `admin`, `supervisor` (rate-limited) | Batch video clip inspection (`max_frames` `1..300`) returning annotated MP4 URL |
| `GET /violations` | `admin`, `supervisor`, `viewer` | Paginated incidents filtered by `camera_id`, `violation_type`, `severity`, `resolved`, `from`, `to` |
| `GET /violations/{id}` | `admin`, `supervisor`, `viewer` | Fetch single violation record |
| `PATCH /violations/{id}/resolve` | `admin`, `supervisor` | Resolve violation (attributes `resolved_by` to authenticated user) |
| `GET /violations/export` | `admin`, `supervisor`, `viewer` | Download filtered `violations.csv` |
| `GET /violations/report/pdf` | `admin`, `supervisor`, `viewer` (rate-limited) | Download generated `ppe_safety_audit_report.pdf` (`fpdf2`) |
| `GET /analytics/summary` | `admin`, `supervisor`, `viewer` | KPIs, `by_type`, `by_severity`, `by_camera`, `camera_summaries`, live compliance |
| `GET /analytics/timeseries` | `admin`, `supervisor`, `viewer` | Hourly or daily violation time series (`bucket=hour|day`, optional `camera_id`) |
| `GET /frames/{file_path}` | `admin`, `supervisor`, `viewer` | Authenticated violation evidence JPEG retrieval (IDOR + path-traversal checked) |
| `GET /uploads/{filename}` | `admin`, `supervisor`, `viewer` | Authenticated Upload Inspector output media (`Cache-Control: no-store`) |
| `GET /health` | Public | Minimal liveness JSON (`status`, `model_loaded`, `cameras_active`, `backend`, `estimated_fps`, `auth_enabled`) |
| `GET /metrics` | `admin`, `supervisor`, `viewer` | Live active camera count snapshots |
| `GET /system/telemetry` | `admin`, `supervisor` | Engine backends, paths (redacted in `prod`), confidence thresholds, FPS |
| `GET /metrics/prometheus` | `admin`, `supervisor` | Prometheus text metrics (`ppe_cameras_active`, `ppe_inference_latency_ms`, etc.) |
