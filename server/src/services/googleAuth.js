import { Config } from '../models/Config.js'
import { decryptSecret } from '../utils/crypto.js'

const UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36'

// 域名匹配：.google.com 命中 photos.google.com，google.com 命中自身与其子域
const domainMatches = (host, domain) => {
  const d = String(domain || '').replace(/^\./, '').toLowerCase()
  if (!d) return false
  const h = String(host || '').toLowerCase()
  return h === d || h.endsWith(`.${d}`)
}

// JSON 形态（cookie-editor / EditThisCookie / storageState）归一为 Playwright Cookie
const normalizeJsonCookie = (item) => {
  if (!item || !item.name || !item.value) return null
  const domain = String(item.domain || '').trim()
  const url = String(item.url || '').trim()
  if (!domain && !url) return null
  const cookie = {
    name: String(item.name),
    value: String(item.value)
  }
  if (domain) {
    // domain 形态必须带 path
    cookie.domain = domain
    cookie.path = String(item.path || '/')
  } else {
    // url 形态不能同时带 path（Playwright 报 Cookie should have either url or path）
    cookie.url = url
  }
  if (item.httpOnly) cookie.httpOnly = true
  if (item.secure) cookie.secure = true
  const sameSite = String(item.sameSite || '').toLowerCase()
  if (sameSite === 'strict') cookie.sameSite = 'Strict'
  else if (sameSite === 'lax') cookie.sameSite = 'Lax'
  else if (sameSite === 'none' || sameSite === 'no_restriction') cookie.sameSite = 'None'
  const expires = Number(item.expires ?? item.expirationDate)
  if (Number.isFinite(expires) && expires > 0) cookie.expires = Math.floor(expires)
  return cookie
}

// 解析 cookies.txt（Netscape 制表符格式）为 Playwright Cookie 数组
const parseNetscape = (text) => {
  const cookies = []
  for (let line of text.split(/\r?\n/)) {
    if (!line) continue
    let httpOnly = false
    if (line.startsWith('#HttpOnly_')) {
      httpOnly = true
      line = line.slice('#HttpOnly_'.length)
    } else if (line.startsWith('#')) {
      continue
    }
    const parts = line.split('\t')
    if (parts.length < 7) continue
    const [domain, , path, secure, expires, name, value] = parts
    if (!name || value === undefined) continue
    const cookie = {
      name,
      value,
      domain,
      path: path || '/',
      secure: String(secure).toUpperCase() === 'TRUE'
    }
    if (httpOnly) cookie.httpOnly = true
    const exp = Number(expires)
    if (Number.isFinite(exp) && exp > 0) cookie.expires = Math.floor(exp)
    cookies.push(cookie)
  }
  return cookies
}

// 浏览器 Cookie 面板/请求头复制的 name=value; name=value 文本：本存储仅服务 Google 相册，默认 .google.com 域（覆盖 photos 等全部子域）
const parseHeaderString = (text) => {
  const cookies = []
  for (const part of String(text).split(/[;\n\r]+/)) {
    const eq = part.indexOf('=')
    if (eq <= 0) continue
    const name = part.slice(0, eq).trim()
    const value = part.slice(eq + 1).trim()
    if (!name || !value) continue
    cookies.push({ name, value, domain: '.google.com', path: '/', secure: true })
  }
  return cookies
}

