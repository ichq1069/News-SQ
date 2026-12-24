from backend.app.services.url_clean import (
    clean_media_url,
    extract_xhs_token,
    xhs_ci_fallback_urls,
)


def test_extract_from_webpic_signed_url():
    url = (
        "https://sns-webpic-qc.xhscdn.com/20251210/abc123def456/"
        "1040g2sg31abcdefghijklmn!nc_n_webp_mw_1"
    )
    assert extract_xhs_token(url) == "1040g2sg31abcdefghijklmn"


def test_extract_from_public_sns_img_url():
    url = "https://sns-img-qc.xhscdn.com/1040g2sg31abcdefghijklmn"
    assert extract_xhs_token(url) == "1040g2sg31abcdefghijklmn"


def test_extract_from_ci_domain_url():
    url = "https://ci.xiaohongshu.com/notes_pre_post/1040g2sg31abcdefghijklmn"
    assert extract_xhs_token(url) == "1040g2sg31abcdefghijklmn"


def test_extract_returns_empty_for_r2_and_foreign_hosts():
    assert extract_xhs_token("https://stbfile.com/abc/xhs-asset-u3-abc.webp") == ""
    assert extract_xhs_token("https://example.com/abc.png") == ""
    assert extract_xhs_token("") == ""


def test_clean_keeps_notes_pre_post_category():
    url = (
        "https://sns-webpic-qc.xhscdn.com/202612091947/"
        "3a202a75e4b12d987761d58b3b6d1cbe/notes_pre_post/"
        "1040g3k83272dmpt6ma7g5p6j9omamrafvfkq9mg!nc_n_webp_mw_1"
    )
    cleaned = clean_media_url(url)
    assert cleaned == (
        "https://ci.xiaohongshu.com/notes_pre_post/"
        "1040g3k83272dmpt6ma7g5p6j9omamrafvfkq9mg"
        "?imageView2/0/q/100!/format/jpg"
    )


def test_clean_keeps_spectrum_category():
    url = (
        "https://sns-webpic-qc.xhscdn.com/202612091947/"
        "3a202a75e4b12d987761d58b3b6d1cbe/spectrum/"
        "1040g0k03276geqmamg0g5qk6s5m4u500igmjh90!nc_n_webp_mw_1"
    )
    cleaned = clean_media_url(url)
    assert cleaned == (
        "https://ci.xiaohongshu.com/spectrum/"
        "1040g0k03276geqmamg0g5qk6s5m4u500igmjh90"
        "?imageView2/0/q/100!/format/jpg"
    )


def test_clean_bare_token_without_category():
    url = (
        "https://sns-webpic-qc.xhscdn.com/202612091947/"
        "3a202a75e4b12d987761d58b3b6d1cbe/"
        "1040g2sg31abcdefghijklmn!nc_n_webp_mw_1"
    )
    cleaned = clean_media_url(url)
    assert cleaned == (
        "https://ci.xiaohongshu.com/1040g2sg31abcdefghijklmn"
        "?imageView2/0/q/100!/format/jpg"
    )


def test_fallback_urls_for_bare_ci_token():
    url = (
        "https://ci.xiaohongshu.com/1040g3k0328jlifv22i005qdftipcr29i3nqgoo8"
        "?imageView2/0/q/100!/format/jpg"
    )
    candidates = xhs_ci_fallback_urls(url)
    assert len(candidates) == 3
    assert all("1040g3k0328jlifv22i005qdftipcr29i3nqgoo8" in c for c in candidates)
    assert candidates[0].startswith(
        "https://ci.xiaohongshu.com/notes_pre_post/"
    )
    assert candidates[1].startswith("https://ci.xiaohongshu.com/spectrum/")
    assert candidates[2].startswith(
        "https://ci.xiaohongshu.com/note_pre_post_uhdr/"
    )


def test_fallback_urls_passthrough_non_bare():
    url = (
        "https://ci.xiaohongshu.com/notes_pre_post/"
        "1040g2sg31abcdefghijklmn?imageView2/0/q/100!/format/jpg"
    )
    assert xhs_ci_fallback_urls(url) == [url]
    assert xhs_ci_fallback_urls("https://example.com/a.jpg") == [
        "https://example.com/a.jpg"
    ]


def test_clean_real_notes_pre_post_and_spectrum_links_unchanged():
    notes = (
        "https://ci.xiaohongshu.com/notes_pre_post/"
        "1040g3k83272dmpt6ma7g5p6j9omamrafvfkq9mg"
        "?imageView2/0/q/100!/format/jpg"
    )
    spectrum = (
        "https://ci.xiaohongshu.com/spectrum/"
        "1040g0k03276geqmamg0g5qk6s5m4u500igmjh90"
        "?imageView2/0/q/100!/format/jpg"
    )
    assert clean_media_url(notes) == notes
    assert clean_media_url(spectrum) == spectrum
    assert xhs_ci_fallback_urls(notes) == [notes]
    assert xhs_ci_fallback_urls(spectrum) == [spectrum]


def test_clean_spectrum_signed_url_builds_spectrum_path():
    url = (
        "https://sns-webpic-qc.xhscdn.com/202612091947/"
        "3a202a75e4b12d987761d58b3b6d1cbe/spectrum/"
        "1040g0k03276geqmamg0g5qk6s5m4u500igmjh90!nc_n_webp_mw_1"
    )
    assert clean_media_url(url) == (
        "https://ci.xiaohongshu.com/spectrum/"
        "1040g0k03276geqmamg0g5qk6s5m4u500igmjh90"
        "?imageView2/0/q/100!/format/jpg"
    )
