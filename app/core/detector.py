from __future__ import annotations

import os
import time
from collections import deque
from dataclasses import dataclass
from typing import Literal

import cv2
import numpy as np

from app.core.logging import get_logger

logger = get_logger(__name__)

# Default class taxonomy matching Model/ppe.pt
DEFAULT_CLASS_NAMES: dict[int, str] = {
    0: "Hardhat",
    1: "Mask",
    2: "NO-Hardhat",
    3: "NO-Mask",
    4: "NO-Safety Vest",
    5: "Person",
    6: "Safety Cone",
    7: "Safety Vest",
    8: "machinery",
    9: "vehicle",
}

# BGR colours matching original webcam.py
CLASS_COLORS: dict[int, tuple[int, int, int]] = {
    0: (255, 0, 0),      # Hardhat
    1: (0, 255, 0),      # Mask
    2: (0, 0, 255),      # NO-Hardhat
    3: (255, 255, 0),    # NO-Mask
    4: (255, 0, 255),    # NO-Safety Vest
    5: (0, 255, 255),    # Person
    6: (128, 0, 128),    # Safety Cone
    7: (128, 128, 0),    # Safety Vest
    8: (0, 140, 255),    # machinery
    9: (128, 128, 128),  # vehicle
}


@dataclass
class Detection:
    class_id: int
    class_name: str
    confidence: float
    x1: int
    y1: int
    x2: int
    y2: int
    color: tuple[int, int, int]
    track_id: int | None = None  # set by IoUTracker for tracked objects


def _letterbox(
    image: np.ndarray, new_shape: tuple[int, int] = (640, 640)
) -> tuple[np.ndarray, float, tuple[float, float]]:
    """Resize and pad image while preserving aspect ratio (YOLOv8 preprocessing)."""
    h, w = image.shape[:2]
    r = min(new_shape[0] / h, new_shape[1] / w)
    new_unpad = (int(round(w * r)), int(round(h * r)))
    dw = (new_shape[1] - new_unpad[0]) / 2.0
    dh = (new_shape[0] - new_unpad[1]) / 2.0

    if (w, h) != new_unpad:
        image = cv2.resize(image, new_unpad, interpolation=cv2.INTER_LINEAR)

    top, bottom = int(round(dh - 0.1)), int(round(dh + 0.1))
    left, right = int(round(dw - 0.1)), int(round(dw + 0.1))
    padded = cv2.copyMakeBorder(
        image, top, bottom, left, right, cv2.BORDER_CONSTANT, value=(114, 114, 114)
    )
    return padded, r, (dw, dh)


