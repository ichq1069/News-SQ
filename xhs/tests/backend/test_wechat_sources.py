from __future__ import annotations

from urllib.parse import unquote

from backend.app.services.wechat import sources


def _patch_images(monkeypatch, images, total=None):
    monkeypatch.setattr(
        "backend.app.api.stb_admin._call",
        lambda method, path, **kwargs: {
            "total": total if total is not None else len(images),
            "images": images,
        },
    )


def test_list_stb_media_prefers_r2_and_public_base(monkeypatch):
    monkeypatch.setenv("STB_PUBLIC_BASE", "https://stb.wo58.cn/")
    _patch_images(
        monkeypatch,
        [
            {
                "_id": "img-1",
                "name": "a.jpg",
                "url": "/i/a.jpg",
                "thumb": "/t/a.jpg",
                "r2Url": "https://stbfile.wo58.cn/album/a.jpg",
            }
        ],
    )

    result = sources.list_stb_media(album_id="album-1")

    item = result["items"][0]
    assert item["url"] == "https://stbfile.wo58.cn/album/a.jpg"
    assert item["raw_url"] == "https://stbfile.wo58.cn/album/a.jpg"
    assert "https://stb.wo58.cn/t/a.jpg" in unquote(item["thumb"])
    assert "127.0.0.1" not in item["url"]
    assert "127.0.0.1" not in item["thumb"]


def test_list_stb_media_resolves_relative_urls_via_public_base(monkeypatch):
    monkeypatch.setenv("STB_PUBLIC_BASE", "https://stb.wo58.cn")
    _patch_images(monkeypatch, [{"_id": "img-2", "name": "b.jpg", "url": "/i/b.jpg", "thumb": ""}])

    item = sources.list_stb_media()["items"][0]

    assert item["raw_url"] == "https://stb.wo58.cn/i/b.jpg"
    assert "https://stb.wo58.cn/i/b.jpg" in unquote(item["url"])
    assert item["thumb"] == item["url"]
    assert "127.0.0.1" not in item["url"]
    assert "localhost" not in item["url"]


def test_list_stb_media_skips_items_without_url(monkeypatch):
    _patch_images(monkeypatch, [{"_id": "img-3", "name": "empty.jpg", "url": "", "thumb": "/t/x.jpg"}])

    assert sources.list_stb_media()["items"] == []
