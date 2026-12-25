from __future__ import annotations

from urllib.parse import unquote

import pytest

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


def test_list_stb_media_public_failure_falls_back_to_admin(monkeypatch):
    monkeypatch.setattr(sources, "stb_public_album", lambda *args, **kwargs: {})
    _patch_images(
        monkeypatch,
        [{"_id": "img-4", "name": "c.jpg", "url": "/i/c.jpg", "r2Url": "https://stbfile.wo58.cn/album/c.jpg"}],
    )

    result = sources.list_stb_media(album_id="album-1", access_token="bad-token")

    assert len(result["items"]) == 1
    assert result["items"][0]["url"] == "https://stbfile.wo58.cn/album/c.jpg"


def test_list_stb_media_both_paths_fail_raises(monkeypatch):
    def _boom(*args, **kwargs):
        raise RuntimeError("stb down")

    monkeypatch.setattr(sources, "stb_public_album", lambda *args, **kwargs: {})
    monkeypatch.setattr("backend.app.api.stb_admin._call", _boom)

    with pytest.raises(Exception) as exc:
        sources.list_stb_media(album_id="album-1", access_token="bad-token")
    assert "502" in str(exc.value) or "暂不可用" in str(exc.value)


def test_list_stb_media_public_total_without_images_falls_back(monkeypatch):
    monkeypatch.setattr(
        sources,
        "stb_public_album",
        lambda *args, **kwargs: {"total": 4132, "images": []},
    )
    _patch_images(
        monkeypatch,
        [{"_id": "img-5", "name": "d.jpg", "url": "/i/d.jpg", "r2Url": "https://stbfile.wo58.cn/album/d.jpg"}],
        total=4132,
    )

    result = sources.list_stb_media(album_id="album-1", access_token="ok-token")

    assert len(result["items"]) == 1
    assert result["total"] == 4132
    assert result["items"][0]["url"] == "https://stbfile.wo58.cn/album/d.jpg"


def test_list_stb_media_public_total_zero_empty_is_legit(monkeypatch):
    calls = {"admin": 0}

    monkeypatch.setattr(sources, "stb_public_album", lambda *args, **kwargs: {"total": 0, "images": []})

    def _admin(method, path, **kwargs):
        calls["admin"] += 1
        return {"total": 0, "images": []}

    monkeypatch.setattr("backend.app.api.stb_admin._call", _admin)

    result = sources.list_stb_media(album_id="album-1", access_token="ok-token")

    assert result["items"] == []
    assert result["total"] == 0
    assert calls["admin"] == 0


def test_list_stb_media_public_unmappable_items_falls_back(monkeypatch):
    monkeypatch.setattr(
        sources,
        "stb_public_album",
        lambda *args, **kwargs: {"total": 10, "images": [{"_id": "x", "status": "ok"}]},
    )
    _patch_images(
        monkeypatch,
        [{"_id": "img-6", "name": "e.jpg", "url": "/i/e.jpg", "r2Url": "https://stbfile.wo58.cn/album/e.jpg"}],
        total=10,
    )

    result = sources.list_stb_media(album_id="album-1", access_token="ok-token")

    assert len(result["items"]) == 1
    assert result["total"] == 10


def test_list_stb_media_public_path_backfills_origin_meta(monkeypatch):
    monkeypatch.setenv("SQ_PUBLIC_BASE", "https://xhs-down.wo58.cn")
    monkeypatch.setenv("STB_PUBLIC_BASE", "https://stb.wo58.cn")
    public_images = [
        {
            "_id": "b2-img-1",
            "name": "xhs-import-4a2f6d222e6d6d66543c623831597fea.webp",
            "url": "https://b2.gcore.dhso.top/file/xhs-stb/xhs/xhs-import-4a2f6d222e6d6d66543c623831597fea.webp",
            "thumb": "https://b2.gcore.dhso.top/file/xhs-stb/thumbnails/thumb_1.jpg",
            "width": 640,
            "height": 1138,
            "mediaType": "image",
        }
    ]
    monkeypatch.setattr(sources, "stb_public_album", lambda *a, **k: {"total": 1, "images": public_images})

    calls = []

    def _call(method, path, **kwargs):
        calls.append((method, path, kwargs.get("json")))
        assert path == "/api/admin/images/origin-meta"
        return {
            "items": {
                "b2-img-1": {
                    "originUrl": "https://stbfile.wo58.cn/xhs/xhs-asset-u3-e1641d01220242e2aa36ca692fba3fd4.webp",
                    "sourceImageId": "1040g3k83202hbvoq2iog5p0dad1aafmmev9075g",
                    "sourcePageUrl": "https://www.xiaohongshu.com/explore/981",
                    "platform": "xhs",
                }
            }
        }

    monkeypatch.setattr("backend.app.api.stb_admin._call", _call)

    def _fake_enrich(items, api_base):
        for item in items:
            if str(item.get("origin_url") or "").startswith("https://stbfile.wo58.cn/xhs/"):
                item["original_url"] = (
                    f"{api_base}/api/media/xhs-original?token=1040g3k83202hbvoq2iog5p0dad1aafmmev9075g&fmt=jpg&v=2"
                )

    monkeypatch.setattr(sources, "_enrich_xhs_original_urls", _fake_enrich)

    result = sources.list_stb_media(album_id="album-1", access_token="ok-token")

    item = result["items"][0]
    assert calls == [("POST", "/api/admin/images/origin-meta", {"ids": ["b2-img-1"]})]
    assert item["origin_url"] == "https://stbfile.wo58.cn/xhs/xhs-asset-u3-e1641d01220242e2aa36ca692fba3fd4.webp"
    assert item["source_image_id"] == "1040g3k83202hbvoq2iog5p0dad1aafmmev9075g"
    assert item["source_page_url"] == "https://www.xiaohongshu.com/explore/981"
    assert item["original_url"] == (
        "https://xhs-down.wo58.cn/api/media/xhs-original"
        "?token=1040g3k83202hbvoq2iog5p0dad1aafmmev9075g&fmt=jpg&v=2"
    )


def test_list_stb_media_origin_meta_failure_keeps_items(monkeypatch):
    monkeypatch.setenv("SQ_PUBLIC_BASE", "https://xhs-down.wo58.cn")
    monkeypatch.setenv("STB_PUBLIC_BASE", "https://stb.wo58.cn")
    public_images = [
        {
            "_id": "b2-img-2",
            "name": "x.webp",
            "url": "https://b2.gcore.dhso.top/file/xhs-stb/xhs/xhs-import-aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa.webp",
            "thumb": "https://b2.gcore.dhso.top/file/xhs-stb/thumbnails/thumb_2.jpg",
            "mediaType": "image",
        }
    ]
    monkeypatch.setattr(sources, "stb_public_album", lambda *a, **k: {"total": 1, "images": public_images})

    def _boom(*args, **kwargs):
        raise RuntimeError("stb admin down")

    monkeypatch.setattr("backend.app.api.stb_admin._call", _boom)
    monkeypatch.setattr(sources, "_enrich_xhs_original_urls", lambda items, api_base: None)

    result = sources.list_stb_media(album_id="album-1", access_token="ok-token")

    assert len(result["items"]) == 1
    assert result["items"][0]["origin_url"] == ""