class PPEDetector:
    def __init__(
        self,
        model_path: str,
        confidence: float = 0.5,
        backend: Literal["auto", "pytorch", "onnx"] = "auto",
        onnx_path: str | None = None,
        iou_threshold: float = 0.45,
    ) -> None:
        self.model_path = model_path
        self.confidence = confidence
        self.iou_threshold = iou_threshold
        self._latencies_ms: deque[float] = deque(maxlen=100)
        self.total_inferences: int = 0
        self.last_inference_ms: float = 0.0

        resolved_onnx = onnx_path or (model_path if model_path.endswith(".onnx") else None)
        use_onnx = backend == "onnx" or (
            backend == "auto" and resolved_onnx is not None and os.path.exists(resolved_onnx)
        )

        self._ort_session = None
        self._ort_input_name: str | None = None
        self._ort_input_shape: tuple[int, int] = (640, 640)
        self._names: dict[int, str] = dict(DEFAULT_CLASS_NAMES)
        self.model = None

        if use_onnx and resolved_onnx and os.path.exists(resolved_onnx):
            self._init_onnx(resolved_onnx)
            self.backend_used = "onnxruntime"
        else:
            from ultralytics import YOLO

            self.model = YOLO(model_path)
            self._names = dict(self.model.names)
            self.backend_used = "pytorch"
            logger.info("PPEDetector loaded (PyTorch): %s (conf=%.2f)", model_path, confidence)

    def _init_onnx(self, onnx_path: str) -> None:
        import json

        import onnxruntime as ort

        providers = ort.get_available_providers()
        preferred = [p for p in ("CUDAExecutionProvider", "CPUExecutionProvider") if p in providers]
        self._ort_session = ort.InferenceSession(
            onnx_path, providers=preferred or ["CPUExecutionProvider"]
        )
        inp = self._ort_session.get_inputs()[0]
        self._ort_input_name = inp.name
        if len(inp.shape) == 4 and isinstance(inp.shape[2], int) and isinstance(inp.shape[3], int):
            self._ort_input_shape = (inp.shape[2], inp.shape[3])

        meta = self._ort_session.get_modelmeta().custom_metadata_map
        if "names" in meta:
            try:
                raw_names = json.loads(meta["names"].replace("'", '"'))
                self._names = {int(k): str(v) for k, v in raw_names.items()}
            except Exception:
                pass
        logger.info(
            "PPEDetector loaded (ONNX Runtime %s): %s (conf=%.2f)",
            self._ort_session.get_providers()[0],
            onnx_path,
            self.confidence,
        )

    @property
    def class_names(self) -> dict[int, str]:
        return self._names

    @property
    def avg_inference_ms(self) -> float:
        if not self._latencies_ms:
            return 0.0
        return float(sum(self._latencies_ms) / len(self._latencies_ms))

    @property
    def estimated_fps(self) -> float:
        avg = self.avg_inference_ms
        return round(1000.0 / avg, 1) if avg > 0 else 0.0

    def _detect_onnx(self, frame: np.ndarray) -> list[Detection]:
        assert self._ort_session is not None and self._ort_input_name is not None
        h_orig, w_orig = frame.shape[:2]
        padded, ratio, (dw, dh) = _letterbox(frame, self._ort_input_shape)
        rgb = cv2.cvtColor(padded, cv2.COLOR_BGR2RGB)
        blob = np.transpose(rgb.astype(np.float32) / 255.0, (2, 0, 1))[None, ...]

        outputs = self._ort_session.run(None, {self._ort_input_name: blob})
        preds = np.squeeze(outputs[0])
        if preds.ndim == 2 and preds.shape[0] < preds.shape[1]:
            preds = preds.T  # (N, 4 + num_classes)

        if preds.shape[0] == 0:
            return []

        boxes_xywh = preds[:, :4]
        scores_mat = preds[:, 4:]
        class_ids = np.argmax(scores_mat, axis=1)
        confidences = scores_mat[np.arange(len(preds)), class_ids]

        mask = confidences >= self.confidence
        if not np.any(mask):
            return []

        boxes_xywh = boxes_xywh[mask]
        confidences = confidences[mask]
        class_ids = class_ids[mask]

        # Convert xywh (padded) to xyxy (original image coords)
        cx, cy, bw, bh = boxes_xywh[:, 0], boxes_xywh[:, 1], boxes_xywh[:, 2], boxes_xywh[:, 3]
        x1 = (cx - bw / 2.0 - dw) / ratio
        y1 = (cy - bh / 2.0 - dh) / ratio
        x2 = (cx + bw / 2.0 - dw) / ratio
        y2 = (cy + bh / 2.0 - dh) / ratio

        # Offset boxes by class_id for class-aware NMS (matching Ultralytics YOLO)
        offsets = class_ids.astype(np.float32) * 4096.0
        nms_boxes = np.stack([x1 + offsets, y1 + offsets, x2 - x1, y2 - y1], axis=1).tolist()
        indices = cv2.dnn.NMSBoxes(
            nms_boxes, confidences.tolist(), self.confidence, self.iou_threshold
        )
        if len(indices) == 0:
            return []

        detections: list[Detection] = []
        for idx in np.array(indices).flatten():
            cls = int(class_ids[idx])
            detections.append(
                Detection(
                    class_id=cls,
                    class_name=self._names.get(cls, str(cls)),
                    confidence=float(confidences[idx]),
                    x1=max(0, int(round(x1[idx]))),
                    y1=max(0, int(round(y1[idx]))),
                    x2=min(w_orig, int(round(x2[idx]))),
                    y2=min(h_orig, int(round(y2[idx]))),
                    color=CLASS_COLORS.get(cls, (200, 200, 200)),
                )
            )
        return detections

    def detect(self, frame: np.ndarray) -> list[Detection]:
        t0 = time.perf_counter()
        if self.backend_used == "onnxruntime":
            detections = self._detect_onnx(frame)
        else:
            results = self.model(frame, conf=self.confidence, verbose=False)
            detections = []
            for result in results:
                if result.boxes is None:
                    continue
                for box in result.boxes:
                    cls = int(box.cls[0])
                    detections.append(
                        Detection(
                            class_id=cls,
                            class_name=self._names.get(cls, str(cls)),
                            confidence=float(box.conf[0]),
                            x1=int(box.xyxy[0][0]),
                            y1=int(box.xyxy[0][1]),
                            x2=int(box.xyxy[0][2]),
                            y2=int(box.xyxy[0][3]),
                            color=CLASS_COLORS.get(cls, (200, 200, 200)),
                        )
                    )

        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        self.last_inference_ms = round(elapsed_ms, 2)
        self._latencies_ms.append(elapsed_ms)
        self.total_inferences += 1
        return detections
