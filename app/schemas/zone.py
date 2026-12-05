from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class SafetyZoneCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    zone_type: Literal["restricted", "crane", "excavation", "ppe_mandatory"] = "restricted"
    points: list[tuple[float, float]] = Field(..., min_length=3, max_length=32)

    @field_validator("points")
    @classmethod
    def validate_normalized_points(cls, pts: list[tuple[float, float]]) -> list[tuple[float, float]]:
        for x, y in pts:
            if not (0.0 <= x <= 1.0 and 0.0 <= y <= 1.0):
                raise ValueError("Zone polygon coordinates must be normalized between 0.0 and 1.0.")
        return pts


class SafetyZoneResponse(BaseModel):
    id: int
    camera_id: int
    name: str
    zone_type: str
    points: list[tuple[float, float]]
    is_active: bool
    created_at: datetime
