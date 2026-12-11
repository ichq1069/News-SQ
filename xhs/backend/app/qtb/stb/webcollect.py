"""移植 server/src/routes/parse.js 的链接收集任务（startCollectTask/runCollectTask）

与 server/src/services/browser.js 的链接提取逻辑（fetchPage extractLinks）。
仅实现链接提取（extractLinks），截图/图片提取不在此处。
"""

from __future__ import annotations

import re
import threading
import time
from datetime import datetime, timezone
from urllib.parse import urljoin, urlparse

from backend.app.qtb.stb.db import get_collection

_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
       "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36")

_EXCLUDE_RE = re.compile(r"/page/\d+/?$|/category/|/tag/|/author/|/feed/?$|(^(?:/)|/)wp-|\?[^#]*\b(paged|page)\b", re.I)

_LINK_JS = """
(selector) => {
  const EXCLUDE = /\\/page\\/\\d+\\/?$|\\/category\\/|\\/tag\\/|\\/author\\/|\\/feed\\/?$|(^|\\/)wp-|\\?[^#]*\\b(paged|page)\\b/i
  const scope = selector
    ? Array.from(document.querySelectorAll(selector))
    : (() => {
        const candidates = document.querySelectorAll('article a[href], .post a[href], main a[href], #content a[href]')
        if (candidates.length) return Array.from(candidates)
        return [document.body].filter(Boolean)
      })()
  const base = new URL(document.baseURI)
  const seen = new Set()
  const out = []
  const push = (anchor) => {
    const href = anchor.getAttribute('href')
    if (!href) return
    let u
    try { u = new URL(href, document.baseURI) } catch { return }
    if (!u.protocol.startsWith('http')) return
    if (u.hostname !== base.hostname) return
    if (u.href === base.href) return
    if (u.pathname === '/') return
    if (EXCLUDE.test(u.pathname + u.search)) return
    if (seen.has(u.href)) return
    const img = anchor.querySelector('img')
    const text = (anchor.textContent || '').trim().replace(/\\s+/g, ' ')
    const alt = (img && img.getAttribute('alt') ? img.getAttribute('alt').trim() : '')
    const title = (text || alt).slice(0, 200)
    if (!title) return
    seen.add(u.href)
    out.push({ url: u.href, title })
  }
  scope.forEach((root) => {
    if (root.tagName === 'A') push(root)
    root.querySelectorAll && root.querySelectorAll('a[href]').forEach(push)
  })
  return out.slice(0, 200)
}
"""


_IMAGES_JS = """
async () => {
  const PLACEHOLDER = /placeholder|spacer|blank|loading|lazy[_-]?placeholder|transparent|1x1|blank\.gif|default\.gif|pixel/i
  const seen = new Set()
  const picked = []
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
  const add = (raw, alt, w, h) => {
    if (!raw || picked.length >= 1000) return
    let u
    try { u = new URL(raw, document.baseURI) } catch { return }
    if (!u.protocol.startsWith('http')) return
    if (PLACEHOLDER.test(u.pathname)) return
    if (seen.has(u.href)) return
    seen.add(u.href)
    picked.push({ src: u.href, alt: String(alt || '').slice(0, 200), width: w || 0, height: h || 0 })
  }
  const pickSrc = (img) => {
    const candidates = []
    for (const attr of ['data-src', 'data-original', 'data-lazy-src', 'data-actualsrc']) {
      const v = img.getAttribute(attr)
      if (v) candidates.push(v)
    }
    const srcset = img.getAttribute('data-srcset') || img.getAttribute('srcset')
    if (srcset) candidates.push(srcset.split(',')[0].trim().split(/\s+/)[0])
    const src = img.getAttribute('src')
    if (src) candidates.push(src)
    if (img.currentSrc) candidates.push(img.currentSrc)
    return candidates.find((c) => {
      try {
        const u = new URL(c, document.baseURI)
        return u.protocol.startsWith('http') && !PLACEHOLDER.test(u.pathname)
      } catch { return false }
    }) || ''
  }
  const collect = () => {
    document.querySelectorAll('img').forEach((img) => {
      const href = pickSrc(img)
      if (!href) return
      const renderedSrc = img.getAttribute('src') || ''
      let w = img.naturalWidth || 0
      let h = img.naturalHeight || 0
      if (renderedSrc && !PLACEHOLDER.test(renderedSrc)) {
        if ((w === 1 && h === 1) || (w > 0 && w < 20 && h > 0 && h < 20)) return
      } else {
        w = 0
        h = 0
      }
      add(href, img.getAttribute('alt'), w, h)
    })
    const nodes = document.body ? document.body.querySelectorAll('*') : []
    let scanned = 0
    for (const el of nodes) {
      if (scanned++ > 15000 || picked.length >= 1000) break
      let bg = ''
      try { bg = getComputedStyle(el).backgroundImage } catch { continue }
      if (!bg || bg === 'none' || !bg.includes('url(')) continue
      const m = bg.match(/url\((['"]?)([^'")]+)\1\)/)
      if (!m) continue
      const rect = el.getBoundingClientRect()
      if (rect.width < 48 || rect.height < 48) continue
      add(m[2], el.getAttribute('title') || el.getAttribute('aria-label'), Math.round(rect.width), Math.round(rect.height))
    }
  }
  const stepSleep = 220
  collect()
  const stepY = Math.max(400, Math.floor(window.innerHeight * 0.8))
  for (let i = 0; i < 8; i++) {
    if (window.scrollY + window.innerHeight >= (document.body.scrollHeight || 0) - 5) break
    window.scrollBy(0, stepY)
    await sleep(stepSleep)
    collect()
  }
  window.scrollTo(0, 0)
  const scrollers = Array.from(document.querySelectorAll('body *')).filter((el) => {
    const s = getComputedStyle(el)
    return (s.overflowY === 'auto' || s.overflowY === 'scroll') && el.scrollHeight > el.clientHeight + 300 && el.clientHeight > 240
  }).slice(0, 3)
  for (const el of scrollers) {
    const step = Math.max(300, Math.floor(el.clientHeight * 0.8))
    for (let i = 0; i < 12; i++) {
      if (el.scrollTop + el.clientHeight >= el.scrollHeight - 5) break
      el.scrollTop += step
      await sleep(stepSleep)
      collect()
    }
    el.scrollTop = 0
    await sleep(150)
    collect()
  }
  return picked
}
"""


