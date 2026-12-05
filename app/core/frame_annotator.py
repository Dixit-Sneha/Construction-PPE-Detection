from __future__ import annotations

import cv2
import numpy as np

from app.core.detector import Detection
from app.core.pose import KEYPOINT_CONFIDENCE, SKELETON, Pose
from app.core.ppe_assigner import PersonStatus
from app.core.safety_zones import HAZARD_CLASSES, PolygonZone, worker_foot_point

COMPLIANT_COLOR = (34, 197, 94)     # Emerald green (BGR)
NO_VEST_COLOR = (0, 165, 255)       # Amber/Orange
CRITICAL_COLOR = (48, 48, 240)      # Bright Red
ZONE_COLOR = (38, 38, 220)          # Crimson zone overlay
SKELETON_COLOR = (235, 235, 235)


def draw_text_with_background(
    frame: np.ndarray,
    text: str,
    position: tuple[int, int],
    font_scale: float = 0.45,
    color: tuple[int, int, int] = (255, 255, 255),
    thickness: int = 1,
    bg_color: tuple[int, int, int] = (15, 23, 42),
    alpha: float = 0.78,
    padding: int = 5,
) -> None:
    font = cv2.FONT_HERSHEY_SIMPLEX
    text_width, text_height = cv2.getTextSize(text, font, font_scale, thickness)[0]
    x, y = position

    h_img, w_img = frame.shape[:2]
    x = max(padding, min(x, w_img - text_width - padding - 1))
    y = max(text_height + padding + 2, min(y, h_img - padding - 1))

    overlay = frame.copy()
    cv2.rectangle(
        overlay,
        (x - padding, y - text_height - padding),
        (x + text_width + padding, y + padding),
        bg_color,
        -1,
    )
    cv2.addWeighted(overlay, alpha, frame, 1 - alpha, 0, frame)
    cv2.putText(frame, text, (x, y), font, font_scale, color, thickness, cv2.LINE_AA)


