"""Export the YOLOv8 PPE PyTorch model (Model/ppe.pt) to ONNX for accelerated inference."""
from __future__ import annotations

import argparse
import os
import shutil

from ultralytics import YOLO


def export_model(weights: str, output: str, imgsz: int = 640) -> str:
    if not os.path.exists(weights):
        raise FileNotFoundError(f"Weights file not found: {weights}")

    model = YOLO(weights)
    exported_path = model.export(format="onnx", imgsz=imgsz, simplify=False)
    exported_str = str(exported_path)

    os.makedirs(os.path.dirname(output) or ".", exist_ok=True)
    if os.path.abspath(exported_str) != os.path.abspath(output):
        shutil.move(exported_str, output)
    return output


def main() -> None:
    parser = argparse.ArgumentParser(description="Export YOLOv8 PPE weights to ONNX")
    parser.add_argument("--weights", default="Model/ppe.pt", help="Input .pt weights path")
    parser.add_argument("--output", default="Model/ppe.onnx", help="Output .onnx path")
    parser.add_argument("--imgsz", type=int, default=640, help="Inference square size")
    args = parser.parse_args()

    out = export_model(args.weights, args.output, imgsz=args.imgsz)
    print(f"Exported ONNX model to: {out}")


if __name__ == "__main__":
    main()
