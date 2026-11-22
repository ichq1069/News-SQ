from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.app.api.quick_save import (  # noqa: E402
    _detect_platform,
    _extract_links,
    _wx_is_content_image,
    _wx_parse_article,
    _wx_sn,
)


def test_detect_platform_weixin():
    assert _detect_platform("https://mp.weixin.qq.com/s/FIe-6bOI0AiU4LV5C5u6hA") == "wx"
    assert _detect_platform("https://mp.weixin.qq.com/s/abc?nwr_flag=1") == "wx"


def test_extract_links_includes_weixin():
    text = "看下这篇 https://mp.weixin.qq.com/s/FIe-6bOI0AiU4LV5C5u6hA 很好"
    links = _extract_links(text)
    assert links
    assert links[0].startswith("https://mp.weixin.qq.com/s/")


def test_wx_sn():
    assert _wx_sn("https://mp.weixin.qq.com/s/FIe-6bOI0AiU4LV5C5u6hA?nwr_flag=1") == "FIe-6bOI0AiU4LV5C5u6hA"
    assert _wx_sn("https://mp.weixin.qq.com/s/abc123XYZ") == "abc123XYZ"


def test_wx_content_image_filter():
    assert _wx_is_content_image(
        "https://mmbiz.qpic.cn/mmbiz_jpg/5y9df0ZjmWoHlXGn2GA9iclOQPUZicTPwWaZQNO8ib8JFODHFBRW6eq8K8ia0y779hfhQBmLnMiaJdHxOtpzzIAiaZ91StEUYTU5fMib4frT15Pa78/0?wx_fmt=jpeg"
    )
    assert not _wx_is_content_image("https://mmbiz.qpic.cn/mmbiz/a5icZrUmbV8p5jb6RZ8aYfjfS2AVle8URwBt8QIu6XbGewB9wiaWYWkPwq4R7pfdsFibuLkic16UcxDSNYtB8HnC1Q/0")
    assert not _wx_is_content_image("https://res.wx.qq.com/mmbizappmsg/zh_CN/images/pic/pic_blank.gif")


def test_wx_parse_picture_album_article():
    html = """
    <meta property="og:title" content="偶遇双胞胎体育生，怎么办？" />
    <meta property="og:article:author" content="仙男日记" />
    <meta property="og:image" content="http://mmbiz.qpic.cn/sz_mmbiz_jpg/5y9df0ZjmWoNztMWAcCnPot2M05qEV70NbWvNV5dzDHQV2osyCiaqA237fj0icyia6UBBIBtibD9MibdJelYturRYS1ia4UZdkHzpmOkHyIo7plmo/0?wx_fmt=jpeg" />
    <script>
      nick_name: '仙男日记',
      title: '偶遇双胞胎体育生，怎么办？',
      content_noencode: '',
      create_time: '2026-11-22 08:00',
      picture_page_info_list: [
        { cdn_url: 'https://mmbiz.qpic.cn/mmbiz_jpg/5y9df0ZjmWoHlXGn2GA9iclOQPUZicTPwWaZQNO8ib8JFODHFBRW6eq8K8ia0y779hfhQBmLnMiaJdHxOtpzzIAiaZ91StEUYTU5fMib4frT15Pa78/0?wx_fmt=jpeg' },
        { cdn_url: 'http://mmbiz.qpic.cn/sz_mmbiz_jpg/5y9df0ZjmWqQYmX0rAPgoYfHZkZbw4P6cIT3NgsYPr9NLBZUn4t3U3ZWPNNHq6dNiaicVM3kDMX9ejlFG8JOdgjsldtEhED7YW9eB3lh6icwa4/0?wx_fmt=jpeg' },
      ],
    };
    </script>
    """
    parsed = _wx_parse_article(html, "https://mp.weixin.qq.com/s/FIe-6bOI0AiU4LV5C5u6hA")
    assert parsed["note_id"] == "FIe-6bOI0AiU4LV5C5u6hA"
    assert parsed["title"] == "偶遇双胞胎体育生，怎么办？"
    assert parsed["author_name"] == "仙男日记"
    assert parsed["create_time"] == "2026-11-22 08:00"
    assert len(parsed["image_urls"]) >= 3
    assert any("mmbiz_jpg" in u for u in parsed["image_urls"])


def test_wx_parse_classic_js_content():
    html = """
    <meta property="og:title" content="标题A" />
    <meta property="og:article:author" content="作者B" />
    <div id="js_content"><p>正文一段足够长的内容用于测试。</p>
    <img data-src="https://mmbiz.qpic.cn/mmbiz_jpg/ABCDEFGH/0?wx_fmt=jpeg" />
    </div>
    """
    parsed = _wx_parse_article(html, "https://mp.weixin.qq.com/s/NotClassicId01")
    assert parsed["title"] == "标题A"
    assert parsed["author_name"] == "作者B"
    assert "正文一段足够长的内容" in parsed["content"]
    assert any("ABCDEFGH" in u for u in parsed["image_urls"])
