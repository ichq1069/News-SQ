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

const fetchPage = async (url, { timeout = 30000, settleTimeout = 12000, screenshot = true, extractImages = true } = {}) => {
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
        const pickSrc = (img) => {
          for (const attr of ['src', 'data-src', 'data-original', 'data-lazy-src', 'data-actualsrc']) {
            const v = img.getAttribute(attr)
            if (v) return v
          }
          const srcset = img.getAttribute('srcset') || img.getAttribute('data-srcset')
          if (srcset) return srcset.split(',')[0].trim().split(/\s+/)[0]
          return img.currentSrc || ''
        }
        const imgs = Array.from(document.querySelectorAll('img'))
        const seen = new Set()
        return imgs
          .map((img) => {
            const src = pickSrc(img)
            if (!src) return null
            let href = ''
            try {
              const u = new URL(src, document.baseURI)
              if (!u.protocol.startsWith('http')) return null
              href = u.href
              if (seen.has(href)) return null
              if (PLACEHOLDER.test(u.pathname)) return null
              seen.add(href)
            } catch { return null }
            const w = img.naturalWidth || 0
            const h = img.naturalHeight || 0
            if ((w === 1 && h === 1) || (w > 0 && w < 20 && h > 0 && h < 20)) return null
            return {
              src: href,
              alt: (img.getAttribute('alt') || '').slice(0, 200),
              width: w,
              height: h
            }
          })
          .filter(Boolean)
          .slice(0, 50)
      })
    }

    await page.close()
    return { title, screenshot: screenshotData, images }
  } catch (e) {
    if (page) await page.close().catch(() => {})
    throw e
  } finally {
    await context.close().catch(() => {})
  }
}

export default { getBrowser, fetchPage, closeBrowser }