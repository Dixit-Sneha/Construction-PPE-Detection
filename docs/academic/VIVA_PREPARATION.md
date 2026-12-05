# Viva Voce Defense & Technical Preparation — SiteGuard

**Purpose:** Prepare confident, technically accurate answers grounded strictly in the actual SiteGuard codebase for external examiner and faculty viva review.

---

## 1. 60-Second Project Pitch & Honest Attribution Statement

> *"SiteGuard is a security-hardened, multi-camera computer vision system for construction site PPE compliance and spatial hazard monitoring. Starting from an initial MIT-licensed YOLOv8 PPE API prototype (which provided base `Model/ppe.pt` weights and minimal alert scaffolding), I redesigned and implemented the complete application architecture—including ONNX Runtime CPU acceleration, Hungarian bipartite tracking, COCO-17 pose-aligned PPE matching, ray-casting danger zones, persistent encrypted multi-camera RTSP/webcam/video onboarding, enterprise Argon2id + JWT + RBAC/IDOR security, and automated PDF audit reporting."*

---

## 2. Live Demonstration Walkthrough (5-Minute Viva Flow)

1. **Security First (`/`)**: Open `http://127.0.0.1:8002/` unauthenticated -> point out server-side `302` redirect to `/login`. Explain masked password toggle, no `localStorage` tokens, and rate-limited Argon2id login.
2. **Sign In & Demo Feed**: Sign in -> click **Run Demo Video** (`POST /api/v1/demo/start`) -> observe live annotated MJPEG stream, per-worker tracked matrix (`#1`, `#2`, ...), FPS, and real-time compliance percentage.
3. **Spatial Danger Zone**: Click **Draw Danger Zone**, plot 3+ points on the canvas over machinery/excavation, save polygon (`POST /api/v1/cameras/{id}/zones`), and show zone intrusion triggering **CRITICAL** alert status.
4. **Multi-Camera Onboarding**: Click **Add Camera**, show **RTSP / IP Network Camera**, **Server Host Webcam**, and **Prerecorded Video Source**, explain **Test Connection** SSRF + TCP preflight + encrypted credential separation (`enc:v1:`).
5. **Analytics, Incidents & Audit PDF**: Switch to **Analytics & Reports** and **Incident Log**, demonstrate camera filtering, incident resolution, CSV export, and **Download PDF Audit Report** (`fpdf2`).

---

## 3. 50 Likely Viva Questions & Exact Code-Grounded Answers

### A. System Architecture & FastAPI (Q1–Q10)
1. **Why FastAPI over Flask/Django?** Native `asyncio` concurrency for WebSockets, MJPEG `StreamingResponse`, non-blocking async SQLAlchemy (`aiosqlite`/`asyncpg`), and Pydantic v2 schema validation with OpenAPI docs.
2. **How do you prevent blocking OpenCV calls from freezing FastAPI's async event loop?** `RTSPSource`, `WebcamSource`, and `FileSource` offload `cv2.VideoCapture`, `.read()`, and `.release()` via `asyncio.to_thread` / bounded `ThreadPoolExecutor`s (`_infer_executor` and `_io_executor`) inside `CameraManager`.
3. **Why is `app/main.py` using a `lifespan` context manager?** Ensures fail-closed security config validation, DB initialization + migrations, single-instance detector/pose model loading, and `CameraManager.start()` on boot, plus clean task cancellation and capture release on shutdown.
4. **How is state isolated if a viewer closes their browser tab?** `CameraManager` decouples capture/inference loops from `/stream/{id}` and `/ws/{id}` subscribers; client disconnect only stops streaming chunks or unsubscribes their `asyncio.Queue` without terminating background violation monitoring.
5. **How does the frontend avoid HTTP/1.1's 6-connection browser limit in a multi-camera grid?** Only the active focused camera opens persistent `/stream/{id}` MJPEG + `/ws/{id}` WebSocket connections; overview cards fetch lightweight `/cameras/{id}/snapshot` JPEGs (`480×270`).
6. **How is database session safety maintained across background threads/tasks?** FastAPI HTTP requests use `Depends(get_db)`, whereas background camera status syncs and DB alert handlers open short-lived scoped `AsyncSessionLocal()` contexts.
7. **Why does `app/core/config.py` define `validate_security_config()`?** Fail-closed safety: refuses startup in `prod` or `staging` if `AUTH_ENABLED=false`, `COOKIE_SECURE=false`, `JWT_SECRET_KEY` is weak/placeholder (`<32` chars), wildcard `*` CORS is set, or an unsupported JWT algorithm is configured.
8. **How are unattributed historical violations handled if camera records change?** `Violation.camera_id` is nullable (`ondelete="SET NULL"`) in ORM, and analytics/PDF/list routes display `"Unattributed"` rather than crashing.
9. **What happens if `yolo11n-pose.pt` fails to load at startup?** `lifespan()` logs a warning and sets `pose_estimator = None`; `analyze_persons` gracefully falls back to geometric bounding-box head/torso/foot heuristics.
10. **How did you benchmark PyTorch vs. ONNX Runtime?** `scripts/benchmark.py` runs 3 warmup frames + 20 timed frames on `Visuals/ppe-detection-demo.mp4` using CPU (`143.44 ms` PyTorch vs. `84.86 ms` ONNX Runtime, achieving `11.78 FPS`).

