# Detection Classes & Risk Interpretation — SiteGuard

Verified directly from `YOLO('Model/ppe.pt').names` and `DEFAULT_CLASS_NAMES` in [app/core/detector.py](../app/core/detector.py):

---

## 1. Verified Model Class Taxonomy (`Model/ppe.pt` & `Model/ppe.onnx`)

| Class ID | Exact Model Label | Category | Operational Role in SiteGuard |
|---:|---|---|---|
| `0` | `Hardhat` | Compliant PPE | Assigned 1-to-1 to tracked worker `head_region`; required unless removed from `REQUIRED_PPE`. |
| `1` | `Mask` | Compliant PPE | Assigned 1-to-1 to tracked worker `face_region`; checked if `Mask` is configured in `REQUIRED_PPE`. |
| `2` | `NO-Hardhat` | Explicit Violation Class | Raw detector negative hardhat label (note: tracked pipeline determines `CRITICAL` violation robustly via absent `Hardhat` inside `head_region` smoothed over 15 frames). |
| `3` | `NO-Mask` | Explicit Violation Class | Raw detector negative mask label. |
| `4` | `NO-Safety Vest` | Explicit Violation Class | Raw detector negative vest label. |
| `5` | `Person` | Subject / Worker | Input to `IoUTracker` (`min_hits=3`, Hungarian matching) and `PoseEstimator` alignment. |
| `6` | `Safety Cone` | Site Safety Object | Annotated visually on video frames (`total_detections`). |
| `7` | `Safety Vest` | Compliant PPE | Assigned 1-to-1 to tracked worker `torso_region`. |
| `8` | `machinery` | Spatial Hazard | Included in `HAZARD_CLASSES`; expands safety buffer by `MACHINERY_PROXIMITY_RATIO` (`0.35`) to emit `Machinery-Proximity` (`CRITICAL`). |
| `9` | `vehicle` | Spatial Hazard | Included in `HAZARD_CLASSES`; evaluated identically to heavy machinery for struck-by proximity risks. |

---

## 2. How Detections Drive Risk & Violation Severity

- **Confidence Thresholding**: Detections below `DETECTION_CONFIDENCE` (default `0.50`) are discarded before NMS/tracking.
- **Compliance & Risk Levels (`PersonStatus`)**:
  - `CRITICAL`: Missing `Hardhat`, inside an active `SafetyZone` (`Zone-Intrusion`), or intersecting expanded machinery/vehicle buffer (`Machinery-Proximity`).
  - `WARNING`: Wearing hardhat and spatially clear, but missing `Safety Vest` (`NO-Safety Vest`).
  - `SAFE`: All required PPE verified and spatially clear.
- **Limitations**: Class accuracy (`Precision`, `Recall`, `mAP`) depends directly on the upstream pre-trained weights (`Model/ppe.pt`) and degrades under heavy motion blur, extreme top-down angles, or small distant targets (`<20 px` helmets).
