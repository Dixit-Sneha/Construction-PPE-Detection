# Licensing Recommendation & Governance Options — SiteGuard

**Status:** **PENDING USER APPROVAL** — No changes have been made to `LICENSE` or source copyright headers.

---

## 1. Decision Summary

Because SiteGuard combines:
1. **Substantial independently authored software** (`app/core/security.py`, `crypto.py`, `url_validator.py`, `upload_validator.py`, `safety_zones.py`, `auth.py`, `analytics.py`, `zones.py`, `inference.py`, UI revamp, tests, scripts);
2. **Remaining MIT-licensed derivative files & inherited assets** (`app/alerts/*`, `app/core/detector.py`, `Model/ppe.pt`, `Visuals/*`, `webcam.py`); and
3. **Copyleft runtime dependencies** (`ultralytics` under **`AGPL-3.0`**; `fpdf2` under **`LGPL-3.0-only`**),

a single naive statement such as *"100% Proprietary All Rights Reserved"* over the entire repository as currently packaged is **legally inaccurate**. Below are three concrete, legally sound strategies for your review.

---

## 2. Recommended Options

### Option A — Dual-Notice Open-Source Alignment (`AGPL-3.0` + Preserved `MIT` Upstream Attribution) *(Safest & Most Accurate As-Is)*
- **What it does**:
  - Recognizes `ultralytics` (`AGPL-3.0`) compatibility directly by licensing the combined SiteGuard distribution under **AGPL-3.0** (or explicitly documenting `AGPL-3.0` compliance while preserving the `MIT` notice in `THIRD_PARTY_NOTICES.md` / `UPSTREAM_ATTRIBUTION.md` for inherited baseline files).
  - Asserts **your copyright** (`Copyright (c) 2026 <Your Name>`) on all independently authored SiteGuard modules and enhancements, while preserving `Copyright (c) 2025 Ansari Majid Ali` solely for inherited MIT portions.
- **Pros**: 100% compliant with both MIT attribution and Ultralytics `AGPL-3.0`; requires zero code removal; ideal for public B.Tech GitHub submission.
- **Cons**: SiteGuard itself must remain open-source (`AGPL-3.0`) unless Ultralytics is removed/licensed.

### Option B — Scoped Split Licensing (*Recommended if You Want Exclusive Rights Over Original Modules*)
- **What it does**:
  - Replaces generic MIT repo-wide branding in `README.md` and top-level `LICENSE` with a clear **Component-Scoped License & Notice Structure**:
    - **Original SiteGuard Modules** (`security.py`, `crypto.py`, `auth.py`, `safety_zones.py`, multi-camera engine additions, redesigned UI, test suites, docs): `Copyright (c) 2026 <Your Name> — All Rights Reserved` (or custom academic/non-commercial/MIT choice).
    - **Inherited Baseline Components & Assets** (`app/alerts/*`, upstream baseline algorithms, `Model/ppe.pt`, `Visuals/*`, `test_assets/*`): Remains covered by the required upstream `MIT License (Copyright (c) 2025 Ansari Majid Ali)` in `THIRD_PARTY_NOTICES.md` / `LICENSE.UPSTREAM`.
    - **Explicit Dependency Disclosure**: States cleanly in `LICENSE` & `README.md` that executing the PyTorch/`YOLO` pose pipeline loads `ultralytics` (`AGPL-3.0`), so any third-party **commercial or networked redistribution** of the combined runtime must either comply with `AGPL-3.0`, disable `ultralytics` (using ONNX-only inference without YOLO pose), or obtain an Ultralytics Commercial License.
- **Pros**: Accurately reflects your independent ownership of newly built SiteGuard code, eliminates misleading repo-wide attribution to the original prototype author, preserves legally required MIT notices, and discloses `AGPL-3.0` honestly for viva/legal scrutiny.
- **Cons**: Requires maintaining a crisp `THIRD_PARTY_NOTICES.md` + header notes so component boundaries stay unambiguous.

### Option C — Clean Commercial / Pure Proprietary Migration *(Future Engineering Effort)*
- **What it does**:
  - Exports/replaces `yolo11n-pose.pt` with an Apache-2.0/MIT ONNX pose model (e.g., ONNX Runtime MediaPipe/RTMPose), removes `ultralytics` from `requirements/base.txt`, rewrites or removes remaining minor MIT files (`app/alerts/*`, `webcam.py`, `Visuals/*`), and trains original PPE weights on a permissively licensed dataset.
- **Pros**: Yields a 100% self-owned commercial software product with zero AGPL or upstream copyright inheritance.
- **Cons**: Out of scope for immediate capstone submission due to model retraining & asset replacement effort.

---

## 3. Recommended Plan Awaiting Your Approval

We recommend **Option B (Scoped Split Licensing + Explicit `AGPL-3.0` Runtime Disclosure)** for immediate B.Tech submission and ownership clarity (or **Option A** if you prefer open-source simplicity on GitHub).

### Proposed Tier-2 Changes (NOT YET EXECUTED)
1. Preserve the upstream MIT text inside `THIRD_PARTY_NOTICES.md` (alongside dependency licenses and `Visuals/` / `Model/ppe.pt` notes).
2. Update root [LICENSE](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/LICENSE) with the selected scope (`Copyright (c) 2026 <Author Name>` + component scope + third-party dependency notice).
3. Update [README.md](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/README.md) with the finalized License & Provenance section (Phase 10) and archive/consolidate redundant phase reports (`REPOSITORY_CLEANUP_REPORT.md`, `MULTI_CAMERA_IMPLEMENTATION_REPORT.md`, `CAPSTONE_ARCHITECTURE_AND_METHODOLOGY.md`) cleanly (Phase 9).

**Please confirm whether you approve Option A or Option B (and provide the exact copyright holder name you want printed on `LICENSE`) before we modify any licensing files.**