### B. Computer Vision, Tracking & Spatial Safety (Q11–Q22)
11. **What classes does `Model/ppe.pt` detect?** 10 classes: `Hardhat`, `Mask`, `NO-Hardhat`, `NO-Mask`, `NO-Safety Vest`, `Person`, `Safety Cone`, `Safety Vest`, `machinery`, `vehicle`.
12. **Why add `PoseEstimator` on top of PPE detection?** A worker carrying a hardhat by hand has a `Hardhat` box overlapping the lower `Person` box. COCO-17 head/torso keypoints (`NOSE`, `EYES`, `EARS`, `SHOULDERS`, `HIPS`) anchor `head_region()` and `torso_region()` accurately.
13. **How does `MIN_ITEM_OVERLAP` prevent false assignment?** `_overlap_fraction` measures `(intersection area) / (PPE box area)` instead of IoU (since a hardhat is tiny compared to a person) and requires `>= 0.30` overlap inside the person's head/torso region.
14. **How is a PPE item prevented from counting for two overlapping workers?** `_assign()` pairs PPE detections to worker regions strictly one-to-one using `greedy_match` on overlap fractions (`used_rows`, `used_cols`).
15. **Why use the Hungarian algorithm (`scipy.optimize.linear_sum_assignment`) in `IoUTracker`?** Greedy matching can make suboptimal local pairings when two workers cross paths; Hungarian matching maximizes global sum-IoU in polynomial time.
16. **Why does `IoUTracker` require `min_hits=3` before assigning a `track_id`?** Suppresses transient single-frame false-positive `Person` detections from polluting worker counts and violation alerts.
17. **What does `PPEStatusSmoother` do?** Maintains a `deque(maxlen=15)` per `track_id` and takes majority vote over recent frames for `has_hardhat`, `has_vest`, `has_mask`, `in_danger_zone`, and `near_machinery`. In our simulation at `15%` drop rate, false violation frames dropped from `16` to `0`.
18. **How is worker foot contact estimated for danger zones?** `worker_foot_point()` takes the average x and maximum y of visible ankle keypoints (`[15, 16]`), falling back to `(x1+x2)/2, y2` if ankles are occluded.
19. **How does danger-zone intrusion checking work across varying camera resolutions?** Polygons are stored in normalized `[0, 1]` coordinates (`SafetyZone.polygon_json`) and checked via ray-casting `point_in_polygon()`.
20. **How is machinery proximity computed?** Any `machinery` or `vehicle` box is expanded by `MACHINERY_PROXIMITY_RATIO=0.35` on all sides (`_boxes_overlap_with_margin`); intersection flags `near_machinery=True` (`CRITICAL`).
21. **How does `ViolationChecker` stop alert spam?** Requires both condition persistence (`VIOLATION_PERSIST_SECONDS=10`) AND per-`(camera_id, track_id, rule)` cooldown (`ALERT_COOLDOWN_SECONDS=10`).
22. **Explain letterbox preprocessing in `app/core/detector.py`.** `_letterbox()` scales the frame uniformly to fit `640×640` while padding borders with `(114, 114, 114)` gray, preserving aspect ratio before reversing scale/padding offsets back to original pixel coordinates.