// 解析粘贴的 Cookie 文本：Netscape cookies.txt、JSON 数组/storageState 或头部串
export const parseCookieText = (text) => {
  const raw = String(text || '').trim()
  if (!raw) return { cookies: [], error: 'Cookie 内容为空' }
  let cookies = []
  if (raw.startsWith('[') || raw.startsWith('{')) {
    let parsed
    try {
      parsed = JSON.parse(raw)
    } catch {
      return { cookies: [], error: 'Cookie JSON 解析失败，请检查格式' }
    }
    const list = Array.isArray(parsed) ? parsed : (Array.isArray(parsed.cookies) ? parsed.cookies : [])
    cookies = list.map(normalizeJsonCookie).filter(Boolean)
  } else {
    cookies = parseNetscape(raw)
    // 无制表符时按头部串回退（cookies.txt 依赖制表符结构，不误伤）
    if (!cookies.length && !raw.includes('\t')) cookies = parseHeaderString(raw)
  }
  if (!cookies.length) return { cookies: [], error: '未识别到有效 Cookie，请使用 cookies.txt、JSON 数组或 name=value; 头部串格式' }
  return { cookies, error: '' }
}

// 读取配置里的 Cookie（cookieText 为 encryptSecret 密文）
const readStoredCookies = async (configDoc) => {
  const config = configDoc || (await Config.findOne())
  const text = config?.googlePhotos?.cookieText
  if (!text) return []
  let raw = text
  try {
    raw = decryptSecret(text)
  } catch { /* 兼容存量明文 */ }
  return parseCookieText(raw).cookies
}

// 抓取/下载注入用：配置启用才返回，按域名过滤
export const cookiesForFetch = async (host) => {
  try {
    const config = await Config.findOne()
    if (!config?.googlePhotos?.enabled) return []
    return cookiesForHost(host, await readStoredCookies(config))
  } catch {
    return []
  }
}

export const cookiesForHost = (host, cookies) =>
  (cookies || []).filter((c) => {
    if (c.domain) return domainMatches(host, c.domain)
    if (c.url) {
      try {
        return new URL(c.url).hostname === String(host || '').toLowerCase()
      } catch {
        return false
      }
    }
    return false
  })

// 拼 Cookie 请求头，供图片下载等非浏览器请求使用
export const cookieHeaderForUrl = async (rawUrl) => {
  let host = ''
  try {
    host = new URL(rawUrl).hostname
  } catch {
    return ''
  }
  const cookies = await cookiesForFetch(host)
  return cookies.map((c) => `${c.name}=${c.value}`).join('; ')
}

// 用已存 Cookie 打开 Google 相册首页，判定登录态是否有效
export const validateSession = async () => {
  try {
    const cookies = await readStoredCookies()
    if (!cookies.length) return { ok: false, status: 'invalid', error: '尚未配置 Cookie' }
    const { default: browserSvc } = await import('./browser.js')
    const browser = await browserSvc.getBrowser()
    const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, userAgent: UA })
    try {
      await context.addCookies(cookies)
      const page = await context.newPage()
      const resp = await page.goto('https://photos.google.com/', { waitUntil: 'domcontentloaded', timeout: 30000 })
      // 未登录时靠 JS 跳转到介绍页/登录页，需等跳转落定（2.5s 内判定会误报有效）
      await page.waitForTimeout(7000)
      const finalUrl = page.url()
      let host = ''
      try {
        host = new URL(finalUrl).hostname
      } catch { /* 保留空串 */ }
      if (host === 'photos.google.com') {
        if (resp && resp.status() >= 400) {
          return { ok: false, status: 'invalid', error: `Google 相册返回状态 ${resp.status()}` }
        }
        return { ok: true, status: 'ok', message: 'Cookie 有效，可访问 Google 相册' }
      }
      if (/accounts\.google\.com|ServiceLogin|challenge/i.test(finalUrl)) {
        return { ok: false, status: 'invalid', error: 'Cookie 已失效或未登录，请重新导出 Cookie 后保存' }
      }
      if (host === 'www.google.com') {
        return { ok: false, status: 'invalid', error: 'Cookie 无效：未登录状态（已跳转到 Google Photos 介绍页）' }
      }
      return { ok: false, status: 'invalid', error: `登录态异常：${finalUrl}` }
    } finally {
      await context.close().catch(() => {})
    }
  } catch (error) {
    return { ok: false, status: 'invalid', error: `校验异常：${error.message}` }
  }
}

