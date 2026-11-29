from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from backend.app.services import matrix as matrix_service
from backend.app.services import unified_publish as up_service


class _FakeDb:
    def __init__(self):
        self.rows = []
        self.committed = 0

    def add(self, row):
        self.rows.append(row)

    def commit(self):
        self.committed += 1

    def flush(self):
        if self.rows and getattr(self.rows[-1], "id", None) is None:
            self.rows[-1].id = len(self.rows)

    def refresh(self, row):
        if getattr(row, "id", None) is None:
            row.id = len(self.rows)

    def rollback(self):
        pass

    def execute(self, *_args, **_kwargs):
        return SimpleNamespace(all=lambda: [])

    def scalars(self, *_args, **_kwargs):
        return SimpleNamespace(all=lambda: [])

    def get(self, *_args, **_kwargs):
        return None

    def delete(self, row):
        if row in self.rows:
            self.rows.remove(row)


def test_platform_choices_exclude_kuaishou():
    assert "kuaishou" not in matrix_service.PLATFORM_CHOICES
    assert "wechat" in matrix_service.PLATFORM_CHOICES
    assert "xhs" in matrix_service.PLATFORM_CHOICES
    assert "weibo" in matrix_service.PLATFORM_CHOICES
    assert "douyin" in matrix_service.PLATFORM_CHOICES


def test_unified_adapters_exclude_kuaishou():
    assert "kuaishou" not in up_service.ADAPTERS
    assert set(up_service.ADAPTERS) == {"wechat", "xhs", "weibo", "douyin"}
    caps = {item["platform"] for item in up_service.list_capabilities()}
    assert caps == {"wechat", "xhs", "weibo", "douyin"}


def test_create_account_and_serialize():
    db = _FakeDb()
    row = matrix_service.create_account(
        db,
        {
            "platform": "xhs",
            "name": "测试号",
            "bio": "bio",
            "sort_order": 3,
            "enabled": True,
        },
    )
    assert row.id is not None
    payload = matrix_service.serialize_account(row)
    assert payload["platform"] == "xhs"
    assert payload["name"] == "测试号"
    assert payload["enabled"] is True


def test_record_event_rejects_unknown_type():
    db = _FakeDb()
    matrix_service.record_event(db, event_type="hack")
    assert db.committed == 0
    matrix_service.record_event(db, event_type="page_view", visitor_key="abc")
    assert db.committed == 1


def test_create_job_requires_targets_and_valid_platform():
    user = SimpleNamespace(id=1)
    try:
        up_service.create_job(_FakeDb(), user, {"title": "t", "targets": []})
        raise AssertionError("empty targets should fail")
    except ValueError as exc:
        assert "至少" in str(exc)

    # douyin unavailable unless sau present; wechat always available
    db = _FakeDb()
    job = up_service.create_job(
        db,
        user,
        {
            "title": "hello",
            "targets": [{"platform": "wechat", "account_id": "2"}],
        },
    )
    assert job.status == "running"
    assert any(getattr(r, "platform", None) == "wechat" for r in db.rows)


def test_text_to_markdown_strips_tags():
    html = "<p>Hello <b>World</b></p><br/>Next"
    md = up_service._text_to_markdown(html)
    assert "Hello" in md
    assert "<b>" not in md
    assert "Next" in md


def test_markdown_to_html_and_image_extract():
    html = up_service._markdown_to_html("第一段\n\n第二段")
    assert html.startswith("<p>")
    assert "第一段" in html
    assert up_service._markdown_to_html("") == ""
    src = '<p><img src="https://example.com/a.jpg" /></p><img src="/local/b.png">'
    urls = up_service._extract_image_urls(src)
    assert urls == ["https://example.com/a.jpg", "/local/b.png"]


def test_publish_wechat_requires_image():
    job = SimpleNamespace(id=1, user_id=1, title="t", body_markdown="只有文字", body_html="", media_urls=[])
    target = SimpleNamespace(account_ref="2")
    db = _FakeDb()

    class _Db(_FakeDb):
        def get(self, model, pk):
            if model is up_service.WechatAccount or getattr(model, "__name__", "") == "WechatAccount":
                return SimpleNamespace(id=2, name="号")
            if model is up_service.User or getattr(model, "__name__", "") == "User":
                return SimpleNamespace(id=1, role="admin")
            return None

    try:
        up_service._publish_wechat(_Db(), job, target)
        raise AssertionError("should require image")
    except RuntimeError as exc:
        assert "图片" in str(exc)


def test_detect_platform_from_url():
    assert matrix_service.detect_platform_from_url("https://mp.weixin.qq.com/s/abc") == "wechat"
    assert matrix_service.detect_platform_from_url("https://www.xiaohongshu.com/user/profile/1") == "xhs"
    assert matrix_service.detect_platform_from_url("https://www.douyin.com/user/xyz") == "douyin"
    assert matrix_service.detect_platform_from_url("https://example.com/home") == "other"