def derive_page_url(list_url: str, page: int, pattern: str) -> str:
    pattern = str(pattern or "").strip()
    if pattern and "{page}" in pattern:
        return pattern.replace("{page}", str(page))
    if page <= 1:
        return list_url
    return re.sub(r"/+$", "", list_url) + f"/page/{page}/"


def fetch_page_links(url: str, *, timeout: float = 30.0, settle_timeout: float = 12.0,
                     selector: str = "") -> dict:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True, args=["--no-sandbox"])
        try:
            context = browser.new_context(
                viewport={"width": 1440, "height": 900}, user_agent=_UA)
            page = context.new_page()
            response = page.goto(url, wait_until="domcontentloaded", timeout=timeout * 1000)
            if response is not None and (response.status >= 400 or response.status == 0):
                raise RuntimeError(f"目标页面返回异常状态: {response.status}")
            try:
                page.wait_for_load_state("networkidle", timeout=settle_timeout * 1000)
            except Exception:
                pass
            try:
                page.wait_for_load_state("load", timeout=5000)
            except Exception:
                pass
            title = page.title() or ""
            links = page.evaluate(_LINK_JS, selector or "")
            page.close()
            return {"title": title, "links": links or []}
        finally:
            context.close()
            browser.close()


def _now_utc():
    return datetime.now(timezone.utc)


def start_collect_task(*, list_url: str, page_from: int, page_to: int,
                       page_url_pattern: str = "", selector: str = "", early_stop: bool = True,
                       created_by=None, name: str = "", extra_meta: dict | None = None) -> dict:
    total = page_to - page_from + 1
    now = _now_utc()
    doc = {
        "name": (name or f"链接收集：{urlparse(list_url).hostname or 'task'}").strip()[:64],
        "type": "collect",
        "createdBy": created_by,
        "links": [],
        "deletedAt": None,
        "meta": {
            "mode": "collect",
            "listUrl": list_url,
            "pageFrom": page_from,
            "pageTo": page_to,
            "pageUrlPattern": page_url_pattern,
            "selector": selector,
            "earlyStop": bool(early_stop),
            "added": 0,
            "stoppedEarly": False,
            **(extra_meta or {}),
        },
        "results": [],
        "progress": {"total": total, "processed": 0, "succeeded": 0, "failed": 0},
        "status": "pending",
        "createdAt": now,
        "updatedAt": now,
    }
    res = get_collection("importtasks").insert_one(doc)
    threading.Thread(target=_run_collect_task, args=(res.inserted_id,), daemon=True).start()
    return {"taskId": str(res.inserted_id), "total": total}


