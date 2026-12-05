from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Literal

import cv2
import numpy as np

from app.core.detector import _letterbox
from app.core.logging import get_logger

logger = get_logger(__name__)

# COCO-17 keypoint indices
NOSE, LEFT_EYE, RIGHT_EYE, LEFT_EAR, RIGHT_EAR = 0, 1, 2, 3, 4
LEFT_SHOULDER, RIGHT_SHOULDER = 5, 6
LEFT_HIP, RIGHT_HIP = 11, 12
LEFT_ANKLE, RIGHT_ANKLE = 15, 16

HEAD_KEYPOINTS = (NOSE, LEFT_EYE, RIGHT_EYE, LEFT_EAR, RIGHT_EAR)
FACE_KEYPOINTS = (NOSE, LEFT_EYE, RIGHT_EYE)
TORSO_KEYPOINTS = (LEFT_SHOULDER, RIGHT_SHOULDER, LEFT_HIP, RIGHT_HIP)
ANKLE_KEYPOINTS = (LEFT_ANKLE, RIGHT_ANKLE)

# Limb connections for drawing the skeleton
SKELETON: list[tuple[int, int]] = [
    (15, 13), (13, 11), (16, 14), (14, 12), (11, 12),  # legs + hips
    (5, 11), (6, 12), (5, 6),                          # torso
    (5, 7), (7, 9), (6, 8), (8, 10),                   # arms
    (1, 2), (0, 1), (0, 2), (1, 3), (2, 4), (3, 5), (4, 6),  # head
]

KEYPOINT_CONFIDENCE = 0.5


@dataclass
class Pose:
    x1: int
    y1: int
    x2: int
    y2: int
    confidence: float
    keypoints: np.ndarray  # (17, 3): x, y, confidence

    def visible(self, indices: tuple[int, ...]) -> np.ndarray:
        """Return (K, 2) xy of the given keypoints whose confidence passes the threshold."""
        kpts = self.keypoints[list(indices)]
        return kpts[kpts[:, 2] >= KEYPOINT_CONFIDENCE, :2]


class PoseEstimator:
    def __init__(
        self,
        model_path: str,
        confidence: float = 0.5,
        backend: Literal["auto", "pytorch", "onnx"] = "auto",
        onnx_path: str | None = None,
        iou_threshold: float = 0.45,
    ) -> None:
        self.confidence = confidence
        self.iou_threshold = iou_threshold
        self._ort_session = None
        self._ort_input_name: str | None = None
        self._ort_input_shape: tuple[int, int] = (640, 640)
        self.model = None

        resolved_onnx = onnx_path or (model_path if model_path.endswith(".onnx") else None)
        use_onnx = backend == "onnx" or (
            backend == "auto" and resolved_onnx is not None and os.path.exists(resolved_onnx)
        )

        if use_onnx and resolved_onnx and os.path.exists(resolved_onnx):
            self._init_onnx(resolved_onnx)
            self.backend_used = "onnxruntime"
        else:
            from ultralytics import YOLO

            self.model = YOLO(model_path)
            self.backend_used = "pytorch"
            logger.info("PoseEstimator loaded (PyTorch): %s (conf=%.2f)", model_path, confidence)

    def _init_onnx(self, onnx_path: str) -> None:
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
        logger.info(
            "PoseEstimator loaded (ONNX Runtime %s): %s (conf=%.2f)",
            self._ort_session.get_providers()[0],
            onnx_path,
            self.confidence,
        )

    def _decode_onnx_predictions(
        self,
        raw_output: np.ndarray,
        frame_shape: tuple[int, int],
        ratio: float,
        pad: tuple[float, float],
    ) -> list[Pose]:
        h_orig, w_orig = frame_shape
        dw, dh = pad
        preds = np.squeeze(raw_output)
        if preds.ndim == 2 and (
            (preds.shape[0] == 56 and preds.shape[1] != 56)
            or preds.shape[0] < preds.shape[1]
        ):
            preds = preds.T  # (N, 56) = 4 bbox + 1 conf + 17*3 keypoints

        if preds.ndim != 2 or preds.shape[0] == 0 or preds.shape[1] < 56:
            return []

        confs = preds[:, 4]
        mask = confs >= self.confidence
        if not np.any(mask):
            return []

        preds = preds[mask]
        confs = confs[mask]

        cx, cy, bw, bh = preds[:, 0], preds[:, 1], preds[:, 2], preds[:, 3]
        x1 = (cx - bw / 2.0 - dw) / ratio
        y1 = (cy - bh / 2.0 - dh) / ratio
        x2 = (cx + bw / 2.0 - dw) / ratio
        y2 = (cy + bh / 2.0 - dh) / ratio

        nms_boxes = np.stack([x1, y1, x2 - x1, y2 - y1], axis=1).tolist()
        indices = cv2.dnn.NMSBoxes(
            nms_boxes, confs.tolist(), self.confidence, self.iou_threshold
        )
        if len(indices) == 0:
            return []

        poses: list[Pose] = []
        for idx in np.array(indices).flatten():
            kpts = preds[idx, 5:56].reshape(17, 3).copy()
            kpts[:, 0] = np.clip((kpts[:, 0] - dw) / ratio, 0.0, float(w_orig))
            kpts[:, 1] = np.clip((kpts[:, 1] - dh) / ratio, 0.0, float(h_orig))
            poses.append(
                Pose(
                    x1=max(0, int(round(x1[idx]))),
                    y1=max(0, int(round(y1[idx]))),
                    x2=min(w_orig, int(round(x2[idx]))),
                    y2=min(h_orig, int(round(y2[idx]))),
                    confidence=float(confs[idx]),
                    keypoints=kpts,
                )
            )
        return poses

    def _estimate_onnx(self, frame: np.ndarray) -> list[Pose]:
        assert self._ort_session is not None and self._ort_input_name is not None
        padded, ratio, pad = _letterbox(frame, self._ort_input_shape)
        rgb = cv2.cvtColor(padded, cv2.COLOR_BGR2RGB)
        blob = np.transpose(rgb.astype(np.float32) / 255.0, (2, 0, 1))[None, ...]
        outputs = self._ort_session.run(None, {self._ort_input_name: blob})
        return self._decode_onnx_predictions(outputs[0], frame.shape[:2], ratio, pad)

    def estimate(self, frame: np.ndarray) -> list[Pose]:
        if self.backend_used == "onnxruntime":
            return self._estimate_onnx(frame)

        results = self.model(frame, conf=self.confidence, verbose=False)
        poses: list[Pose] = []

        for result in results:
            if result.boxes is None or result.keypoints is None:
                continue
            boxes = result.boxes.xyxy.cpu().numpy()
            confs = result.boxes.conf.cpu().numpy()
            keypoints = result.keypoints.data.cpu().numpy()
            for box, conf, kpts in zip(boxes, confs, keypoints, strict=False):
                poses.append(
                    Pose(
                        x1=int(box[0]),
                        y1=int(box[1]),
                        x2=int(box[2]),
                        y2=int(box[3]),
                        confidence=float(conf),
                        keypoints=kpts,
                    )
                )

        return poses
