from backend.app.api.notes import _is_avatar_url, _recover_xhs_cdn_url


def test_avatar_url_by_host():
    assert _is_avatar_url("https://sns-avatar-qc.xhscdn.com/avatar/66ad149f.jpg?imageView2/2/w/80")
    assert _is_avatar_url("https://sns-avatar-qc.xhscdn.com/a/b.jpg")


def test_avatar_url_by_path():
    assert _is_avatar_url("https://sns-webpic-qc.xhscdn.com/2024/abc/avatar/xyz.jpg")


def test_non_avatar_urls():
    assert not _is_avatar_url("https://sns-webpic-qc.xhscdn.com/2024/abc/notes_pre_post/1040g.jpg")
    assert not _is_avatar_url("https://ci.xiaohongshu.com/spectrum/1040g")
    assert not _is_avatar_url("")
    assert not _is_avatar_url("not a url")


def test_recover_webpic_to_sns_img():
    raw = "https://sns-webpic-qc.xhscdn.com/202610140906/2231ed/spectrum/1040g2sg!nd_dft"
    out = _recover_xhs_cdn_url(raw)
    assert out == "https://sns-img-qc.xhscdn.com/spectrum/1040g2sg!nd_dft"


def test_recover_leaves_avatar_and_other_urls():
    avatar = "https://sns-avatar-qc.xhscdn.com/avatar/66ad149f.jpg"
    assert _recover_xhs_cdn_url(avatar) == avatar
    other = "https://example.com/a.jpg"
    assert _recover_xhs_cdn_url(other) == other
    assert _recover_xhs_cdn_url("") == ""
