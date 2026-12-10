import io

from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

from backend.app.qtb.stb.routers import display


def _app():
    app = FastAPI()
    app.include_router(display.router, prefix="/api")
    return TestClient(app)


def test_display_requires_url():
    client = _app()
    r = client.get("/api/images/display")
    assert r.status_code == 400


def test_display_gif_redirects(monkeypatch):
    monkeypatch.setattr(display, "_get_thumb_settings", lambda: {"enabled": True})
    client = _app()
    r = client.get("/api/images/display", params={"url": "https://x.wo58.cn/a.gif"}, follow_redirects=False)
    assert r.status_code == 302
    assert r.headers["location"] == "https://x.wo58.cn/a.gif"


def test_display_disabled_redirects(monkeypatch):
    monkeypatch.setattr(display, "_get_thumb_settings", lambda: {"enabled": False})
    client = _app()
    r = client.get(
        "/api/images/display",
        params={"url": "https://x.wo58.cn/a.png"},
        follow_redirects=False,
    )
    assert r.status_code == 302


def test_display_builds_webp(monkeypatch, tmp_path):
    monkeypatch.setenv("QTB_UPLOADS_ROOT", str(tmp_path))
    monkeypatch.setattr(display, "_get_thumb_settings", lambda: {"enabled": True, "listWidth": 100, "quality": 70})

    buf = io.BytesIO()
    Image.new("RGB", (300, 200), (120, 30, 200)).save(buf, format="PNG")
    png = buf.getvalue()

    monkeypatch.setattr(display, "_read_source", lambda raw: png)

    client = _app()
    r = client.get("/api/images/display", params={"url": "https://x.wo58.cn/pic.png", "w": "100", "q": "70"})
    assert r.status_code == 200
    assert r.headers["content-type"] == "image/webp"
    out = Image.open(io.BytesIO(r.content))
    assert out.width == 100

    r2 = client.get("/api/images/display", params={"url": "https://x.wo58.cn/pic.png", "w": "100", "q": "70"})
    assert r2.status_code == 200
    assert r2.headers.get("x-display-cache") == "hit"
