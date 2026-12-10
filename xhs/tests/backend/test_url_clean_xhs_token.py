import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))

from app.services.url_clean import extract_xhs_token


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