### C. Multi-Camera Onboarding & Concurrency (Q23–Q34)
23. **How are multiple active cameras synchronized on one shared detector?** `CameraManager` uses a bounded inference executor (`MAX_INFERENCE_WORKERS`) and `_infer_lock = threading.Lock()` around `detector.detect` + `pose_estimator.estimate` so PyTorch/YOLO state isn't corrupted across threads and RAM isn't wasted duplicating models.
24. **How do you cap hardware exhaustion?** Enforces `MAX_ACTIVE_CAMERAS=4`, `CAMERA_MAX_FPS=10.0` pacing, bounded queue `maxsize`, and `CAP_PROP_BUFFERSIZE=1` to drop stale capture frames.
25. **Why implement a TCP socket preflight before `cv2.VideoCapture` in `RTSPSource`?** Dead RTSP hosts can cause FFmpeg's C++ open call to stall threads for 30+ seconds; bounded socket preflight fails unreachable hosts cleanly within `CAMERA_CONNECT_TIMEOUT_SECONDS`.
26. **How does SiteGuard handle RTSP stream drops?** `_handle_reconnect()` transitions status to `reconnecting`, retries up to `CAMERA_RECONNECT_MAX_ATTEMPTS=5` with exponential backoff capped at `30s`, and cleanly updates DB status to `offline` if unrecoverable instead of spinning forever.
27. **Why separate browser webcams from server OpenCV webcams?** Browser `getUserMedia` enumerates client hardware, whereas CV inference executes server-side via OpenCV. `GET /api/v1/cameras/discover/webcams` probes host OpenCV indices safely (skipping already-running indices so live streams aren't interrupted).
28. **How does video-clip camera onboarding differ from live RTSP?** Uploaded clips are verified for magic bytes, decoded via `probe_video_file` against `CAMERA_VIDEO_MAX_DURATION_SECONDS=600`, saved under UUID names in `uploads/camera_videos/`, clearly badged `Prerecorded`, and automatically unlinked upon camera deletion.
29. **Are worker `track_id`s globally unique across cameras?** No — each `_CameraEntry` owns an independent `IoUTracker` and `PPEStatusSmoother`, and `ViolationChecker` keys state by `(camera_id, track_id)` so camera 1 worker `#3` never collides with camera 2 worker `#3`.
30. **Why is `FileSource` allowed to loop the demo video?** `loop_video=True` keeps the demo feed continuous (`cv2.CAP_PROP_POS_FRAMES = 0` at EOF), pacing frames via `CAMERA_MAX_FPS`.
31. **What prevents two cameras from being registered on the same duplicate URI?** `POST /api/v1/cameras` checks case-insensitive `Camera.name` and `(source_type, clean_uri)`, returning HTTP `409 Conflict` on duplicates.
32. **What happens if a user changes an active camera's RTSP URL via `PATCH`?** `_apply_camera_update()` detects `restart_needed=True` and calls `manager.stop_camera(camera_id)` cleanly so stale streams don't continue running with old settings.

### D. Cybersecurity, Cryptography & Provenance (Q33–Q44)
33. **Why Argon2id instead of SHA-256 or bcrypt?** Argon2id (`RFC 9106`) is memory-hard (`64 MiB` here), resisting GPU/ASIC brute force while combining Argon2i side-channel protection.
34. **How do you prevent username enumeration timing attacks on `/login`?** Even when the username doesn't exist in SQLite, `login()` executes `verify_password(body.password, _DUMMY_ARGON2_HASH)` so valid vs. unknown user timings remain constant.
35. **How does logout actually invalidate stateless JWTs?** Every token carries a unique `jti`; `POST /api/v1/auth/logout` inserts `(jti, username, expires_at)` into `revoked_tokens`, checked on every authenticated HTTP/WebSocket request.
36. **Why use `HttpOnly` cookies AND double-submit CSRF headers (`X-CSRF-Token`)?** `HttpOnly` cookies prevent XSS JavaScript from exfiltrating the JWT (`localStorage` is forbidden and asserted absent by tests), while verifying `siteguard_csrf` cookie == `X-CSRF-Token` header + allowed `Origin` defeats cross-site request forgery.
37. **Why does pressing browser Back after logout not expose protected data?** Server routes `/` and `/api/*` send `Cache-Control: no-store, no-cache, must-revalidate, private`, `app.js` re-validates on BFCache `pageshow` (`event.persisted`), and server-side `/` returns `302` to `/login` when unauthenticated.
38. **How are RTSP camera passwords encrypted at rest without `cryptography` in `requirements/base.txt`?** `app/core/crypto.py` uses HKDF-like HMAC-SHA256 subkey derivation, 128-bit random nonces, SHA-256 CTR stream encryption, and Encrypt-then-MAC (`HMAC-SHA256`, `hmac.compare_digest`), storing only `enc:v1:...` blobs in `encrypted_credentials` while stripping credentials from `source_uri`.
39. **How is SSRF prevented while still allowing legitimate private LAN RTSP cameras?** `url_validator.py` blocks non-`rtsp/rtsps` schemes, cloud metadata/link-local ranges (`169.254.0.0/16`, `fe80::/10`, multicast) unconditionally, and blocks `127.0.0.0/8` and RFC1918 private subnets unless `ALLOW_PRIVATE_RTSP_HOSTS=true` or explicitly listed in `ALLOWED_RTSP_HOSTS`. It resolves DNS at validation AND pre-dial (`resolve_rtsp_endpoints`) against DNS rebinding.
40. **Explain RBAC vs. IDOR in SiteGuard.** RBAC restricts endpoints by role (`admin`, `supervisor`, `viewer`); IDOR (`check_camera_access`) further restricts non-admin users to only `allowed_camera_ids` or unowned/owned cameras across `/cameras`, `/violations`, `/frames`, `/analytics`, `/stream`, and `/ws`.
41. **Why restrict file uploads by magic bytes instead of `file.filename` extensions?** Extensions and MIME headers are trivially spoofed (`exploit.jpg` containing `#!/bin/sh`); `_is_valid_image_magic` and `_is_valid_video_magic` inspect file headers before decoding.
42. **Why audit third-party dependencies with `pip-audit` and `bandit`?** Detects known CVEs (`pip-audit`: `0` found) and insecure Python AST patterns (`bandit`: `0` Medium/High issues).
43. **What is the licensing implication of importing `ultralytics`?** `ultralytics` is `AGPL-3.0`; any networked redistribution of the PyTorch/YOLO-pose pipeline must respect AGPL-3.0 obligations (or acquire a commercial license / replace `ultralytics` with pure ONNX models), alongside preserving MIT notices for inherited baseline assets.
44. **How do you address original GitHub repository provenance honestly?** Via explicit file-level provenance records ([IMPLEMENTATION_PROVENANCE.md](../audit/IMPLEMENTATION_PROVENANCE.md)), distinguishing inherited MIT baseline assets (`Model/ppe.pt`, `Visuals/*`, base alerts) from ~9,000+ LOC of independently developed SiteGuard security, spatial CV, multi-camera, UI, and test systems.

### E. Advanced & Critical Defense Questions (Q45–Q50)
45. **How does `app.js` prevent XSS when displaying camera names, locations, or RTSP errors?** Uses `escapeHtml()` before interpolating dynamic strings into DOM templates and validates polygon/form inputs cleanly.
46. **What happens if a model is accurate on stationary workers but misses fast-moving workers?** `IoUTracker`'s constant-velocity prediction bridges up to `TRACK_MAX_AGE=30` occluded frames while `PPEStatusSmoother` buffers transient dropouts; tuning detection resolution (`640×640`) or GPU inference addresses motion blur limits.
47. **Why did you serialize `PPEDetector` across cameras instead of async asyncio coroutines?** Model inference is CPU/GPU-bound tensor computation, not network I/O; running it inside `asyncio` directly would block the event loop, while running concurrent PyTorch forward passes without a lock risks thread-safety bugs and OOM.
48. **Could a malicious user exhaust disk space with violation frames or video uploads?** Uploads enforce `MAX_IMAGE_UPLOAD_BYTES` (`10 MB`), `MAX_VIDEO_UPLOAD_BYTES` (`50 MB`), duration caps (`600 s`), and rate limiting (`INFERENCE_RATE_LIMIT_MAX`), while private uploaded clips are deleted when cameras are removed (disk quota pruning for `violation_frames/` is a recommended production cron extension).
49. **Why is 2D machinery proximity a heuristic rather than exact Euclidean distance?** Without calibrated camera intrinsics/extrinsics or ground-plane homography, pixel ratios approximate nearness in image space; perspective calibration is explicitly documented as future work rather than overclaimed as metric accuracy.
50. **If you had 2 more months, what are your top 2 engineering upgrades?** (1) Export `yolo11n-pose.pt` to ONNX Runtime to achieve faster full-pipeline CPU FPS and eliminate runtime `ultralytics` AGPL-3.0 dependency; (2) Annotate a held-out construction validation set to benchmark site mAP@50, Precision, Recall, and homography distance error.
