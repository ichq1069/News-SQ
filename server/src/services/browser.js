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

const fetchPage = async (url, { timeout = 30000, screenshot = true, extractImages = true } = {}) => {
  const b = await getBrowser()
  const context = await b.newContext({
    viewport: { width: 1440, height: 900 },
    userAgent: 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36'
  })
  let page
  try {
    page = await context.newPage()
    let response
    try {
      response = await page.goto(url, {
        waitUntil: 'networkidle',
        timeout
      })
    } catch (e) {
      if (e.message.includes('timeout') || e.message.includes('Timeout')) {
        const err = new Error('页面加载超时')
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

    let screenshotData = null
    if (screenshot) {
      const buf = await page.screenshot({ type: 'jpeg', quality: 60, fullPage: false })
      screenshotData = 'data:image/jpeg;base64,' + buf.toString('base64')
    }

    let images = []
    if (extractImages) {
      images = await page.evaluate(() => {
        const imgs = Array.from(document.querySelectorAll('img'))
        const seen = new Set()
        return imgs
          .map((img) => {
            const src = img.getAttribute('src') || img.getAttribute('data-src') || img.currentSrc
            if (!src) return null
            try {
              const u = new URL(src, document.baseURI)
              if (!u.protocol.startsWith('http')) return null
              if (seen.has(u.href)) return null
              seen.add(u.href)
            } catch { return null }
            return {
              src: src,
              alt: (img.getAttribute('alt') || '').slice(0, 200),
              width: img.naturalWidth || 0,
              height: img.naturalHeight || 0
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