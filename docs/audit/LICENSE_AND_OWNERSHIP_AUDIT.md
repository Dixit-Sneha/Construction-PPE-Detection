# License and Ownership Audit — SiteGuard

**Date:** 2026-12-06  
**Scope:** Root license (`LICENSE`), upstream MIT code retention, third-party dependencies, pre-trained model weights, visual assets, and university academic ownership considerations.

---

## 1. Current Repository License Status

- Root [LICENSE](file:///c:/Users/tarun.dixit/Downloads/Construction-PPE-Detection/LICENSE) currently states:
  > `MIT License`  
  > `Copyright (c) 2025 Ansari Majid Ali`
- As verified in [IMPLEMENTATION_PROVENANCE.md](IMPLEMENTATION_PROVENANCE.md), `33` files remain adapted derivatives of the MIT-licensed upstream codebase and `Visuals/*`, `Model/ppe.pt`, `test_assets/*`, `webcam.py`, and baseline tests remain directly inherited under that MIT grant.
- **Legal Reality of Replacing `LICENSE`**:
  1. Modifying an MIT-licensed codebase does **not** extinguish the original author's copyright in the remaining original/derivative code (`Copyright (c) 2025 Ansari Majid Ali`), nor remove the MIT condition requiring inclusion of *"the above copyright notice and this permission notice"* in all copies or substantial portions of that MIT-licensed code.
  2. However, MIT is a **permissive** license (not copyleft): new independently authored modules (`app/core/security.py`, `app/core/crypto.py`, `app/api/routes/auth.py`, `app/core/safety_zones.py`, etc.) **may** legally carry your own copyright notice and license terms—including proprietary/All Rights Reserved—**so long as** the MIT copyright + permission notice stays intact for any inherited/derivative MIT portions that remain in the repository.

---

## 2. Critical Third-Party Runtime Dependency Audit

Inspecting installed `.venv` package metadata reveals a decisive constraint that **prevents** making the full combined application unconditionally proprietary unless handled explicitly:

| Dependency | Verified License | Impact on SiteGuard Ownership / Distribution |
|---|---|---|
| `ultralytics` (`>=8.3.0`) | **`AGPL-3.0`** | **Strong copyleft (network trigger).** Imported directly in `app/core/detector.py` (PyTorch fallback) and `app/core/pose.py` (`PoseEstimator` / `yolo11n-pose.pt`). Under AGPL-3.0 §13, distributing or deploying a networked application incorporating `ultralytics` requires either licensing the combined application under **AGPL-3.0** OR obtaining an **Ultralytics Commercial/Enterprise License** OR removing runtime `ultralytics` imports (e.g., exporting pose to ONNX Runtime). |
| `fpdf2` (`>=2.8.0`) | **`LGPL-3.0-only`** | Weak copyleft. Permissible in proprietary or differently licensed apps when dynamically linked/unmodified as an external library, provided users can inspect/relink `fpdf2` and notices remain intact. |
| `opencv-python` | **`Apache-2.0`** | Permissive; requires preserving Apache-2.0 notices/NOTICE if redistributed in binary bundles. |
| `fastapi`, `sqlalchemy`, `onnxruntime`, `pyjwt`, `argon2-cffi`, `pydantic`, `aiosmtplib` | **`MIT`** | Permissive; retain copyright/license notices in distributions. |
| `starlette`, `uvicorn`, `numpy`, `scipy`, `httpx` | **`BSD-3-Clause`** (mixed BSD/Apache for `torch`) | Permissive; retain BSD copyright/disclaimer notices if redistributing packages. |
| Tailwind CSS CDN, Chart.js, Lucide Icons, Google Fonts | `MIT` / `ISC` / Open Font License | Client-side CDN assets governed by respective permissive/OFL licenses. |

---

## 3. Model Weights, Dataset & Asset Audit

- **`Model/ppe.pt` & Derived `Model/ppe.onnx`**: Inherited from upstream commit `2dedf6e`; `ppe-detection.ipynb` references a Roboflow custom construction dataset. Underlying dataset license terms (`CC BY 4.0` or custom) are not bundled locally—cannot legally be claimed as original copyright. Furthermore, `ppe.onnx` encodes architecture weights derived from Ultralytics YOLOv8 (`ppe.pt`).
- **`yolo11n-pose.pt`**: Pre-trained Ultralytics COCO-17 pose weights governed by Ultralytics (`AGPL-3.0` / Enterprise terms).
- **`Visuals/*` & `test_assets/*`**: Inherited from upstream `2dedf6e`. Should remain attributed rather than claimed as self-authored media.

---

## 4. University & Academic Policy Considerations

- Many Indian/B.Tech universities retain either non-exclusive academic archive rights or student-owned IPR depending on whether institute-funded labs/datasets were used.
- For academic evaluation, **citation and provenance transparency** (distinguishing inherited weights/scaffolding from original student work) is strictly mandatory to avoid plagiarism or academic misconduct findings.
- Formal legal certainty for commercializing SiteGuard beyond capstone defense requires consulting legal counsel and resolving the `ultralytics` `AGPL-3.0` dependency boundary.
