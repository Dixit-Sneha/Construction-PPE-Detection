# Upstream Attribution & License Compliance

## Project Identity
**SiteGuard – AI-Based Construction Site PPE Compliance and Spatial Safety Monitoring**

---

## 1. Upstream Origin

SiteGuard is derived from and extends the open-source MIT-licensed repository:
- **Upstream Project:** `Construction-PPE-Detection`
- **Original Author / Copyright Holder:** Ansari Majid Ali (`Copyright (c) 2025 Ansari Majid Ali`)
- **Upstream License:** MIT License (see [LICENSE](../../LICENSE))
- **Training Notebook Template:** `ppe-detection.ipynb` includes boilerplate derived from `roboflow-ai/notebooks` (`train-yolov8-object-detection-on-custom-dataset.ipynb`).

---

## 2. Inherited vs. SiteGuard-Added Components

### Inherited Baseline Components (MIT-Licensed)
- Base FastAPI application layout, SQLAlchemy async session setup, and initial `Camera` / `Violation` / `AlertLog` schema foundations
- Base `PPEDetector` YOLOv8 inference wrapper, trained `Model/ppe.pt` weights, and `webcam.py` standalone script
- Initial `IoUTracker`, `PoseEstimator` (`yolo11n-pose.pt`), `PPEStatusSmoother`, and `ViolationChecker` logic
- Camera source abstractions (`WebcamSource`, `RTSPSource`, `FileSource`) and concurrent `AlertDispatcher` (`DatabaseHandler`, `EmailHandler`, `WebhookHandler`)
- Visual demo assets (`Visuals/*`, `test_assets/*`) and base Docker/CI structure

### SiteGuard Enhancements & Hardening
- **Expanded Safety & CV Pipeline**: Multi-PPE compliance (`Hardhat`, `Safety Vest`, `Mask`), Hungarian optimal bipartite tracking (`scipy.optimize.linear_sum_assignment`), ankle-keypoint ground-plane estimation, polygon danger-zone geofencing (`app/core/safety_zones.py`), worker–machinery proximity alerts, and ONNX Runtime acceleration (`Model/ppe.onnx`, `scripts/export_onnx.py`, `scripts/benchmark.py`).
- **Operations Console & Auth UX**: Redesigned SiteGuard UI (`app/static/index.html`, `app/static/login.html`, `app/static/app.js`, `app/static/style.css`, `PRODUCT.md`, `DESIGN.md`) with Chart.js analytics, interactive danger-zone polygon drawing, and upload inspector.
- **Enterprise Security Hardening**: Argon2id user store & token revocation (`User`, `RevokedToken`), server-side RBAC (`admin`/`supervisor`/`viewer`) & camera IDOR scoping, `HttpOnly` cookie + CSRF double-submit protection, sliding-window rate limiting, RTSP SSRF & media-path validation, magic-byte upload inspection, security headers, audit logging, and `docs/SECURITY.md`.
- **Reporting & Telemetry**: Violation resolution workflow, automated PDF Safety Compliance Audit Reports (`app/core/report_generator.py`), analytics endpoints, and Prometheus metrics.

---

## 3. MIT License Obligations & Redistribution Rules

Under the **MIT License** ([LICENSE](../../LICENSE)):
1. **Permitted**: Modification, private use, commercial use, and redistribution (including publishing in a new GitHub repository).
2. **Mandatory Condition**: *"The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software."*
3. **Compliance in This Repository**:
   - The original [LICENSE](../../LICENSE) file (`Copyright (c) 2025 Ansari Majid Ali`) is preserved intact at the repository root.
   - Do **not** delete or overwrite the original MIT copyright notice on inherited code.
   - New original additions may carry supplemental copyright/authorship notes alongside—not replacing—the upstream MIT notice.

### Third-Party Models & Dependencies
- **YOLOv8 / YOLO11 (`ultralytics`)**: Subject to Ultralytics licensing (AGPL-3.0 or enterprise license for Ultralytics software; verify redistribution terms for bundled `.pt`/`.onnx` weights in commercial deployments).
- **Frontend CDN Libraries**: Tailwind CSS, Chart.js, Lucide Icons, and Google Fonts remain governed by their respective open-source licenses.
