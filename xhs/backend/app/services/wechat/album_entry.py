from __future__ import annotations

import html
import json
import secrets
from typing import Optional
from urllib.parse import quote

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.time import shanghai_now
from backend.app.models import WechatAccount, WechatAlbumBinding, WechatAlbumLink
from backend.app.services.wechat import album_clients
from backend.app.services.wechat import album_links as links

WECHAT_UA_MARKERS = ("micromessenger", "wxwork")
VIEWER_COOKIE = "wx_album_viewer"
ACCESS_COOKIE = "wx_album_access"


def is_wechat_ua(user_agent: str) -> bool:
    value = (user_agent or "").lower()
    return any(marker in value for marker in WECHAT_UA_MARKERS)


def viewer_cookie_hash(cookie_value: str) -> str:
    return links.hmac_hex(cookie_value, "viewer")


def new_viewer_cookie() -> str:
    return secrets.token_urlsafe(24)


def _shell(title: str, body: str, *, status: int = 200, extra_head: str = "") -> tuple[str, int]:
    document = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover" />
<meta name="robots" content="noindex,nofollow" />
<title>{html.escape(title)}</title>
<style>
:root {{ color-scheme: light dark; }}
* {{ box-sizing: border-box; }}
body {{ margin: 0; min-height: 100vh; display: flex; align-items: center; justify-content: center; padding: 24px; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif; background: #f5f6f8; color: #1f2329; }}
.card {{ width: min(100%, 420px); background: #fff; border-radius: 18px; padding: 28px 24px; box-shadow: 0 12px 40px rgba(15, 23, 42, .08); }}
h1 {{ margin: 0 0 12px; font-size: 20px; line-height: 1.4; }}
p {{ margin: 0 0 12px; color: #4b5563; font-size: 14px; line-height: 1.7; }}
.muted {{ color: #8a919f; font-size: 12px; }}
button, .button {{ display: block; width: 100%; border: 0; border-radius: 12px; padding: 13px 16px; font-size: 15px; font-weight: 600; background: #1677ff; color: #fff; text-align: center; text-decoration: none; cursor: pointer; }}
button:disabled {{ opacity: .6; }}
input {{ width: 100%; border: 1px solid #d9dde5; border-radius: 12px; padding: 13px 14px; font-size: 20px; letter-spacing: .35em; text-align: center; margin: 4px 0 14px; background: transparent; color: inherit; }}
.tip {{ border-radius: 12px; background: #f3f6fb; padding: 12px 14px; margin: 0 0 18px; font-size: 13px; color: #4b5563; line-height: 1.7; }}
.error {{ color: #d92d20; font-size: 13px; min-height: 20px; margin-bottom: 10px; }}
.qr-wrap {{ text-align: center; margin: 0 0 18px; }}
.qr {{ display: block; width: 200px; height: 200px; margin: 0 auto 10px; border-radius: 12px; background: #fff; }}
.qr-hint {{ margin: 0; color: #4b5563; font-size: 13px; line-height: 1.7; }}
.steps {{ margin: 0 0 18px; padding-left: 20px; color: #4b5563; font-size: 14px; line-height: 1.9; }}
@media (prefers-color-scheme: dark) {{ body {{ background: #111318; color: #f3f4f6; }} .card {{ background: #1b1e25; }} p, .steps {{ color: #b8bdc7; }} .tip {{ background: #232833; color: #c3c8d1; }} }}
</style>
{extra_head}
</head>
<body><main class="card">{body}</main></body>
</html>"""
    return document, status


def error_page(title: str, message: str, *, status: int = 410) -> tuple[str, int]:
    body = f"<h1>{html.escape(title)}</h1><p>{html.escape(message)}</p>"
    return _shell(title, body, status=status)


def _mini_entry_block(mini_url: str, qr_url: str, label: str) -> str:
    parts = []
    if qr_url:
        parts.append(
            '<div class="qr-wrap">'
            f'<img class="qr" src="{html.escape(qr_url, quote=True)}" '
            'alt="小程序解锁二维码" width="200" height="200" '
            'onerror="this.parentNode.style.display=\'none\'" />'
            '<p class="qr-hint">手机微信扫码，观看激励视频后返回本页自动进入相册</p>'
            '</div>'
        )
    if mini_url:
        parts.append(
            f'<a class="button" href="{html.escape(mini_url, quote=True)}" '
            f'style="margin-bottom:16px;background:#07c160">{html.escape(label)}</a>'
        )
    return "".join(parts)


def guide_page(target_url: str, *, in_wechat: bool, mini_url: str = "", qr_url: str = "", token: str = "") -> tuple[str, int]:
    safe_url = html.escape(target_url, quote=True)
    mini_html = _mini_entry_block(mini_url, qr_url, "打开小程序解锁（推荐）")
    if mini_html:
        mini_html += '<p class="muted" style="margin-top:-4px">小程序内观看激励视频后即可查看相册。</p>'
    wait_script, wait_html = _unlock_polling(token)
    script = """
<script>
(function () {
  window.__albumUrl = %s;
  var btn = document.getElementById('copy');
  function done(ok) {
    btn.textContent = ok ? '链接已复制，请到浏览器粘贴打开' : '请长按上方链接手动复制';
    setTimeout(function () { btn.textContent = '复制访问链接'; }, 2500);
  }
  btn.addEventListener('click', function () {
    var text = window.__albumUrl;
    if (navigator.clipboard && window.isSecureContext) {
      navigator.clipboard.writeText(text).then(function () { done(true); }, function () { done(false); });
      return;
    }
    var area = document.createElement('textarea');
    area.value = text;
    document.body.appendChild(area);
    area.select();
    try { document.execCommand('copy'); done(true); } catch (e) { done(false); }
    document.body.removeChild(area);
  });
})();
</script>""" % json.dumps(target_url)
    if in_wechat:
        note = "请点击右上角「···」，选择「在浏览器打开」。"
    elif qr_url:
        note = "请用手机微信扫码解锁，完成后本页会自动进入相册。"
    else:
        note = "请复制链接到浏览器打开。"
    body = (
        "<h1>选择查看方式</h1>"
        f"{mini_html}"
        f"{wait_html}"
        f"<p>{html.escape(note)}</p>"
        '<p class="tip"><span class="muted">访问链接</span><br /><span id="url" style="word-break:break-all">'
        f"{safe_url}</span></p>"
        '<button id="copy">复制访问链接</button>'
        '<p class="muted" style="margin-top:16px">链接仅限本人使用，请勿转发。</p>'
    )
    return _shell("请在浏览器中打开", body + script + wait_script)


def _unlock_polling(token: str) -> tuple[str, str]:
    """返回轮询小程序解锁状态的脚本与状态块，未提供 token 时返回空。"""
    if not token:
        return "", ""
    api = f"/api/wechat/album-entry/{quote(token, safe='')}/unlock-status"
    script = """
<script>
(function () {
  var api = %s;
  var statusEl = document.getElementById('unlock-status');
  var btn = document.getElementById('recheck');
  var busy = false;
  var tries = 0;
  var inWechat = /MicroMessenger/i.test(navigator.userAgent || '');
  function check() {
    if (busy) return;
    if (tries++ > 400) {
      statusEl.textContent = '等待超时，请重新打开链接。';
      return;
    }
    busy = true;
    fetch(api, { cache: 'no-store' }).then(function (resp) {
      return resp.ok ? resp.json() : null;
    }).then(function (data) {
      busy = false;
      if (data && data.unlocked && data.url) {
        if (inWechat) {
          window.__albumUrl = data.url;
          var urlEl = document.getElementById('url');
          if (urlEl) urlEl.textContent = data.url;
          var copyBtn = document.getElementById('copy');
          if (copyBtn) copyBtn.textContent = '复制解锁链接';
          if (btn) btn.style.display = 'none';
          statusEl.textContent = '已检测到解锁，请复制链接到手机浏览器打开。';
          return;
        }
        statusEl.textContent = '已检测到解锁，正在进入相册…';
        window.location.replace(data.url);
        return;
      }
      setTimeout(check, 3000);
    }).catch(function () {
      busy = false;
      setTimeout(check, 5000);
    });
  }
  btn.addEventListener('click', check);
  check();
})();
</script>""" % json.dumps(api)
    status_html = (
        '<p id="unlock-status" class="muted" style="margin-top:16px">'
        '完成后返回本页，会自动检测解锁并进入相册。</p>'
        '<button id="recheck" type="button" style="margin-top:8px">已完成解锁，进入相册</button>'
    )
    return script, status_html


def ad_page(*, mini_url: str = "", token: str = "", qr_url: str = "") -> tuple[str, int]:
    mini_html = _mini_entry_block(mini_url, qr_url, "打开小程序观看广告解锁")
    if mini_html:
        mini_html += '<p class="muted" style="margin-top:-4px">在小程序内看完激励视频后即可查看相册。</p>'
    fallback = '<p class="tip">暂未生成小程序入口，请回公众号重新获取链接。</p>'
    script, status_html = _unlock_polling(token)
    body = (
        "<h1>观看广告解锁</h1>"
        "<p>该相册当前仅支持通过小程序观看激励视频解锁。</p>"
        + (mini_html or fallback)
        + status_html
        + '<p class="muted" style="margin-top:16px">解锁后当日可反复访问，次日需重新解锁。</p>'
    )
    return _shell("观看广告解锁", body + script)


def code_page(token: str, *, mini_url: str = "", qr_url: str = "") -> tuple[str, int]:
    mini_html = ""
    block = _mini_entry_block(mini_url, qr_url, "打开小程序解锁（推荐）")
    if block:
        mini_html = (
            block
            + '<p class="muted" style="margin-top:-4px">小程序内观看激励视频后即可查看相册。</p>'
            + '<div style="height:1px;background:rgba(127,127,127,.18);margin:18px 0"></div>'
        )
    wait_script, wait_html = _unlock_polling(token) if block else ("", "")
    body = """
__MINI_HTML__
<h1>输入验证码</h1>
<p>请填写公众号回复的 6 位验证码，验证后即可查看相册。</p>
<input id="code" inputmode="numeric" maxlength="6" autocomplete="one-time-code" placeholder="000000" />
<div class="error" id="error"></div>
<button id="submit">验证并进入</button>
<p class="muted" style="margin-top:16px">验证码仅可使用一次。若已过期，请回公众号重新发送关键词。</p>
__WAIT_HTML__
<script>
(function () {
  var input = document.getElementById('code');
  var error = document.getElementById('error');
  var btn = document.getElementById('submit');
  function submit() {
    var code = input.value.replace(/\\D/g, '');
    if (code.length !== 6) { error.textContent = '请输入 6 位数字验证码'; return; }
    btn.disabled = true;
    error.textContent = '';
    fetch(window.location.pathname + '/code', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      credentials: 'same-origin',
      body: JSON.stringify({ code: code })
    }).then(function (resp) { return resp.json().then(function (data) { return { ok: resp.ok, data: data }; }); })
      .then(function (result) {
        if (result.ok && result.data.redirect) { window.location.replace(result.data.redirect); return; }
        var message = result.data && (result.data.message || result.data.detail);
        error.textContent = message || '验证失败，请重试';
      })
      .catch(function () { error.textContent = '网络异常，请稍后重试'; })
      .finally(function () { btn.disabled = false; });
  }
  btn.addEventListener('click', submit);
  input.addEventListener('keydown', function (event) { if (event.key === 'Enter') submit(); });
  input.focus();
})();
</script>"""
    body = body.replace("__MINI_HTML__", mini_html).replace("__WAIT_HTML__", wait_html)
    return _shell("输入验证码", body + wait_script)


def resolve_link(db: Session, token: str) -> Optional[tuple[WechatAlbumLink, WechatAlbumBinding, WechatAccount]]:
    link = links.find_short_link(db, token)
    if link is None:
        return None
    binding = db.get(WechatAlbumBinding, link.binding_id)
    account = db.get(WechatAccount, link.account_id)
    if binding is None or account is None:
        return None
    if not (
        album_clients.client_allowed(binding.clients or "", "link")
        or album_clients.client_allowed(binding.clients or "", "mini")
    ):
        return None
    return link, binding, account


def viewer_for(db: Session, link: WechatAlbumLink, cookie_value: str, ip: str, user_agent: str) -> str:
    if link.openid_hash:
        return link.openid_hash
    if cookie_value:
        return viewer_cookie_hash(cookie_value)
    return links.hmac_hex(f"{ip}|{user_agent}", "fallback-viewer")


def now_iso() -> str:
    return shanghai_now().isoformat()


def subscribe_page(
    *,
    state: str,
    target: str,
    templates: list[dict],
) -> tuple[str, int]:
    template_ids = ",".join(str(item.get("template_id") or "") for item in templates if item.get("template_id"))
    titles = "".join(f"<li>{html.escape(str(item.get('title') or '更新提醒'))}</li>" for item in templates)
    safe_target = html.escape(target, quote=True)
    script = """
<script src="https://res.wx.qq.com/open/js/jweixin-1.6.0.js"></script>
<script>
(function () {
  var state = %s;
  var target = %s;
  var tip = document.getElementById('tip');
  var box = document.getElementById('subscribe-box');
  var inWechat = /MicroMessenger/i.test(navigator.userAgent || '');
  if (!inWechat) {
    box.style.display = 'none';
    tip.textContent = '请在微信内打开本页面后开启提醒';
    return;
  }
  var guard = setTimeout(function () {
    tip.textContent = '微信授权初始化较慢，可点击下方继续查看';
  }, 6000);
  function finish(status) {
    clearTimeout(guard);
    fetch('/api/wechat/album-oauth/subscribe', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      credentials: 'same-origin',
      body: JSON.stringify({ state: state, status: status })
    }).then(function (resp) { return resp.json(); }).then(function (data) {
      window.location.replace((data && data.redirect) || target);
    }).catch(function () { window.location.replace(target); });
  }
  var btn = document.getElementById('subscribe-btn');
  if (btn) {
    btn.addEventListener('success', function () {
      tip.textContent = '已开启，正在进入相册...';
      finish('accept');
    });
    btn.addEventListener('error', function () {
      clearTimeout(guard);
      tip.textContent = '开启未完成，可点击下方继续查看';
    });
  }
  var skip = document.getElementById('skip');
  if (skip) {
    skip.addEventListener('click', function (event) {
      event.preventDefault();
      finish('reject');
    });
  }
  fetch('/api/wechat/album-oauth/subscribe-config?state=' + encodeURIComponent(state) + '&url=' + encodeURIComponent(window.location.href.split('#')[0]))
    .then(function (resp) { return resp.json(); })
    .then(function (cfg) {
      if (!cfg || !cfg.app_id || !cfg.signature) throw new Error('missing config');
      wx.config({
        debug: false,
        appId: cfg.app_id,
        timestamp: cfg.timestamp,
        nonceStr: cfg.nonce_str,
        signature: cfg.signature,
        jsApiList: ['checkJsApi'],
        openTagList: ['wx-open-subscribe']
      });
      var fallback = document.getElementById('subscribe-fallback');
      function revealFallback(message) {
        if (fallback) fallback.style.display = 'block';
        if (message) tip.textContent = message;
      }
      wx.ready(function () {
        clearTimeout(guard);
        tip.textContent = '点击下方按钮，接收相册更新提醒';
        setTimeout(function () {
          var btn = document.getElementById('subscribe-btn');
          if (!btn || !btn.offsetHeight) {
            revealFallback('当前环境不支持直接显示订阅按钮，请在微信中打开本页后重试');
          }
        }, 800);
      });
      wx.error(function () {
        clearTimeout(guard);
        revealFallback('微信授权初始化失败，可点击下方继续查看');
      });
    })
    .catch(function () {
      clearTimeout(guard);
      revealFallback('微信授权初始化失败，可点击下方继续查看');
    });
})();
</script>""" % (json.dumps(state), json.dumps(target))
    body = (
        "<h1>开启相册更新提醒</h1>"
        "<p>开启后可第一时间收到相册更新通知。仅用于本公众号的更新提醒。</p>"
        f'<ul class="steps">{titles}</ul>'
        '<div class="tip" id="tip">正在准备微信授权...</div>'
        f'<div id="subscribe-box"><wx-open-subscribe template="{html.escape(template_ids, quote=True)}" id="subscribe-btn">'
        '<script type="text/wxtag-template">'
        '<style>.sub-btn{display:block;width:100%;padding:13px 16px;border-radius:12px;'
        'background:#07c160;color:#fff;font-size:15px;font-weight:600;text-align:center;}</style>'
        '<div class="sub-btn">开启更新提醒</div>'
        '</script></wx-open-subscribe>'
        '<div id="subscribe-fallback" style="display:none;margin-top:12px;padding:12px 14px;border-radius:12px;'
        'background:#fff7e6;color:#8a5a00;font-size:13px;line-height:1.6">'
        '当前环境暂不支持直接显示订阅按钮。请在微信中打开本页，或从服务号菜单进入后再开启提醒。</div>'
        '</div>'
        f'<p style="margin-top:14px"><a href="{safe_target}" id="skip" class="muted">暂不开启，继续查看</a></p>'
    )
    return _shell("开启更新提醒", body + script)
