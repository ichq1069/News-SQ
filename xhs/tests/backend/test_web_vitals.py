from __future__ import annotations

import math

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.app.api import client_metrics
from backend.app.services import web_vitals


def test_normalize_path_groups_dynamic_segments():
    assert web_vitals.normalize_path("/login") == "/login"
    assert web_vitals.normalize_path("/wechat/archive/GZ12345") == "/wechat/archive/GZ12345"
    assert web_vitals.normalize_path("/album/12345/abcdef0123456789") == "/album/:id/:id"
    assert web_vitals.normalize_path("orders/42?tab=1#top") == "/orders/:id"
    assert web_vitals.normalize_path("") == "/"


def test_web_vitals_store_records_and_aggregates():
    store = web_vitals.WebVitalsStore()
    assert store.record("/login", "fcp", 1200, now=100.0) is True
    assert store.record("/login", "fcp", 800, now=101.0) is True
    assert store.record("/login", "fcp", 400, now=102.0) is True
    assert store.record("/login", "bad-metric", 1, now=102.0) is False
    assert store.record("/login", "fcp", -1, now=102.0) is False
    assert store.record("/login", "fcp", math.nan, now=102.0) is False

    snap = store.snapshot(now=110.0)
    assert snap["total_samples"] == 3
    row = snap["metrics"][0]
    assert row["path"] == "/login" and row["metric"] == "fcp"
    assert row["count"] == 3
    assert row["p50"] == 800.0
    assert row["p95"] == 1200.0

    # 超过窗口的样本会被清理
    assert store.snapshot(now=100.0 + 25 * 3600)["total_samples"] == 0


def test_sliding_window_limiter():
    limiter = web_vitals.SlidingWindowLimiter(limit=2, window_seconds=10)
    assert limiter.allow("ip-1", now=100.0) is True
    assert limiter.allow("ip-1", now=101.0) is True
    assert limiter.allow("ip-1", now=102.0) is False
    assert limiter.allow("ip-2", now=102.0) is True
    assert limiter.allow("ip-1", now=111.1) is True


def test_client_metrics_endpoint_collects_allowlisted_events(monkeypatch):
    monkeypatch.setattr(web_vitals, "store", web_vitals.WebVitalsStore())
    monkeypatch.setattr(web_vitals, "limiter", web_vitals.SlidingWindowLimiter(limit=10, window_seconds=60))
    app = FastAPI()
    app.include_router(client_metrics.router, prefix="/api")
    client = TestClient(app)

    response = client.post(
        "/api/client-metrics",
        json={
            "path": "/login",
            "events": [
                {"metric": "fcp", "value": 1234.5, "rating": "good"},
                {"metric": "cls", "value": 0.02},
                {"metric": "ignored", "value": 1},
            ],
        },
    )
    assert response.status_code == 200
    assert response.json() == {"ok": True, "accepted": 2}
    snapshot = web_vitals.store.snapshot()
    assert snapshot["total_samples"] == 2
    metrics = {(row["path"], row["metric"]) for row in snapshot["metrics"]}
    assert metrics == {("/login", "fcp"), ("/login", "cls")}


def test_client_metrics_endpoint_rate_limits(monkeypatch):
    monkeypatch.setattr(web_vitals, "store", web_vitals.WebVitalsStore())
    monkeypatch.setattr(web_vitals, "limiter", web_vitals.SlidingWindowLimiter(limit=1, window_seconds=60))
    app = FastAPI()
    app.include_router(client_metrics.router, prefix="/api")
    client = TestClient(app)
    payload = {"path": "/login", "events": [{"metric": "fcp", "value": 100}]}
    assert client.post("/api/client-metrics", json=payload).status_code == 200
    assert client.post("/api/client-metrics", json=payload).status_code == 429
