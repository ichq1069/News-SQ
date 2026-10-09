let browser = null
let browserPromise = null

const getBrowser = async () => {
  if (browser) return browser
  if (browserPromise) return browserPromise
  browserPromise = (async () => {
    const { chromium } = await import('playwright')
    browser = await chromium.launch({
      headless: true,
      args: [
        '--no-sandbox',
        '--disable-setuid-sandbox',
        '--disable-dev-shm-usage',
        '--disable-gpu',
        '--disable-features=VizDisplayCompositor'
      ]
    })
    return browser
  })().catch((e) => {
    browserPromise = null
    throw e
  })
  return browserPromise
}

const closeBrowser = async () => {
  if (browser) {
    await browser.close().catch(() => {})
    browser = null
    browserPromise = null
  }
}

const fetchPage = async (url, { timeout = 30000, settleTimeout = 12000, screenshot = true, extractImages = true, extractLinks = false, linkSelector = '' } = {}) => {
  const b = await getBrowser()
  const context = await b.newContext({
    viewport: { width: 1440, height: 900 },
    userAgent: 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36'
  })
  let page
  try {
    page = await context.newPage()

    // 第一步：无头浏览器访问地址，等 DOM 就绪即认为可达（不做网络空闲等待，持续请求的站点也能过）
    let response
    try {
      response = await page.goto(url, {
        waitUntil: 'domcontentloaded',
        timeout
      })
    } catch (e) {
      if (e.message.includes('timeout') || e.message.includes('Timeout')) {
        const err = new Error('页面访问超时（第一步：加载 DOM 未完成），请稍后重试或更换 URL')
        err.status = 408
        throw err
      }
      if (e.message.includes('net::') || e.message.includes('DNS') || e.message.includes('getaddrinfo')) {
        const err = new Error('域名无法解析或无法访问')
        err.status = 400
        throw err
      }
      const err = new Error('无法访问该页面')
      err.status = 403
      throw err
    }

    if (response && (response.status() >= 400 || response.status() === 0)) {
      const err = new Error(`目标页面返回异常状态: ${response.status()}`)
      err.status = response.status() >= 500 ? 502 : 403
      throw err
    }

    const title = await page.title().catch(() => '')

    // 第二步：DOM 就绪后等待页面完成加载并触发懒加载，此步失败不致命（已有 DOM 可继续提取）
    await page.waitForLoadState('networkidle', { timeout: settleTimeout }).catch(() => {})
    await page.waitForLoadState('load', { timeout: 5000 }).catch(() => {})
    await page.evaluate(async () => {
      const step = Math.max(400, Math.floor(window.innerHeight * 0.8))
      const maxY = Math.min(document.body.scrollHeight || 0, 6000)
      for (let y = 0; y <= maxY; y += step) {
        window.scrollTo(0, y)
        await new Promise((r) => setTimeout(r, 150))
      }
      window.scrollTo(0, 0)
    }).catch(() => {})
    await page.waitForTimeout(800)

    let screenshotData = null
    if (screenshot) {
      const buf = await page.screenshot({ type: 'jpeg', quality: 60, fullPage: false })
      screenshotData = 'data:image/jpeg;base64,' + buf.toString('base64')
    }

    let images = []
    if (extractImages) {
      images = await page.evaluate(() => {
        const PLACEHOLDER = /placeholder|spacer|blank|loading|lazy[_-]?placeholder|transparent|1x1|blank\.gif|default\.gif|pixel/i
        // 懒加载图（a3-lazy-load 等）真实链接在 data-src 系列属性，src 常为 1x1 占位——data-src 优先，逐个候选跳过占位图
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
          for (const c of candidates) {
            try {
              const u = new URL(c, document.baseURI)
              if (!u.protocol.startsWith('http')) continue
              if (PLACEHOLDER.test(u.pathname)) continue
              return u.href
            } catch { continue }
          }
          return ''
        }
        const imgs = Array.from(document.querySelectorAll('img'))
        const seen = new Set()
        return imgs
          .map((img) => {
            const href = pickSrc(img)
            if (!href || seen.has(href)) return null
            seen.add(href)
            // 尺寸过滤只对已渲染的真实图生效；懒加载未激活的图 naturalWidth 是占位尺寸，不可信，保留并记 0
            const renderedSrc = img.getAttribute('src') || ''
            let w = img.naturalWidth || 0
            let h = img.naturalHeight || 0
            if (renderedSrc && !PLACEHOLDER.test(renderedSrc)) {
              if ((w === 1 && h === 1) || (w > 0 && w < 20 && h > 0 && h < 20)) return null
            } else {
              w = 0
              h = 0
            }
            return {
              src: href,
              alt: (img.getAttribute('alt') || '').slice(0, 200),
              width: w,
              height: h
            }
          })
          .filter(Boolean)
          .slice(0, 1000)
      })
    }

    let links = []
    if (extractLinks) {
      links = await page.evaluate((selector) => {
        const EXCLUDE = /\/page\/\d+\/?$|\/category\/|\/tag\/|\/author\/|\/feed\/?$|(^|\/)wp-|\?[^#]*\b(paged|page)\b/i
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
          const text = (anchor.textContent || '').trim().replace(/\s+/g, ' ')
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
      }, linkSelector || '')
    }

    await page.close()
    return { title, screenshot: screenshotData, images, links }
  } catch (e) {
    if (page) await page.close().catch(() => {})
    throw e
  } finally {
    await context.close().catch(() => {})
  }
}

export default { getBrowser, fetchPage, closeBrowser }