# Computer Vision & Spatial Safety Pipeline — SiteGuard

This document details the exact algorithms implemented across [app/core/detector.py](../app/core/detector.py), [pose.py](../app/core/pose.py), [tracker.py](../app/core/tracker.py), [ppe_assigner.py](../app/core/ppe_assigner.py), [safety_zones.py](../app/core/safety_zones.py), and [violation_checker.py](../app/core/violation_checker.py).

---

## 1. Stage-by-Stage Execution

1. **Object Detection (`PPEDetector`)**:
   - **ONNX Runtime (`Model/ppe.onnx`, default when `INFERENCE_BACKEND=auto`)**: Applies `640×640` aspect-ratio-preserving `_letterbox` padding `(114, 114, 114)`, normalizes RGB to float32 `[0, 1]`, runs `InferenceSession.run()`, converts padded `xywh` back to original pixel `xyxy`, and executes class-offset OpenCV `cv2.dnn.NMSBoxes` (`iou_threshold=0.45`, `conf >= DETECTION_CONFIDENCE`).
   - **PyTorch Fallback (`Model/ppe.pt`)**: Executes Ultralytics `YOLO` inference with identical confidence cutoff.
2. **COCO-17 Pose Estimation (`PoseEstimator`)**:
   - **ONNX Runtime (`Model/yolo11n-pose.onnx`)** or **PyTorch (`yolo11n-pose.pt`)** extracts `(x1, y1, x2, y2, confidence)` and `17×3` keypoints `(x, y, conf)` (`KEYPOINT_CONFIDENCE = 0.5`).
3. **Multi-Object Tracking (`IoUTracker`)**:
   - Filters `Person` detections and predicts existing track boxes via constant-velocity smoothing (`box + velocity * (age + 1)`).
   - Pairs predictions to detections globally using the **Hungarian algorithm** (`scipy.optimize.linear_sum_assignment` on `-IoU` above `TRACK_IOU_THRESHOLD=0.3`).
   - Requires `TRACK_MIN_HITS=3` consecutive updates before issuing a confirmed per-camera `track_id`, and prunes lost tracks after `TRACK_MAX_AGE=30` frames.
4. **Anatomical PPE Attribution (`analyze_persons`)**:
   - Matches each tracked `Person` to its overlapping `Pose` (`POSE_MATCH_IOU=0.3`).
   - Computes dynamic body search boxes: `head_region` (nose/eyes/ears), `face_region`, and `torso_region` (shoulders/hips), falling back cleanly to proportional bounding-box slices when pose is unavailable.
   - Assigns each `Hardhat`, `Safety Vest`, and `Mask` box strictly one-to-one using greedy matching on fractional overlap (`inter_area / item_area >= MIN_ITEM_OVERLAP=0.30`)—preventing a carried hardhat near a worker's waist from falsely marking compliance.
5. **Spatial Geofencing & Proximity (`safety_zones.py`)**:
   - **Ground-Plane Foot Contact (`worker_foot_point`)**: Uses visible ankle keypoints `[15, 16]` `(mean_x, max_y)` when detected; otherwise falls back to bbox bottom-center. Normalized `[0, 1]` coordinates are checked via ray-casting `point_in_polygon()` against active camera danger zones.
   - **Machinery Proximity**: Expands `machinery` and `vehicle` detections by `MACHINERY_PROXIMITY_RATIO=0.35` along height/width (`_boxes_overlap_with_margin`).
6. **Temporal Smoothing & Violation Persistence (`PPEStatusSmoother` + `ViolationChecker`)**:
   - `PPEStatusSmoother` applies a sliding majority vote across the last `PPE_SMOOTHING_WINDOW=15` frames per worker track.
   - `ViolationChecker` maintains isolated `(camera_id, track_id)` timers, firing a `ViolationEvent` only when non-compliance or spatial intrusion persists for `>= VIOLATION_PERSIST_SECONDS` (`10s`) and respects `ALERT_COOLDOWN_SECONDS` (`10s`).
