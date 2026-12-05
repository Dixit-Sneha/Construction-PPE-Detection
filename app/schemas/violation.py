from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class ViolationResponse(BaseModel):
    id: int
    camera_id: int | None = None
    violation_type: str
    severity: str = "HIGH"
    confidence: float
    timestamp: datetime
    frame_path: str | None = None
    track_id: int | None = None
    details: str | None = None
    resolved_at: datetime | None = None
    resolved_by: str | None = None
    resolution_note: str | None = None
    frame_url: str | None = None

    model_config = {"from_attributes": True}


class ViolationListResponse(BaseModel):
    total: int
    page: int
    page_size: int
    items: list[ViolationResponse]


class ViolationResolveRequest(BaseModel):
    resolved_by: str = "Safety Officer"
    resolution_note: str | None = None