def test_parse_home_page_meta():
    html = """
    <html><head>
      <title>默认标题</title>
      <meta property="og:title" content="抓取标题" />
      <meta property="og:description" content="简介内容" />
      <meta property="og:image" content="https://cdn.example.com/a.png" />
      <meta property="og:url" content="https://mp.weixin.qq.com/s/xyz" />
    </head><body></body></html>
    """
    meta = matrix_service.parse_home_page(html, "https://example.com")
    assert meta["name"] == "抓取标题"
    assert meta["bio"] == "简介内容"
    assert meta["avatar_url"] == "https://cdn.example.com/a.png"
    assert meta["home_url"] == "https://mp.weixin.qq.com/s/xyz"


def test_extract_sources_creates_idempotent():
    class ExtractDb(_FakeDb):
        def __init__(self):
            super().__init__()
            self._existing_matrix = []

        def scalars(self, *_a, **_k):
            rows = list(self._existing_matrix)

            class _R:
                def all(self):
                    return rows

            return _R()

        def scalar(self, stmt, *_a, **_k):
            # exists check for platform+external_id
            for row in self._existing_matrix:
                if getattr(row, "platform", None) == "wechat" and getattr(row, "external_id", None) == "11":
                    return row
            return None

        def get(self, model, pk):
            return None

    db = ExtractDb()
    original = matrix_service.list_sources
    matrix_service.list_sources = lambda _db: [
        {
            "key": "wechat:11",
            "source_type": "wechat_account",
            "platform": "wechat",
            "external_id": "11",
            "name": "示例公众号",
            "bio": "",
            "avatar_url": "",
            "home_url": "",
            "qr_url": "",
            "exists": False,
            "ref": {"wechat_account_id": 11},
        },
        {
            "key": "mini:wxabc",
            "source_type": "env_mini",
            "platform": "mini",
            "external_id": "wxabc",
            "name": "小程序",
            "bio": "",
            "avatar_url": "",
            "home_url": "",
            "qr_url": "",
            "exists": False,
            "ref": {"app_id": "wxabc"},
        },
    ]
    try:
        result = matrix_service.extract_sources(db, ["wechat:11", "wechat:11", "mini:wxabc", "missing:1"])
        assert len(result["created"]) == 2
        assert result["missing"] == ["missing:1"]
        created_platforms = {c["platform"] for c in result["created"]}
        assert created_platforms == {"wechat", "mini"}
        # simulate already imported
        db._existing_matrix = [r for r in db.rows if getattr(r, "platform", None) == "wechat"]
        result2 = matrix_service.extract_sources(db, ["wechat:11"])
        assert result2["created"] == []
        assert "wechat:11" in result2["skipped"]
    finally:
        matrix_service.list_sources = original


def test_resolve_native_account_id_prefers_matrix_external():
    class ResolveDb(_FakeDb):
        def __init__(self):
            super().__init__()
            self.matrix = SimpleNamespace(id=9, platform="wechat", external_id="11")
            self.wechat = SimpleNamespace(id=11, app_id="wxabc")

        def get(self, model, pk):
            name = getattr(model, "__name__", "")
            if name == "MatrixAccount" or model is getattr(up_service, "MatrixAccount", None):
                if int(pk) == 9:
                    return self.matrix
            if name == "WechatAccount" or model is getattr(up_service, "WechatAccount", None):
                if int(pk) == 11:
                    return self.wechat
            return None

        def scalar(self, *_a, **_k):
            return self.wechat

    assert up_service.resolve_native_account_id(ResolveDb(), "wechat", "9") == 11
    assert up_service.resolve_native_account_id(ResolveDb(), "wechat", "11") == 11


def test_media_sources_merges_html_images():
    job = SimpleNamespace(
        media_urls=["https://cdn.example.com/a.jpg"],
        body_html='<p><img src="https://cdn.example.com/b.jpg" /><img src="https://cdn.example.com/a.jpg" /></p>',
    )
    sources = up_service._media_sources(job)
    assert sources == ["https://cdn.example.com/a.jpg", "https://cdn.example.com/b.jpg"]


def test_materialize_media_local_and_skip_remote_failure(tmp_path, monkeypatch):
    local = tmp_path / "pic.jpg"
    local.write_bytes(b"\xff\xd8\xff\xe0" + b"0" * 200)

    def fake_download(url, **kwargs):
        return None

    monkeypatch.setattr(
        "backend.app.services.asset_downloader.download_asset_to_local",
        fake_download,
    )
    pairs = up_service._materialize_media(
        [str(local), "https://cdn.example.com/missing.jpg", ""],
        user_id=1,
    )
    assert len(pairs) == 1
    assert pairs[0][0] == str(local)
    assert Path(pairs[0][1]).exists()


def test_create_job_merges_body_html_images():
    db = _FakeDb()
    user = SimpleNamespace(id=1)
    job = up_service.create_job(
        db,
        user,
        {
            "title": "hello",
            "body_html": '<img src="https://cdn.example.com/x.png" />',
            "media_urls": [],
            "targets": [{"platform": "wechat", "account_id": "2"}],
        },
    )
    assert "https://cdn.example.com/x.png" in (job.media_urls or [])


def test_ensure_image_upload_name_normalizes_ext(tmp_path):
    p = tmp_path / "blob"
    p.write_bytes(b"\xff\xd8\xff\xe0" + b"0" * 100)
    name = up_service._ensure_image_upload_name(str(p), 3)
    assert name.endswith(".jpg")
    assert "blob" in name or "unified" in name
