# Product Context — SiteGuard

## Purpose
**SiteGuard – AI-Based Construction Site PPE Compliance and Spatial Safety Monitoring** is a real-time construction site safety and PPE compliance operations console. Safety engineers, site supervisors, and viewers use it to monitor live camera feeds, define restricted danger zones, inspect uploaded site imagery/video, triage and resolve PPE or proximity violations, and export compliance audit reports.

## Surface Mode
**Operate** — Visitors are actively monitoring sites, managing cameras/zones, triaging incidents, and exporting reports. Scanability, spatial clarity, consistent native web controls, and zero visual noise take priority over marketing expression.

## Core Workflows
1. **Live Monitoring**: Select/start/stop/add/delete cameras or launch the bundled demo video; view live annotated MJPEG stream with WebSocket telemetry, tracked worker compliance matrix, and interactive polygon danger-zone drawing.
2. **Upload Inspector**: Upload site images or video clips for on-demand YOLOv8 + Pose + Proximity inspection.
3. **Analytics & Reports**: Inspect hourly violation trends, category distributions, resolution rate, and download CSV or PDF audit reports.
4. **Incident Log**: Filter open/resolved incidents, inspect captured frame evidence, and record corrective resolutions.
5. **Engine & Telemetry**: Inspect inference backend (PyTorch / ONNX Runtime), latency, FPS, active rules, and Prometheus metrics.
