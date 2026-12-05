# Third-Party Notices & Upstream Attribution

This document preserves all required copyright, permission, and dependency notices for inherited baseline code, assets, model weights, and third-party libraries used by **SiteGuard**.

---

## 1. Upstream MIT Baseline (`Construction-PPE-Detection`)

Portions of baseline alert handlers, initial data models, inherited documentation/test baselines, legacy reference scripts (`legacy/`), `Model/ppe.pt`, `Visuals/*`, and `test_assets/*` derive from the open-source `Construction-PPE-Detection` project:

```text
MIT License

Copyright (c) 2025 Ansari Majid Ali

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

---

## 2. Pre-Trained Models & Training Boilerplate

- **`Model/ppe.pt` & `Model/ppe.onnx`**: Inherited upstream YOLOv8 detection weights (`Construction-PPE-Detection`) and ONNX export thereof.
- **`Visuals/ppe-detection-demo.mp4`**: User-provided local civil construction site inspection clip (`1280×714`, 30 FPS MP4) configured as the local Site Demo Feed.
- **`yolo11n-pose.pt` & `Model/yolo11n-pose.onnx`**: Pre-trained COCO-17 human pose estimation model from **Ultralytics** (subject to Ultralytics AGPL-3.0 / Enterprise licensing).
- **`ppe-detection.ipynb`**: Training notebook derived from the public `roboflow-ai/notebooks` YOLOv8 training template.

---

## 3. Python Runtime & Frontend Library Licenses

| Package / Asset | License | Scope / Note |
|---|---|---|
| `ultralytics` | **AGPL-3.0** | PyTorch YOLO wrapper & ONNX exporter (strong network copyleft if enabled at runtime) |
| `fpdf2` | **LGPL-3.0-only** | PDF safety compliance audit generation (`app/core/report_generator.py`) |
| `opencv-python` | Apache-2.0 | Video capture, image decoding, letterboxing, NMS, JPEG encoding |
| `onnxruntime` | MIT | Accelerated CPU/GPU ONNX inference |
| `fastapi`, `sqlalchemy`, `pydantic`, `pyjwt`, `argon2-cffi`, `aiosmtplib` | MIT | Web API, ORM, configuration validation, JWTs, password hashing, email client |
| `starlette`, `uvicorn`, `numpy`, `scipy`, `httpx` | BSD-3-Clause | ASGI server, math/Hungarian assignment, HTTP testing |
| `torch`, `torchvision` | BSD / Apache-2.0 mix | Deep learning runtime (when PyTorch backend is active) |
| Tailwind CSS, Chart.js, Lucide Icons, Google Fonts | MIT / ISC / OFL | Frontend UI styling, charting, iconography, and typography |
