# Known Technical & Operational Limitations — SiteGuard

SiteGuard documents all verified boundaries and constraints transparently:

1. **Detection Accuracy & Unmeasured Field mAP**: `Model/ppe.pt` weights originate from the inherited baseline training set; no held-out labeled multi-site ground-truth validation suite is bundled to measure empirical `Precision`, `Recall`, or `mAP@50` locally. Small distant helmets (`<20 px`), heavy occlusion, and poor night lighting degrade detection confidence.
2. **2D Image-Plane Spatial Proximity**: `Machinery-Proximity` (`MACHINERY_PROXIMITY_RATIO=0.35`) operates in 2D image pixel bounds rather than calibrated 3D metric coordinates; camera tilt and depth foreshortening can over- or under-estimate real-world physical distance.
3. **Physical Hardware Testing Scope**: Physical LAN RTSP IP cameras and external USB webcams were not connected during automated CI verification; RTSP reachability, OpenCV timeout handling, and reconnect/offline transitions were validated via TCP failure checks, `test_assets/sample.avi` probes, and `_FakeCameraSource` unit harnesses.
4. **Browser vs. Host Webcam Boundary**: Local `webcam` sources use backend OpenCV device indices (`0–16`) rather than browser WebRTC `getUserMedia()` (`Permissions-Policy: camera=()` stays disabled by design). Cloud/Docker Linux containers without `/dev/video*` passthrough will find zero host webcams.
5. **Single-Process In-Memory Concurrency**: `CameraManager` tracks active entries and `SlidingWindowRateLimiter` buckets in local process memory (`--workers 1`), and shares one detector/pose lock across cameras (`MAX_ACTIVE_CAMERAS=4`), dividing CPU throughput as simultaneous active streams increase.
6. **Runtime Schema Evolution**: Schema migrations run idempotently via additive `ALTER TABLE` helpers in [app/db/session.py](../app/db/session.py); `alembic` is installed in dependencies without a versioned `alembic/` migration history directory yet.
