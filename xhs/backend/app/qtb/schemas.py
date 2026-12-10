from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, Field


class ModeOut(BaseModel):
    mode: str
    updated_by: Optional[str] = ""
    updated_at: Optional[datetime] = None
    note: str = ""


class ModeUpdate(BaseModel):
    mode: str = Field(pattern="^(legacy|shadow|primary)$")
    note: str = ""


class CutoverLogOut(BaseModel):
    id: int
    action: str
    actor: str
    detail: str
    created_at: datetime


class ShadowStatsOut(BaseModel):
    total: int = 0
    ok: int = 0
    mismatch: int = 0
    diff_rate: float = 0.0
    pass_gate: bool = False
    by_kind: dict[str, dict[str, int]] = {}


class ShadowDiffsOut(BaseModel):
    total: int = 0
    items: list[dict[str, Any]] = []


class HealthOut(BaseModel):
    status: str = "ok"
    mode: str = "legacy"
