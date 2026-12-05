from __future__ import annotations

import secrets
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

# Ephemeral process secret used ONLY in dev/test when JWT_SECRET_KEY is unset.
_DEV_EPHEMERAL_SECRET = secrets.token_urlsafe(48)

PLACEHOLDER_SECRETS = {
    "",
    "change-me",
    "change-me-in-production",
    "change-this-to-a-long-random-secret",
    "dev-insecure-secret-change-in-production",
    "secret",
    "your-secret-key",
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # Application
    APP_ENV: Literal["dev", "staging", "prod"] = "dev"
    LOG_LEVEL: str = "INFO"
    HOST: str = "127.0.0.1"
    PORT: int = 8000
    ENABLE_API_DOCS_IN_PROD: bool = False

    # Database
    DATABASE_URL: str = "sqlite+aiosqlite:///./ppe_detection.db"

    # Model & Inference
    MODEL_PATH: str = "Model/ppe.pt"
    ONNX_MODEL_PATH: str = "Model/ppe.onnx"
    INFERENCE_BACKEND: Literal["auto", "pytorch", "onnx"] = "auto"
    DETECTION_CONFIDENCE: float = 0.5

    # PPE & Spatial Safety Rules
    REQUIRED_PPE: str = "Hardhat,Safety Vest"
    ENABLE_PROXIMITY_ALERTS: bool = True
    MACHINERY_PROXIMITY_RATIO: float = 0.35
    ENABLE_DANGER_ZONES: bool = True

    # Person tracking (per-worker IDs and per-worker violations)
    ENABLE_TRACKING: bool = True
    TRACK_IOU_THRESHOLD: float = 0.3
    TRACK_MAX_AGE: int = 30
    TRACK_MIN_HITS: int = 3
    PPE_SMOOTHING_WINDOW: int = 15

    # Pose estimation
    ENABLE_POSE: bool = True
    POSE_MODEL_PATH: str = "yolo11n-pose.pt"
    POSE_ONNX_MODEL_PATH: str = "Model/yolo11n-pose.onnx"
    POSE_CONFIDENCE: float = 0.5

    # Storage & Uploads
    FRAMES_DIR: str = "violation_frames"
    UPLOADS_DIR: str = "uploads"
    DEMO_VIDEO_PATH: str = "Visuals/ppe-detection-demo.mp4"
    MAX_IMAGE_UPLOAD_BYTES: int = 10 * 1024 * 1024  # 10 MB
    MAX_VIDEO_UPLOAD_BYTES: int = 50 * 1024 * 1024  # 50 MB
    ALLOWED_MEDIA_DIRS: str = "Visuals,test_assets,uploads"

    # Camera / Multi-Camera Runtime & SSRF Protections
    CAMERA_CREDENTIALS_KEY: str = ""
    ALLOW_PRIVATE_RTSP_HOSTS: bool = False
    ALLOWED_RTSP_HOSTS: str = ""
    SUPPORTED_CAMERA_SOURCE_TYPES: str = "webcam,rtsp,file"
    MAX_ACTIVE_CAMERAS: int = 4
    MAX_INFERENCE_WORKERS: int = 1
    CAMERA_CONNECT_TIMEOUT_SECONDS: float = 8.0
    CAMERA_READ_TIMEOUT_SECONDS: float = 5.0
    CAMERA_RECONNECT_MAX_ATTEMPTS: int = 5
    CAMERA_RECONNECT_BACKOFF_SECONDS: float = 2.0
    CAMERA_MAX_FPS: float = 10.0
    CAMERA_FRAME_QUEUE_SIZE: int = 2
    CAMERA_VIDEO_MAX_DURATION_SECONDS: int = 600
    PREVIEW_WIDTH: int = 480
    PREVIEW_HEIGHT: int = 270
    PREVIEW_JPEG_QUALITY: int = 70
    STREAM_MAX_FPS: float = 25.0

    # Alert timing
    ALERT_COOLDOWN_SECONDS: int = 10
    VIOLATION_PERSIST_SECONDS: int = 10

    # Authentication & Sessions
    AUTH_ENABLED: bool = False
    JWT_SECRET_KEY: str = ""
    JWT_ALGORITHM: str = "HS256"
    JWT_ISSUER: str = "siteguard-api"
    JWT_AUDIENCE: str = "siteguard-console"
    JWT_EXPIRE_MINUTES: int = 60
    COOKIE_NAME: str = "siteguard_session"
    CSRF_COOKIE_NAME: str = "siteguard_csrf"
    COOKIE_SECURE: bool = False

    # Optional env-based initial user bootstrap (never hardcoded passwords)
    ADMIN_USERNAME: str = "admin"
    ADMIN_PASSWORD: str = ""
    SUPERVISOR_USERNAME: str = "supervisor"
    SUPERVISOR_PASSWORD: str = ""
    VIEWER_USERNAME: str = "viewer"
    VIEWER_PASSWORD: str = ""

    # CORS & Trusted Hosts
    CORS_ALLOWED_ORIGINS: str = "http://localhost:8000,http://127.0.0.1:8000"
    TRUSTED_HOSTS: str = "localhost,127.0.0.1,test,testserver"

    # Rate Limiting
    LOGIN_RATE_LIMIT_MAX: int = 10
    LOGIN_RATE_LIMIT_WINDOW_SECONDS: int = 60
    INFERENCE_RATE_LIMIT_MAX: int = 20
    INFERENCE_RATE_LIMIT_WINDOW_SECONDS: int = 60
    CAMERA_TEST_RATE_LIMIT_MAX: int = 15
    CAMERA_TEST_RATE_LIMIT_WINDOW_SECONDS: int = 60

    # Email
    SENDER_EMAIL: str = ""
    RECEIVER_EMAIL: str = ""
    EMAIL_PASSWORD: str = ""
    SMTP_HOST: str = "smtp.gmail.com"
    SMTP_PORT: int = 587

    # Optional webhook alerts
    SLACK_WEBHOOK_URL: str = ""
    WEBHOOK_URL: str = ""

    @property
    def required_ppe_set(self) -> tuple[str, ...]:
        return tuple(item.strip() for item in self.REQUIRED_PPE.split(",") if item.strip())

    @property
    def effective_jwt_secret(self) -> str:
        if self.JWT_SECRET_KEY:
            return self.JWT_SECRET_KEY
        if self.APP_ENV == "dev":
            return _DEV_EPHEMERAL_SECRET
        return ""

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.CORS_ALLOWED_ORIGINS.split(",") if o.strip()]

    @property
    def trusted_hosts_list(self) -> list[str]:
        return [h.strip() for h in self.TRUSTED_HOSTS.split(",") if h.strip()]

    @property
    def allowed_media_dirs_list(self) -> list[str]:
        return [d.strip() for d in self.ALLOWED_MEDIA_DIRS.split(",") if d.strip()]

    @property
    def allowed_rtsp_hosts_set(self) -> set[str]:
        return {h.strip().lower() for h in self.ALLOWED_RTSP_HOSTS.split(",") if h.strip()}

    @property
    def supported_source_types_set(self) -> set[str]:
        return {
            s.strip().lower()
            for s in self.SUPPORTED_CAMERA_SOURCE_TYPES.split(",")
            if s.strip()
        }


def validate_security_config(cfg: Settings) -> None:
    """Fail closed when critical security settings are invalid or missing in prod/staging."""
    if cfg.JWT_ALGORITHM != "HS256":
        raise RuntimeError(f"Unsupported JWT_ALGORITHM {cfg.JWT_ALGORITHM!r}; only HS256 is permitted.")

    if cfg.APP_ENV in ("prod", "staging"):
        if not cfg.AUTH_ENABLED:
            raise RuntimeError(
                f"AUTH_ENABLED must be true when APP_ENV={cfg.APP_ENV!r}. Refusing insecure startup."
            )
        secret = cfg.JWT_SECRET_KEY.strip()
        if secret.lower() in PLACEHOLDER_SECRETS or len(secret) < 32:
            raise RuntimeError(
                "JWT_SECRET_KEY must be a strong, non-placeholder secret (>= 32 chars) in prod/staging."
            )
        if not cfg.COOKIE_SECURE:
            raise RuntimeError(
                f"COOKIE_SECURE must be true when APP_ENV={cfg.APP_ENV!r}."
            )
        if "*" in cfg.cors_origins_list:
            raise RuntimeError("Wildcard CORS origins ('*') are forbidden in prod/staging.")


settings = Settings()
