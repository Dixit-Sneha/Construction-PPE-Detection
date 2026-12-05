from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class CameraCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    source_type: Literal["webcam", "rtsp", "file"]
    source_uri: str = Field(..., min_length=1, max_length=500)
    location: str | None = Field(None, max_length=120)
    username: str | None = Field(None, max_length=120)
    password: str | None = Field(None, max_length=256)
    timeout_seconds: float = Field(8.0, ge=1.0, le=60.0)
    enabled: bool = True
    visibility: Literal["site", "private"] = "site"


class CameraUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=100)
    source_uri: str | None = Field(None, min_length=1, max_length=500)
    location: str | None = Field(None, max_length=120)
    username: str | None = Field(None, max_length=120)
    password: str | None = Field(None, max_length=256)
    clear_credentials: bool = False
    timeout_seconds: float | None = Field(None, ge=1.0, le=60.0)
    enabled: bool | None = None
    visibility: Literal["site", "private"] | None = None


class CameraConnectionTestRequest(BaseModel):
    source_type: Literal["webcam", "rtsp", "file"]
    source_uri: str = Field(..., min_length=1, max_length=500)
    username: str | None = Field(None, max_length=120)
    password: str | None = Field(None, max_length=256)
    timeout_seconds: float = Field(8.0, ge=1.0, le=30.0)


class CameraConnectionTestResponse(BaseModel):
    reachable: bool
    status: str
    message: str
    latency_ms: float | None = None
    width: int | None = None
    height: int | None = None
    fps: float | None = None
    redacted_uri: str | None = None


class WebcamDeviceInfo(BaseModel):
    index: int
    name: str
    source_type: str = "webcam"
    source_uri: str
    available: bool
    in_use: bool = False
    width: int | None = None
    height: int | None = None


class CameraStatusResponse(BaseModel):
    camera_id: int
    is_running: bool
    enabled: bool
    is_demo: bool = False
    is_live: bool = True
    operational_status: str
    last_error: str | None = None
    last_connected_at: datetime | None = None
    reconnect_attempts: int = 0
    frames_processed: int = 0
    latest_counts: dict[str, Any] = Field(default_factory=dict)


class CameraResponse(BaseModel):
    id: int
    name: str
    source_type: str
    source_uri: str
    is_active: bool
    created_at: datetime
    is_running: bool = False
    location: str | None = None
    is_demo: bool = False
    is_live: bool = True
    enabled: bool = True
    operational_status: str = "configured"
    last_error: str | None = None
    last_connected_at: datetime | None = None
    timeout_seconds: float = 8.0
    has_credentials: bool = False
    metadata: dict[str, Any] | None = None
    updated_at: datetime | None = None
    counts: dict[str, Any] | None = None
    visibility: str = "site"

    model_config = {"from_attributes": True}