// 登录页报错文案：邮箱步骤与密码步骤共用
const readLoginError = async (page) => {
  const texts = await page.locator('div[role="alert"], .o6cuMc').allTextContents().catch(() => [])
  return texts.map((t) => String(t).trim()).find(Boolean) || '登录页未加载出表单'
}

// 账密登录兜底：走正常登录表单，遇到人机验证如实上报，不尝试绕过
export const loginWithPassword = async ({ email, password }) => {
  if (!email || !password) {
    return { ok: false, status: 'login_failed', error: '请填写 Google 账号与密码' }
  }
  const { default: browserSvc } = await import('./browser.js')
  const browser = await browserSvc.getBrowser()
  const context = await browser.newContext({ viewport: { width: 1280, height: 800 }, userAgent: UA, locale: 'en-US' })
  const page = await context.newPage()
  try {
    try {
      await page.goto(
        'https://accounts.google.com/ServiceLogin?service=ios&continue=https%3A%2F%2Fphotos.google.com%2F',
        { waitUntil: 'domcontentloaded', timeout: 30000 }
      )
    } catch (error) {
      return {
        ok: false,
        status: 'login_failed',
        error: `无法打开 Google 登录页（${String(error.message).split('\n')[0]}），可稍后重试或改用 Cookie 导入`
      }
    }
    const emailInput = page.locator('input[type="email"]').first()
    try {
      await emailInput.waitFor({ state: 'visible', timeout: 15000 })
    } catch {
      return { ok: false, status: 'login_failed', error: `登录失败：${await readLoginError(page)}` }
    }
    await emailInput.fill(email)
    await page.locator('#identifierNext').click()
    const pwInput = page.locator('input[type="password"]').first()
    try {
      await pwInput.waitFor({ state: 'visible', timeout: 20000 })
    } catch {
      // 账号不存在/被风控时常停在邮箱步骤，读取页面报错文案如实返回
      return { ok: false, status: 'login_failed', error: `登录失败：${await readLoginError(page)}` }
    }
    await pwInput.fill(password)
    await page.locator('#passwordNext').click()
    await page
      .waitForURL((u) => !/accounts\.google\.com/.test(u.hostname), { timeout: 15000 })
      .catch(() => {})
    await page.waitForTimeout(3000)

    const finalUrl = page.url()
    const challenged =
      /challenge|vrf|recaptcha|solve\/cps/i.test(finalUrl) ||
      (await page.locator('input[type="tel"]').count()) > 0
    if (challenged) {
      return {
        ok: false,
        status: 'challenge',
        error: 'Google 触发了人机验证，无头浏览器无法完成；请改用 Cookie 导入模式'
      }
    }
    let host = ''
    try {
      host = new URL(finalUrl).hostname
    } catch { /* 保留空串 */ }
    if (host === 'accounts.google.com') {
      return { ok: false, status: 'login_failed', error: `登录失败：${await readLoginError(page)}` }
    }
    if (host === 'www.google.com') {
      return { ok: false, status: 'login_failed', error: `登录未完成（停留在未登录页面）：${await readLoginError(page)}` }
    }
    if (host !== 'photos.google.com') {
      return { ok: false, status: 'login_failed', error: `登录后未跳转到 Google 相册：${finalUrl}` }
    }
    const cookies = await context.cookies()
    const googleCookies = cookies.filter((c) => domainMatches(c.domain, 'google.com'))
    if (!googleCookies.length) {
      return { ok: false, status: 'login_failed', error: '登录后未取到 Google Cookie' }
    }
    return { ok: true, status: 'ok', cookies: googleCookies }
  } catch (error) {
    return { ok: false, status: 'login_failed', error: `登录过程出错：${error.message}` }
  } finally {
    await context.close().catch(() => {})
  }
}

export default { parseCookieText, cookiesForFetch, cookiesForHost, cookieHeaderForUrl, validateSession, loginWithPassword }
