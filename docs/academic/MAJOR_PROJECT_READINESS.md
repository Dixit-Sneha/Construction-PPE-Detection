# Major Project Readiness Scorecard — SiteGuard

**Assessment Date:** 2026-12-06  
**Project:** SiteGuard — AI-Based Construction Site PPE Compliance and Spatial Safety Monitoring

---

## 1. Readiness Scorecard (Strictly Evidence-Based)

| Axis | Score | Verified Basis | Remaining Gap / Blocker |
|---|---:|---|---|
| **Software Quality & Code Hygiene** | **9.0 / 10** | Modular `app/` package (`6,887` Py LOC), Ruff (`0` lint issues), JS syntax clean | Large `cameras.py` (`780` LOC) & `app.js` (`1,479` LOC) could be split further; unused root legacy scripts archived in `legacy/` |
| **System Architecture** | **8.5 / 10** | Layered capture -> CV -> persistence -> API -> console; bounded multi-camera locks | Formal `alembic/` migrations folder missing; single-process in-memory rate limits/camera entries |
| **Cybersecurity** | **9.5 / 10** | Argon2id, strict `HS256` JWT + DB revocation, CSRF, RBAC + IDOR, SSRF + DNS rebinding, HKDF-CTR-HMAC DB cred encryption, Bandit `0` issues, pip-audit `0` CVEs | Tailwind CDN requires `'unsafe-inline'` in CSP; `CAMERA_CREDENTIALS_KEY` startup fail-closed check should run unconditionally in `prod` |
| **UI / UX** | **8.5 / 10** | Enterprise dashboard + dedicated `/login`, fleet grid snapshots, unified `#camera-select`, Add/Edit modal, mobile drawer, BFCache `pageshow` | Headless Playwright UI click-through tests for multi-camera modal not yet automated |
| **Testing & Empirical Evaluation** | **8.5 / 10** | `87/87` passing pytest cases, live ONNX vs PyTorch benchmark (`11.78` vs `6.97` FPS clean CPU), `100%` simulated smoother ablation | No locally annotated ground-truth PPE dataset for mAP@50; no physical RTSP/USB camera hardware tested locally |
| **Research Readiness** | **8.0 / 10** | Honest systems-integration framing + 10 verified DOIs + IEEE dossier | Must evaluate on real labeled multi-site video benchmark before journal/conference submission |
| **Documentation & Workspace Organization** | **9.0 / 10** | Clean `docs/{audit,architecture,implementation,testing,research,academic,archive}` hierarchy, `legacy/` archive, finalized `README.md` | Optional addition of campus architecture screenshots before PDF binding |
| **Licensing & Ownership Clarity** | **9.0 / 10** | Scoped `LICENSE` (`Copyright (c) 2026 Sneha Dixit`), `THIRD_PARTY_NOTICES.md` preserving upstream MIT (`Copyright (c) 2025 Ansari Majid Ali`), `AGPL-3.0` (`ultralytics`) + `LGPL-3.0` (`fpdf2`) compliance documented, and ONNX Pose (`Model/yolo11n-pose.onnx`) implemented for ONNX-only runtime | Obtain legal review or Ultralytics Commercial License if redistributing PyTorch/`ultralytics` commercially without AGPL-3.0 |
| **Academic Submission (B.Tech)** | **9.0 / 10** | 22-section Major Project Report outline grounded in verified implementation | Insert university title page, student roll numbers, guide certificate & screenshots |
| **Viva Readiness** | **9.5 / 10** | 50 code-grounded viva Q&As + 5-min demo script + explicit honest boundaries | Rehearse live demo as `admin` + `supervisor` on `http://127.0.0.1:8002` |

---

## 2. Remaining Optional Pre-Defense Actions

1. **Insert University Front Matter**: Fill in `[INSERT ...]` student/guide/institute details and architecture screenshots inside [MAJOR_PROJECT_REPORT.md](MAJOR_PROJECT_REPORT.md).
2. **Optional Field Calibration / Hardware Demo**: Test connecting at least one real RTSP IP stream (with `ALLOW_PRIVATE_RTSP_HOSTS=true`) and record site validation metrics (`mAP@50`, Precision/Recall) if desired before defense.
