# Implementation Report — SiteGuard v3.0 Engineering Summary

**Project:** SiteGuard — AI-Based Construction Site PPE Compliance and Spatial Safety Monitoring  
**Status:** Implemented and Verified (`87` automated tests passing)

---

## 1. Summary of Completed Engineering Phases

Across the evolution from the initial `Construction-PPE-Detection` baseline (`2dedf6e`) to **SiteGuard v3.0**, the application underwent four major verified engineering upgrades without breaking backward compatibility:

### A. Computer Vision & Spatial Safety Pipeline
- **Multi-PPE & Spatial Semantics** ([ppe_assigner.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/core/ppe_assigner.py), [safety_zones.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/core/safety_zones.py)): Upgraded worker analysis beyond basic hardhat presence to evaluate `Hardhat`, `Safety Vest`, and optional `Mask` compliance, pose-aligned head/face/torso/ankle keypoints, ray-casting normalized polygon danger-zone intrusions (`point_in_polygon`), and worker–machinery/vehicle proximity buffers.
- **Optimal Bipartite Tracking & Temporal Smoothing** ([tracker.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/core/tracker.py), [violation_checker.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/core/violation_checker.py)): Upgraded tracking to Hungarian bipartite matching (`scipy.optimize.linear_sum_assignment`) with constant-velocity box prediction and isolated per-`(camera_id, track_id)` state timers plus a sliding-window `PPEStatusSmoother`.
- **ONNX Runtime Inference Acceleration** ([detector.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/core/detector.py), [pose.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/core/pose.py), [scripts/export_onnx.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/scripts/export_onnx.py)): Implemented letterbox preprocessing + class-aware OpenCV DNN NMS executing both `PPEDetector` (`Model/ppe.onnx`) and `PoseEstimator` (`Model/yolo11n-pose.onnx`, `(1, 56, 8400)` COCO-17 decoding) on `onnxruntime`.

### B. Enterprise Security Hardening & Authentication
- **Authentication & Sessions** ([security.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/core/security.py), [auth.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/api/routes/auth.py), [login.html](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/static/login.html)): Argon2id (`time_cost=3`, `memory_cost=65536`, `parallelism=4`) password hashing with dummy-hash timing equalization, strict `HS256` JWT claims (`jti`, `iss`, `aud`, `exp`, `iat`), `HttpOnly` cookie sessions + double-submit CSRF tokens, `RevokedToken` logout persistence, and server-side gating on `/` (`302` redirect to `/login`).
- **Authorization, Rate Limiting & Headers** ([main.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/main.py), [rate_limit.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/core/rate_limit.py), [audit.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/core/audit.py)): Server-side RBAC (`admin`, `supervisor`, `viewer`) + camera-level IDOR scoping (`check_camera_access`), sliding-window IP rate limiting, CSP, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Permissions-Policy`, and `Cache-Control: no-store`.

### C. Persistent Multi-Camera Onboarding & Streaming System
- **Credential Crypto & SSRF Controls** ([crypto.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/core/crypto.py), [url_validator.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/core/url_validator.py), [upload_validator.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/core/upload_validator.py)): Separates and encrypts RTSP credentials at rest via HKDF-SHA256 + CTR-PRF + HMAC-SHA256 (`enc:v1:`), blocks SSRF targets and DNS rebinding while supporting explicit private-LAN allowlisting, and validates uploaded video magic bytes, frame decodability, and duration limits.
- **Bounded Lifecycle & Reconnect** ([manager.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/camera/manager.py), [cameras.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/api/routes/cameras.py), [stream.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/api/routes/stream.py)): Bounded inference executor + `_infer_lock`, exponential-backoff RTSP/live reconnect, host webcam discovery, pre-save probe endpoint, per-camera `/snapshot` thumbnails + focused MJPEG/WebSocket streaming, and unified UI selector + fleet grid + onboarding/edit modal.

### D. Analytics, Incident Workflows & Audit Reporting
- **Incident Resolution, Filtered Analytics & PDF Reports** ([analytics.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/api/routes/analytics.py), [violations.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/api/routes/violations.py), [report_generator.py](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/app/core/report_generator.py)): Per-camera analytics summaries & time-series filtering, nullable legacy `camera_id` resilience, resolution notes attributed to authenticated principals, CSV exports, and `fpdf2` PDF audit reports.

---

## 2. Phase 5 Safe Improvements Status & Trade-Offs

Each engineering upgrade preserves the FastAPI + SQLAlchemy + OpenCV + vanilla JS stack without speculative rewrites:
- Kept shared `PPEDetector` + `PoseEstimator` behind `_infer_lock` rather than duplicating models per camera (prevents multi-hundred-MB RAM spikes on standard CPUs).
- Used `/cameras/{id}/snapshot` thumbnails on fleet overview cards while keeping MJPEG/WS on the focused camera stage (prevents browser HTTP/1.1 6-connection deadlocks).
- Updated root `LICENSE` with Scoped Split Licensing (`Copyright (c) 2026 Sneha Dixit. All Rights Reserved.`) paired with [THIRD_PARTY_NOTICES.md](../../THIRD_PARTY_NOTICES.md) preserving upstream MIT attribution and documenting `ultralytics` (`AGPL-3.0`) and `fpdf2` (`LGPL-3.0`) obligations.
- Consolidated intermediate sprint reports into `docs/archive/`, moved legacy root artifacts (`webcam.py`, `yolo_env.yml`, root `requirements.txt`) into `legacy/`, removed empty `.qodo/`, and rewrote final [README.md](../../README.md).
