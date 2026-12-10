from backend.app.qtb.stb.xhs_url import (
    extract_xhs_image_id,
    sanitize_image_url,
    xhs_ci_candidates,
    _XHS_CI_CATEGORY_PREFIXES,
)

TOKEN = "1040g2sg31abcdefghijklmn"


def test_sanitize_preserves_notes_pre_post():
    raw = (
        "https://sns-webpic-qc.xhscdn.com/20240101/abc123/"
        "notes_pre_post/1040g2sg31abcdefghijklmn!nc_n_webp_mw_1?sign=xxx"
    )
    out = sanitize_image_url(raw)
    assert out.startswith("https://ci.xiaohongshu.com/notes_pre_post/1040g2sg31abcdefghijklmn")
    assert "sign=xxx" not in out


def test_sanitize_supports_spectrum():
    raw = "https://sns-webpic-qc.xhscdn.com/20240101/abc123/spectrum/1040g2sg31abcdefghijklmn!nd_dft"
    out = sanitize_image_url(raw)
    assert out.startswith("https://ci.xiaohongshu.com/spectrum/1040g2sg31abcdefghijklmn")


def test_sanitize_supports_uhdr():
    raw = "https://sns-img-qc.xhscdn.com/20240101/abc/note_pre_post_uhdr/1040g2sg31abcdefghijklmn"
    out = sanitize_image_url(raw)
    assert out.startswith("https://ci.xiaohongshu.com/note_pre_post_uhdr/1040g2sg31abcdefghijklmn")


def test_candidates_for_bare_token():
    bare = f"https://ci.xiaohongshu.com/{TOKEN}?imageView2/0/q/100!/format/jpg"
    out = xhs_ci_candidates(bare)
    assert len(out) == len(_XHS_CI_CATEGORY_PREFIXES)
    for prefix in _XHS_CI_CATEGORY_PREFIXES:
        assert f"https://ci.xiaohongshu.com/{prefix}/{TOKEN}?imageView2/0/q/100!/format/jpg" in out


def test_candidates_bare_without_query():
    out = xhs_ci_candidates(f"https://ci.xiaohongshu.com/{TOKEN}")
    assert out == [
        f"https://ci.xiaohongshu.com/notes_pre_post/{TOKEN}",
        f"https://ci.xiaohongshu.com/spectrum/{TOKEN}",
        f"https://ci.xiaohongshu.com/note_pre_post_uhdr/{TOKEN}",
    ]


def test_candidates_non_bare_passthrough():
    url = f"https://ci.xiaohongshu.com/notes_pre_post/{TOKEN}"
    assert xhs_ci_candidates(url) == [url]


def test_extract_image_id_supports_spectrum():
    assert extract_xhs_image_id(f"https://ci.xiaohongshu.com/spectrum/{TOKEN}!nd_dft") == TOKEN