def _draw_corner_box(
    frame: np.ndarray,
    x1: int,
    y1: int,
    x2: int,
    y2: int,
    color: tuple[int, int, int],
    thickness: int = 2,
) -> None:
    """Draw a modern HUD corner-bracket bounding box with subtle thin border."""
    cv2.rectangle(frame, (x1, y1), (x2, y2), color, 1)
    corner = max(10, min(22, (x2 - x1) // 4, (y2 - y1) // 4))
    t = thickness + 1
    # Top-left
    cv2.line(frame, (x1, y1), (x1 + corner, y1), color, t, cv2.LINE_AA)
    cv2.line(frame, (x1, y1), (x1, y1 + corner), color, t, cv2.LINE_AA)
    # Top-right
    cv2.line(frame, (x2, y1), (x2 - corner, y1), color, t, cv2.LINE_AA)
    cv2.line(frame, (x2, y1), (x2, y1 + corner), color, t, cv2.LINE_AA)
    # Bottom-left
    cv2.line(frame, (x1, y2), (x1 + corner, y2), color, t, cv2.LINE_AA)
    cv2.line(frame, (x1, y2), (x1, y2 - corner), color, t, cv2.LINE_AA)
    # Bottom-right
    cv2.line(frame, (x2, y2), (x2 - corner, y2), color, t, cv2.LINE_AA)
    cv2.line(frame, (x2, y2), (x2, y2 - corner), color, t, cv2.LINE_AA)


def draw_skeleton(frame: np.ndarray, pose: Pose) -> None:
    kpts = pose.keypoints
    for a, b in SKELETON:
        if kpts[a, 2] >= KEYPOINT_CONFIDENCE and kpts[b, 2] >= KEYPOINT_CONFIDENCE:
            pt_a = (int(kpts[a, 0]), int(kpts[a, 1]))
            pt_b = (int(kpts[b, 0]), int(kpts[b, 1]))
            cv2.line(frame, pt_a, pt_b, SKELETON_COLOR, 1, cv2.LINE_AA)
    for x, y, conf in kpts:
        if conf >= KEYPOINT_CONFIDENCE:
            cv2.circle(frame, (int(x), int(y)), 3, (0, 255, 255), -1, cv2.LINE_AA)


def draw_zones(frame: np.ndarray, zones: list[PolygonZone]) -> None:
    if not zones:
        return
    h, w = frame.shape[:2]
    overlay = frame.copy()
    for zone in zones:
        pts = zone.to_pixel_points(w, h)
        if len(pts) < 3:
            continue
        cv2.fillPoly(overlay, [pts], ZONE_COLOR)
        cv2.polylines(frame, [pts], True, ZONE_COLOR, 2, cv2.LINE_AA)
        cx, cy = pts.mean(axis=0).astype(int)
        draw_text_with_background(
            frame,
            f"ZONE: {zone.name}",
            (int(cx) - 40, int(cy)),
            font_scale=0.45,
            bg_color=ZONE_COLOR,
            alpha=0.85,
        )
    cv2.addWeighted(overlay, 0.18, frame, 0.82, 0, frame)


def draw_person(frame: np.ndarray, status: PersonStatus) -> None:
    p = status.person
    if status.risk_level == "CRITICAL":
        color = CRITICAL_COLOR
    elif status.risk_level == "WARNING":
        color = NO_VEST_COLOR
    else:
        color = COMPLIANT_COLOR

    if status.pose is not None:
        draw_skeleton(frame, status.pose)

    _draw_corner_box(frame, p.x1, p.y1, p.x2, p.y2, color)

    fx, fy = worker_foot_point(p, status.pose)
    cv2.circle(frame, (int(fx), int(fy)), 4, color, -1, cv2.LINE_AA)

    tags = [f"ID #{status.track_id}" if status.track_id is not None else "Worker"]
    if not status.has_hardhat:
        tags.append("NO HARDHAT")
    if not status.has_vest:
        tags.append("NO VEST")
    if status.in_danger_zone:
        tags.append("DANGER ZONE")
    if status.near_machinery:
        tags.append("PROXIMITY")
    if len(tags) == 1:
        tags.append("COMPLIANT")

    draw_text_with_background(
        frame,
        " | ".join(tags),
        (p.x1, p.y1 - 8),
        font_scale=0.42,
        color=(255, 255, 255),
        bg_color=color,
        alpha=0.88,
        padding=4,
    )


def annotate_frame(
    frame: np.ndarray,
    detections: list[Detection],
    hardhat_count: int,
    vest_count: int,
    person_count: int,
    show_email_sent: bool = False,
    persons: list[PersonStatus] | None = None,
    zones: list[PolygonZone] | None = None,
    inference_ms: float | None = None,
    compliance_rate: float | None = None,
) -> np.ndarray:
    annotated = frame.copy()

    if zones:
        draw_zones(annotated, zones)

    for det in detections:
        if persons is not None and det.class_name == "Person":
            continue
        is_hazard = det.class_name.lower() in HAZARD_CLASSES
        cv2.rectangle(annotated, (det.x1, det.y1), (det.x2, det.y2), det.color, 2)
        prefix = "[HAZARD] " if is_hazard else ""
        label = f"{prefix}{det.class_name} ({det.confidence:.2f})"
        draw_text_with_background(
            annotated,
            label,
            (det.x1, det.y1 - 8),
            font_scale=0.38,
            color=(255, 255, 255),
            bg_color=det.color,
            alpha=0.8,
            padding=3,
        )

    for status in persons or []:
        draw_person(annotated, status)

    # Top-left HUD telemetry panel
    hud_lines = [
        f"Workers: {person_count} | Hardhats: {hardhat_count} | Vests: {vest_count}",
    ]
    if compliance_rate is not None:
        hud_lines.append(f"Site Compliance: {compliance_rate:.0f}%")
    if inference_ms is not None and inference_ms > 0:
        fps = 1000.0 / inference_ms
        hud_lines.append(f"Inference: {inference_ms:.1f} ms ({fps:.1f} FPS)")

    for i, text in enumerate(hud_lines):
        draw_text_with_background(
            annotated,
            text,
            (12, 26 + i * 26),
            font_scale=0.46,
            color=(248, 250, 252),
            bg_color=(15, 23, 42),
            alpha=0.78,
            padding=5,
        )

    if show_email_sent:
        draw_text_with_background(
            annotated,
            "ALERT DISPATCHED",
            (annotated.shape[1] - 160, 26),
            font_scale=0.48,
            color=(255, 255, 255),
            bg_color=(220, 38, 38),
            alpha=0.9,
            padding=5,
        )

    return annotated
