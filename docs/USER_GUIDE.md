# Operator & Administrator User Guide — SiteGuard

---

## 1. Signing In & Role Permissions

When `AUTH_ENABLED=true`, navigating to `http://127.0.0.1:8000/` automatically redirects unauthenticated browsers to `/login`.

| Role | Permitted Actions |
|---|---|
| **`admin`** | Register, test, edit, enable/disable, start, stop, and delete cameras; draw zones; run uploads & demo; resolve incidents; create/manage users. |
| **`supervisor`** | View assigned cameras, test saved connections, start/stop feeds & demo, draw/remove danger zones, run upload inspection, resolve violations. |
| **`viewer`** | Read-only viewing of allowed camera streams, live telemetry, analytics charts, incident log, CSV exports, and PDF audit reports. |

---

## 2. Running the Built-In Demo Feed

1. Sign in as `admin` or `supervisor`.
2. Click **Run Demo Video** in the top bar.
3. SiteGuard launches **Site Demo Feed** (`Visuals/ppe-detection-demo.mp4`), opens its MJPEG stream + WebSocket telemetry, and highlights live tracked workers (`#1`, `#2`, ...) in the compliance table.

---

## 3. Adding & Managing Multiple Camera Sources

1. Click **Add Camera** (available in both the Live Monitor camera bar and the **Camera Fleet & Source Registry** panel; requires **`admin`** role to save).
2. Enter **Camera Name**, optional **Location / Site Zone**, and **Access Scope** (`Site-Wide` or `Private`).
3. Choose a **Source Type**:
   - **RTSP / IP Network Camera**: Enter `rtsp://...`, timeout, and optional camera username/password (encrypted at rest cleanly). Note: LAN/RFC1918 targets require `ALLOW_PRIVATE_RTSP_HOSTS=true` or listing the IP in `ALLOWED_RTSP_HOSTS` inside `.env`.
   - **Server Host Webcam (OpenCV)**: Click **Scan Server Webcams** to list USB/integrated webcams attached to the backend machine (does not access browser client devices).
   - **Prerecorded Video Source**: Upload an MP4/AVI/MOV/MKV/WEBM clip (max 50 MB / 600s) or specify an allowed server media path (`Visuals/`, `test_assets/`, `uploads/`).
4. Click **Test Connection** to verify network/file reachability and frame decoding latency before saving.
5. Click **Save Camera**. Use the unified **Select camera feed…** dropdown or any card in **Camera Fleet & Source Registry** to **View Feed**, **Test**, **Start/Stop**, **Edit**, or **Delete** (confirmation dialog).

---

## 4. Drawing Spatial Danger Zones

1. Select an active/registered camera in **Live Monitor**.
2. Click **Draw Danger Zone**, name the zone, choose type (`Restricted`, `Crane Swing`, or `Excavation`), and click **3 or more points** directly on the video feed.
3. Click **Save Polygon** — active camera processing refreshes zones immediately and raises `Zone-Intrusion` (`CRITICAL`) violations whenever a worker's ground-plane ankle/foot point enters the polygon.

---

## 5. Upload Inspector, Analytics & Compliance Reports

- **Upload Inspector Tab**: Upload single construction images (`POST /api/v1/inference/image`) or short clips (`POST /api/v1/inference/video`, up to 300 frames) for batch annotated review and MP4 download.
- **Analytics & Reports Tab**: Inspect live compliance %, open/resolved KPIs, hourly violation trends, and category distributions—filterable by specific camera via **All Cameras** dropdown. Click **Export CSV** or **Download PDF Audit Report** for evidence-backed records.
- **Incident Log Tab**: Filter incidents by camera, open/resolved status, and violation type; inspect saved annotated evidence frames and submit corrective resolution notes.
