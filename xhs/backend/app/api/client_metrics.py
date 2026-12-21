from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from backend.app.services import web_vitals

router = APIRouter(prefix="/client-metrics", tags=["client-metrics"])


class WebVitalEvent(BaseModel):
    metric: str = Field(min_length=1, max_length=16)
    value: float
    rating: str = Field(default="", max_length=16)


class WebVitalsBatch(BaseModel):
    path: str = Field(default="", max_length=200)
    events: list[WebVitalEvent] = Field(default_factory=list, max_length=12)


@router.post("")
def collect_web_vitals(payload: WebVitalsBatch, request: Request) -> dict[str, Any]:
    client_ip = request.client.host if request.client else "unknown"
    if not web_vitals.limiter.allow(client_ip):
        raise HTTPException(status_code=429, detail="Too many metric reports")
    accepted = 0
    for event in payload.events[:12]:
        if web_vitals.store.record(payload.path, event.metric, event.value, rating=event.rating):
            accepted += 1
    return {"ok": True, "accepted": accepted}
