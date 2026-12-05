# Licensing & Provenance Summary — SiteGuard

SiteGuard follows a **Scoped Copyright & Third-Party Attribution** model reflecting actual file provenance across the repository:

1. **Original SiteGuard Components (`Copyright (c) 2026 Sneha Dixit. All Rights Reserved.`)**:
   - Authored modules including [security.py](../app/core/security.py), [crypto.py](../app/core/crypto.py), [url_validator.py](../app/core/url_validator.py), [upload_validator.py](../app/core/upload_validator.py), [safety_zones.py](../app/core/safety_zones.py), [report_generator.py](../app/core/report_generator.py), [auth.py](../app/api/routes/auth.py), [analytics.py](../app/api/routes/analytics.py), [zones.py](../app/api/routes/zones.py), [inference.py](../app/api/routes/inference.py), multi-camera orchestration upgrades, redesigned UI, verification tests, scripts, and documentation are covered under root [LICENSE](../LICENSE).
2. **Inherited Upstream MIT Baseline (`Copyright (c) 2025 Ansari Majid Ali`)**:
   - Remaining inherited files, modified baseline alert/tracking structures, `Model/ppe.pt`, `Visuals/*`, `test_assets/*`, and archived reference artifacts (`legacy/`) remain governed by the **MIT License**, preserved verbatim in [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md).
3. **Third-Party Copyleft Dependencies (`AGPL-3.0` & `LGPL-3.0`)**:
   - Executing PyTorch `.pt` models or ONNX export scripts imports `ultralytics` (**AGPL-3.0** network copyleft); PDF report generation uses `fpdf2` (**LGPL-3.0-only**). Default `INFERENCE_BACKEND=auto` loads exported `.onnx` models on MIT-licensed `onnxruntime` (`Model/ppe.onnx` & `Model/yolo11n-pose.onnx`).

See complete forensic file-level records in:
- [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md)
- [audit/IMPLEMENTATION_PROVENANCE.md](audit/IMPLEMENTATION_PROVENANCE.md)
- [audit/LICENSE_AND_OWNERSHIP_AUDIT.md](audit/LICENSE_AND_OWNERSHIP_AUDIT.md)
