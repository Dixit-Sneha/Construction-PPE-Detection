# Configuration Reference — SiteGuard

All configuration is managed via Pydantic `Settings` ([app/core/config.py](../app/core/config.py)) and loaded from environment variables or a local `.env` file (never commit `.env`; copy from [.env.example](../.env.example)).

---

## 1. Environment Variables Reference

| Category | Variable | Default | Purpose |
|---|---|---|---|
| **Application** | `APP_ENV` | `dev` | Runtime profile (`dev`, `staging`, `prod`). `prod`/`staging` trigger fail-closed security validation. |
| | `LOG_LEVEL` | `INFO` | Logging verbosity (`DEBUG`, `INFO`, `WARNING`, `ERROR`). |
| | `HOST` / `PORT` | `127.0.0.1` / `8000` | Server bind host and TCP port. |
| | `ENABLE_API_DOCS_IN_PROD` | `false` | Disables `/docs`, `/redoc`, `/openapi.json` in `prod` unless `true`. |
| **Database** | `DATABASE_URL` | `sqlite+aiosqlite:///./ppe_detection.db` | Async SQLAlchemy connection string (supports `postgresql+asyncpg://...`). |
| **Models & Inference** | `MODEL_PATH` | `Model/ppe.pt` | YOLOv8 PPE PyTorch weights path. |
| | `ONNX_MODEL_PATH` | `Model/ppe.onnx` | Exported ONNX PPE detector model path. |
| | `INFERENCE_BACKEND` | `auto` | `auto` (prefers `.onnx` when present), `onnx`, or `pytorch`. |
| | `DETECTION_CONFIDENCE` | `0.5` | Minimum confidence score for PPE/Person detections. |
| | `ENABLE_POSE` | `true` | Enables COCO-17 pose keypoint estimation for body-region PPE binding. |
| | `POSE_MODEL_PATH` | `yolo11n-pose.pt` | Ultralytics PyTorch pose checkpoint path. |
| | `POSE_ONNX_MODEL_PATH` | `Model/yolo11n-pose.onnx` | Exported ONNX pose estimation path. |
| | `POSE_CONFIDENCE` | `0.5` | Confidence cutoff for pose detections. |
| **Safety & Tracking** | `REQUIRED_PPE` | `Hardhat,Safety Vest` | Comma-separated required items evaluated in compliance scoring. |
| | `ENABLE_PROXIMITY_ALERTS` | `true` | Flags workers near `machinery`/`vehicle` boxes (`CRITICAL`). |
| | `MACHINERY_PROXIMITY_RATIO` | `0.35` | Bounding-box margin multiplier around machinery/vehicles. |
| | `ENABLE_DANGER_ZONES` | `true` | Evaluates ankle/foot points against saved camera `SafetyZone` polygons. |
| | `ENABLE_TRACKING` | `true` | Enables per-camera `IoUTracker` + `PPEStatusSmoother`. |
| | `TRACK_IOU_THRESHOLD` | `0.3` | Minimum IoU threshold for bipartite track association. |
| | `TRACK_MAX_AGE` / `TRACK_MIN_HITS` | `30` / `3` | Track drop tolerance & frames needed to confirm an ID. |
| | `PPE_SMOOTHING_WINDOW` | `15` | Sliding-window majority vote length across frames. |
| **Multi-Camera & SSRF** | `ALLOW_PRIVATE_RTSP_HOSTS` | `false` | Permits RFC1918/loopback RTSP IPs when explicitly intended on trusted LANs. |
| | `ALLOWED_RTSP_HOSTS` | `""` | Comma-separated allowlist of specific LAN IPs/hostnames when global private access stays `false`. |
| | `SUPPORTED_CAMERA_SOURCE_TYPES` | `webcam,rtsp,file` | Allowed source types during camera creation & validation. |
| | `MAX_ACTIVE_CAMERAS` | `4` | Hard cap on concurrent background camera capture/inference tasks. |
| | `MAX_INFERENCE_WORKERS` | `1` | Inference thread pool workers shared behind `_infer_lock`. |
| | `CAMERA_CONNECT_TIMEOUT_SECONDS` | `8.0` | TCP preflight + RTSP handshake timeout. |
| | `CAMERA_READ_TIMEOUT_SECONDS` | `5.0` | Per-frame read timeout before treating stream as stalled. |
| | `CAMERA_RECONNECT_MAX_ATTEMPTS` | `5` | Maximum exponential-backoff reconnect attempts before marking `offline`. |
| | `CAMERA_RECONNECT_BACKOFF_SECONDS` | `2.0` | Initial backoff delay (doubles up to `30s` max). |
| | `CAMERA_MAX_FPS` / `STREAM_MAX_FPS` | `10.0` / `25.0` | Capture processing rate cap & MJPEG push rate cap. |
| | `PREVIEW_WIDTH` / `PREVIEW_HEIGHT` | `480` / `270` | Fleet thumbnail JPEG dimensions (`/snapshot`). |
| | `CAMERA_VIDEO_MAX_DURATION_SECONDS` | `600` | Max duration for registered uploaded video sources. |
| **Security & Auth** | `AUTH_ENABLED` | `false` (`true` recommended) | Enforces JWT/cookie authentication on dashboard & all sensitive APIs. |
| | `COOKIE_SECURE` | `false` (`true` in HTTPS/prod) | Sets `Secure` flag on session & CSRF cookies. |
| | `JWT_SECRET_KEY` | `""` | HS256 signing secret (`>=32` random chars required in `prod`/`staging`). |
| | `CAMERA_CREDENTIALS_KEY` | `""` | Root key for HKDF-CTR-HMAC RTSP password encryption at rest (required when storing creds in `prod`/`staging`). |
| | `JWT_EXPIRE_MINUTES` | `60` | Session token lifetime. |
| | `CORS_ALLOWED_ORIGINS` | `http://localhost:8000,http://127.0.0.1:8000` | Trusted browser origins for CORS & CSRF origin enforcement. |
| | `TRUSTED_HOSTS` | `localhost,127.0.0.1,test,testserver` | Allowed `Host` headers when `APP_ENV` is `prod`/`staging`. |
| **Alerts & Limits** | `ALERT_COOLDOWN_SECONDS` / `VIOLATION_PERSIST_SECONDS` | `10` / `10` | Per-worker violation trigger delay & repeat cooldown. |
| | `MAX_IMAGE_UPLOAD_BYTES` / `MAX_VIDEO_UPLOAD_BYTES` | `10 MB` / `50 MB` | Upload Inspector & camera video file size caps. |
| | `LOGIN_RATE_LIMIT_MAX` / `INFERENCE_RATE_LIMIT_MAX` / `CAMERA_TEST_RATE_LIMIT_MAX` | `10` / `20` / `15` | Per-IP sliding-window limits (60s window). |
| | `SENDER_EMAIL`, `RECEIVER_EMAIL`, `EMAIL_PASSWORD` | `""` | Optional SMTP alert settings (leave blank to disable email alerts). |
| | `WEBHOOK_URL` / `SLACK_WEBHOOK_URL` | `""` | Optional HTTP JSON webhook endpoint. |