def _run_collect_task(task_id) -> None:
    coll = get_collection("importtasks")
    entries_coll = get_collection("linkentries")
    task = coll.find_one({"_id": task_id})
    if not task or task.get("status") == "cancelled":
        return
    coll.update_one({"_id": task_id}, {"$set": {"status": "running", "updatedAt": _now_utc()}})
    meta = dict(task.get("meta") or {})
    added = 0
    stopped_early = False
    try:
        for page in range(int(meta.get("pageFrom") or 1), int(meta.get("pageTo") or 1) + 1):
            fresh = coll.find_one({"_id": task_id}, {"status": 1})
            if not fresh or fresh.get("status") == "cancelled":
                return
            added_before = added
            page_url = derive_page_url(meta["listUrl"], page, meta.get("pageUrlPattern"))
            page_status = "success"
            error = ""
            try:
                result = fetch_page_links(page_url, selector=str(meta.get("selector") or ""))
                for link in result.get("links") or []:
                    try:
                        upsert = entries_coll.update_one(
                            {"url": link.get("url")},
                            {"$setOnInsert": {
                                "url": link.get("url"),
                                "title": link.get("title") or "",
                                "sourceListUrl": page_url,
                                "status": "unimported",
                                "createdBy": task.get("createdBy"),
                                "createdAt": _now_utc(),
                            }},
                            upsert=True,
                        )
                        if upsert.upserted_id:
                            added += 1
                    except Exception:
                        pass
            except Exception as exc:
                page_status = "failed"
                error = str(exc)[:300]
            results = list(task.get("results") or [])
            results.append({"link": page_url, "status": page_status,
                            "error": error if page_status == "failed" else ""})
            coll.update_one({"_id": task_id}, {"$set": {
                "results": results,
                "progress.processed": len(results),
                "progress.succeeded": len([r for r in results if r.get("status") == "success"]),
                "progress.failed": len([r for r in results if r.get("status") == "failed"]),
                "meta.added": added,
                "meta.stoppedEarly": stopped_early,
                "updatedAt": _now_utc(),
            }})
            if page_status == "failed":
                break
            if meta.get("earlyStop", True) and page_status == "success" and added == added_before:
                stopped_early = True
                coll.update_one({"_id": task_id},
                                {"$set": {"meta.stoppedEarly": True, "updatedAt": _now_utc()}})
                break
        fresh = coll.find_one({"_id": task_id}, {"status": 1})
        if fresh and fresh.get("status") != "cancelled":
            doc = coll.find_one({"_id": task_id}, {"progress": 1})
            failed = (doc.get("progress") or {}).get("failed") or 0
            coll.update_one({"_id": task_id},
                            {"$set": {"status": "completed" if failed == 0 else "failed",
                                      "updatedAt": _now_utc()}})
    except Exception:
        coll.update_one({"_id": task_id}, {"$set": {"status": "failed", "updatedAt": _now_utc()}})

def fetch_page(url: str, *, timeout: float = 30.0, settle_timeout: float = 12.0,
               screenshot: bool = True, extract_images: bool = True,
               extract_links: bool = False, link_selector: str = "") -> dict:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True, args=["--no-sandbox"])
        try:
            context = browser.new_context(
                viewport={"width": 1440, "height": 900}, user_agent=_UA)
            page = context.new_page()
            response = page.goto(url, wait_until="domcontentloaded", timeout=timeout * 1000)
            if response is not None and (response.status >= 400 or response.status == 0):
                raise RuntimeError(f"目标页面返回异常状态: {response.status}")
            try:
                page.wait_for_load_state("networkidle", timeout=settle_timeout * 1000)
            except Exception:
                pass
            try:
                page.wait_for_load_state("load", timeout=5000)
            except Exception:
                pass
            title = page.title() or ""
            images = []
            if extract_images:
                try:
                    images = page.evaluate(_IMAGES_JS) or []
                except Exception:
                    images = []
            else:
                try:
                    page.evaluate(
                        "async () => { const step = Math.max(400, Math.floor(window.innerHeight * 0.8));"
                        " const maxY = Math.min(document.body.scrollHeight || 0, 6000);"
                        " for (let y = 0; y <= maxY; y += step) { window.scrollTo(0, y);"
                        " await new Promise((r) => setTimeout(r, 150)); } window.scrollTo(0, 0); }")
                    page.wait_for_timeout(800)
                except Exception:
                    pass
            try:
                page.evaluate("() => window.scrollTo(0, 0)")
            except Exception:
                pass
            screenshot_data = None
            if screenshot:
                buf = page.screenshot(type="jpeg", quality=60, full_page=False)
                import base64 as _b64
                screenshot_data = "data:image/jpeg;base64," + _b64.b64encode(buf).decode()
            links = []
            if extract_links:
                links = page.evaluate(_LINK_JS, link_selector or "") or []
            page.close()
            return {"title": title, "screenshot": screenshot_data, "images": images, "links": links}
        finally:
            context.close()
            browser.close()
