from __future__ import annotations

from pathlib import Path

from fastapi import HTTPException, UploadFile, status

IMAGE_SIGNATURES: tuple[tuple[bytes, str], ...] = (
    (b"\xff\xd8\xff", "image/jpeg"),
    (b"\x89PNG\r\n\x1a\n", "image/png"),
    (b"BM", "image/bmp"),
)


def _is_valid_image_magic(data: bytes) -> bool:
    if any(data.startswith(sig) for sig, _ in IMAGE_SIGNATURES):
        return True
    # WEBP: RIFF....WEBP
    return len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP"


def _is_valid_video_magic(data: bytes) -> bool:
    if len(data) < 12:
        return False
    # MP4 / MOV ISO Base Media: ....ftyp
    if data[4:8] == b"ftyp":
        return True
    # AVI: RIFF....AVI
    if data[:4] == b"RIFF" and data[8:12] == b"AVI ":
        return True
    # Matroska / WebM: EBML header
    return data[:4] == b"\x1a\x45\xdf\xa3"


async def read_validated_upload(
    file: UploadFile,
    *,
    kind: str,
    max_bytes: int,
) -> bytes:
    """Read an UploadFile up to max_bytes and verify actual file magic bytes."""
    chunks: list[bytes] = []
    total = 0
    chunk_size = 256 * 1024

    while True:
        chunk = await file.read(chunk_size)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail=f"Uploaded {kind} exceeds maximum allowed size ({max_bytes // (1024 * 1024)} MB).",
            )
        chunks.append(chunk)

    data = b"".join(chunks)
    if not data:
        raise HTTPException(status_code=400, detail=f"Uploaded {kind} is empty.")

    if kind == "image" and not _is_valid_image_magic(data):
        raise HTTPException(
            status_code=400,
            detail="Unsupported image content. Only JPEG, PNG, WEBP, and BMP files are accepted.",
        )
    if kind == "video" and not _is_valid_video_magic(data):
        raise HTTPException(
            status_code=400,
            detail="Unsupported video content. Only MP4, MOV, AVI, MKV, and WEBM files are accepted.",
        )

    return data


def safe_resolve_under(base_dir: str, rel_path: str) -> Path:
    """Resolve rel_path strictly inside base_dir, preventing path traversal."""
    if not rel_path or "\x00" in rel_path:
        raise HTTPException(status_code=404, detail="File not found")

    cleaned = rel_path.replace("\\", "/").lstrip("/")
    root = Path(base_dir).resolve()
    target = (root / cleaned).resolve()
    if not target.is_relative_to(root) or not target.is_file():
        raise HTTPException(status_code=404, detail="File not found")
    return target


def infer_video_extension(data: bytes) -> str:
    """Derive a safe canonical file extension from validated video magic bytes."""
    if data[:4] == b"RIFF" and data[8:12] == b"AVI ":
        return ".avi"
    if data[:4] == b"\x1a\x45\xdf\xa3":
        return ".mkv"
    return ".mp4"


def probe_video_file(path: Path, max_duration_seconds: int = 600) -> dict:
    """Open a video file via OpenCV to confirm decodability and enforce duration limits."""
    import cv2

    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise ValueError("Uploaded file cannot be decoded as a supported video stream.")
    try:
        ret, frame = cap.read()
        if not ret or frame is None:
            raise ValueError("Uploaded video contains no readable frames.")
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
        frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or frame.shape[1])
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or frame.shape[0])
        duration = round(frame_count / fps, 2) if (fps > 0 and frame_count > 0) else None
        if duration is not None and duration > max_duration_seconds:
            raise ValueError(
                f"Video duration ({duration:.0f}s) exceeds the {max_duration_seconds}s limit."
            )
        return {
            "width": width,
            "height": height,
            "fps": round(fps, 2) if fps > 0 else None,
            "frame_count": frame_count if frame_count > 0 else None,
            "duration_seconds": duration,
        }
    finally:
        cap.release()
