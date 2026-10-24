import express from 'express'
import multer from 'multer'
import http from 'http'
import https from 'https'
import path from 'path'
import { auth } from '../middleware/auth.js'
import { checkRole } from '../middleware/checkRole.js'
import { Config, SOURCE_TYPES } from '../models/Config.js'
import { testStorageSource } from '../utils/storageTest.js'
import { checkConnection, ensureDatabaseColumns, getNotionContext } from '../services/notion.js'
import { encryptSecret, decryptSecret } from '../utils/crypto.js'
import { DEFAULT_TEMPLATES } from '../utils/mailer.js'
import { parseCookieText, validateSession, loginWithPassword } from '../services/googleAuth.js'
import { normalizeHost } from '../utils/domain.js'
import sharp from 'sharp'
import fs from 'fs/promises'

const router = express.Router()

// 配置文件上传
const storage = multer.diskStorage({
  destination: async (req, file, cb) => {
    try {
      // 确保临时目录存在
      await fs.mkdir(path.join('uploads', 'temp'), { recursive: true })
      cb(null, path.join('uploads', 'temp'))
    } catch ({ message }) {
      cb(error)
    }
  },
  filename: (req, file, cb) => {
    cb(null, `temp_${Date.now()}${path.extname(file.originalname)}`)
  }
})

const upload = multer({
  storage, fileFilter: (req, file, cb) => {
    if (file.mimetype.startsWith('image/')) {
      cb(null, true)
    } else {
      cb(new Error('只能上传图片文件'))
    }
  }
})

// 获取系统配置
const DEFAULT_PARSE_RULES = [
  {
    id: 'rule_xhs_builtin',
    name: '小红书（专用接口）',
    pattern: 'xiaohongshu.com,xhslink',
    type: 'jxapi',
    endpoint: process.env.XHS_PARSE_API || 'https://jxapi.wo58.cn/xhs',
    username: '',
    password: '',
    enabled: true
  }
]

router.post('/config', auth, checkRole(['admin']), async (req, res) => {
  try {
    await Config.initialize()
    const config = await Config.findOne()
    // googlePhotos 凭据只经专用接口读写，通用配置读写不带出也不覆盖
    const { _id, __v, googlePhotos, ...configWithoutId } = config.toObject()
    // 未落库过规则时展示内置默认，便于直接编辑
    if (!Array.isArray(configWithoutId.parse?.rules) || configWithoutId.parse.rules.length === 0) {
      configWithoutId.parse = { ...configWithoutId.parse, rules: DEFAULT_PARSE_RULES.map(r => ({ ...r })) }
    }
    // 邮件模板留空时发送用内置默认，带出默认内容供编辑器预览与「留空使用默认」提示
    configWithoutId.smtpDefaults = DEFAULT_TEMPLATES
    res.json(configWithoutId)
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 各存储类型必填凭证，保存时校验
const STORAGE_REQUIRED = {
  local: [],
  oss: ['accessKeyId', 'accessKeySecret', 'bucket'],
  cos: ['secretId', 'secretKey', 'bucket', 'region'],
  s3: ['accessKeyId', 'secretAccessKey', 'bucket'],
  r2: ['accountId', 'accessKeyId', 'secretAccessKey', 'bucket'],
  qiniu: ['accessKey', 'secretKey', 'bucket'],
  upyun: ['service', 'operator', 'password'],
  sftp: ['host', 'username'],
  ftp: ['host', 'username'],
  webdav: ['url'],
  telegram: ['botToken', 'chatId'],
  github: ['token', 'owner', 'repo']
}

// 校验存储源列表：非空、名称唯一、凭证完整、默认源必须启用
const validateStorageSources = (storage) => {
  const sources = storage.sources
  if (!Array.isArray(sources) || sources.length === 0) {
    return '至少需要配置一个存储源'
  }
  const names = new Set()
  for (const source of sources) {
    if (!source || !source.name || !source.type) {
      return '存储源的名称与类型不能为空'
    }
    // notion 文件存储已下线：遗留源允许保留与删除，新建类型白名单拒绝
    if (source.type !== 'notion' && !SOURCE_TYPES.includes(source.type)) {
      return `存储源类型不受支持：${source.type}`
    }
    if (names.has(source.name)) {
      return `存储源名称重复：${source.name}`
    }
    names.add(source.name)
    const required = STORAGE_REQUIRED[source.type] || []
    const cfg = source[source.type] || {}
    const missing = required.filter(key => cfg[key] === undefined || cfg[key] === null || cfg[key] === '')
    if (missing.length > 0) {
      return `存储源「${source.name}」缺少必填项：${missing.join('、')}`
    }
  }
  const enabledSources = sources.filter(s => s.enabled)
  if (enabledSources.length === 0) {
    return '至少需要启用一个存储源'
  }
  const defaultSource = sources.find(s => s.id === storage.defaultSourceId && s.enabled)
  if (!defaultSource) {
    return '默认存储源必须指向一个启用中的存储源'
  }
  if (defaultSource.type === 'notion') {
    return '默认存储源类型已下线，请切换为其他存储源'
  }
  return ''
}

// 校验解析规则列表
const validateParseRules = (rules) => {
  if (!Array.isArray(rules)) {
    return '解析规则须为数组'
  }
  const ids = new Set()
  for (const rule of rules) {
    if (!rule || !rule.name || !rule.pattern || !rule.endpoint) {
      return '解析规则的名称、匹配域名、地址不能为空'
    }
    if (!['ichq', 'jxapi'].includes(rule.type)) {
      return `解析规则「${rule.name}」类型无效，仅支持 ichq / jxapi`
    }
    if (!/^https?:\/\//i.test(rule.endpoint)) {
      return `解析规则「${rule.name}」地址须为 http:// 或 https:// 链接`
    }
    if (rule.id && ids.has(rule.id)) {
      return `解析规则 id 重复：${rule.id}`
    }
    if (rule.id) ids.add(rule.id)
  }
  return ''
}

// 更新系统配置
router.put('/config', auth, checkRole(['admin']), async (req, res) => {
  try {
    const body = req.body
    if (body.storage) {
      const error = validateStorageSources(body.storage)
      if (error) {
        return res.status(400).json({ error })
      }
      // 同步遗留单存储字段，兼容旧读取路径
      const defaultSource = body.storage.sources.find(s => s.id === body.storage.defaultSourceId)
      body.storage.type = defaultSource.type
      if (defaultSource[defaultSource.type]) {
        body.storage[defaultSource.type] = defaultSource[defaultSource.type]
      }
    }
    if (body.parse && body.parse.rules !== undefined) {
      const error = validateParseRules(body.parse.rules)
      if (error) {
        return res.status(400).json({ error })
      }
    }
    if (body.site && body.site.albumDomain !== undefined) {
      const albumDomain = normalizeHost(body.site.albumDomain)
      if (albumDomain === null) {
        return res.status(400).json({ error: '相册主域名格式不正确，例如 mpic.dhso.top' })
      }
      body.site.albumDomain = albumDomain
    }
    if (body.site && body.site.albumDomains !== undefined) {
      if (!Array.isArray(body.site.albumDomains)) {
        return res.status(400).json({ error: '附加相册域名需为数组' })
      }
      const domains = []
      for (const item of body.site.albumDomains) {
        const host = normalizeHost(item)
        if (host === null) {
          return res.status(400).json({ error: '附加相册域名格式不正确，例如 stb.wo58.cn' })
        }
        if (host && !domains.includes(host)) domains.push(host)
      }
      body.site.albumDomains = domains
    }
    if (body.upload) {
      if (body.upload.phashThreshold !== undefined) {
        const threshold = body.upload.phashThreshold
        if (!Number.isInteger(threshold) || threshold < 0 || threshold > 64) {
          return res.status(400).json({ error: '判重阈值需为 0-64 的整数' })
        }
      }
      if (body.upload.dedupEnabled !== undefined && typeof body.upload.dedupEnabled !== 'boolean') {
        return res.status(400).json({ error: '感知去重开关取值无效' })
      }
    }
    if (body.thumbnail) {
      const ranges = {
        smallWidth: [64, 640],
        selectWidth: [96, 640],
        listWidth: [96, 1280],
        coverWidth: [96, 1600],
        detailWidth: [160, 1920],
        largeWidth: [320, 1920],
        quality: [50, 85]
      }
      for (const [key, [min, max]] of Object.entries(ranges)) {
        if (body.thumbnail[key] === undefined) continue
        const value = Number(body.thumbnail[key])
        if (!Number.isInteger(value) || value < min || value > max) {
          return res.status(400).json({ error: `缩略图 ${key} 需为 ${min}-${max} 的整数` })
        }
        body.thumbnail[key] = value
      }
      if (body.thumbnail.enabled !== undefined && typeof body.thumbnail.enabled !== 'boolean') {
        return res.status(400).json({ error: '缩略图开关取值无效' })
      }
    }
    // 注册设置与遗留 site.register / site.inviteCodeRequired 双向镜像，兼容旧读取方
    if (body.registration) {
      const mode = body.registration.mode
      if (mode !== undefined && !['direct', 'verify_code', 'invite_code'].includes(mode)) {
        return res.status(400).json({ error: '注册方式仅支持 直接注册 / 邮箱验证码 / 邀请码' })
      }
      const legacyRegister = body.registration.enabled !== false
      const legacyInvite = mode === 'invite_code'
      if (body.site && typeof body.site === 'object') {
        // 随整单保存：镜像值并入 site 对象，避免 $set 出现 site 与 site.register 路径冲突
        body.site.register = legacyRegister
        body.site.inviteCodeRequired = legacyInvite
      } else {
        // 仅保存注册设置：走点路径更新，避免用空对象覆盖整个 site 子文档
        body['site.register'] = legacyRegister
        body['site.inviteCodeRequired'] = legacyInvite
      }
    } else if (body.site && (body.site.register !== undefined || body.site.inviteCodeRequired !== undefined)) {
      body.registration = {
        ...(body.registration || {}),
        enabled: body.site.register !== false,
        ...(body.site.inviteCodeRequired !== undefined
          ? { mode: body.site.inviteCodeRequired ? 'invite_code' : 'verify_code' }
          : {})
      }
    }
    await Config.findOneAndUpdate({}, { $set: body }, { new: true, upsert: true })
    res.status(200).json({ message: '站点配置保存成功' })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 即时切换默认上传存储源（游客与未分组用户立即生效）
router.patch('/config/default-source', auth, checkRole(['admin']), async (req, res) => {
  try {
    const { sourceId, applyToSelf } = req.body
    const config = await Config.findOne()
    const sources = (config && config.storage && config.storage.sources) || []
    const source = sources.find(s => s.id === sourceId && s.enabled)
    if (!source) {
      return res.status(400).json({ error: '目标存储源不存在或未启用' })
    }
    if (source.type === 'notion') {
      return res.status(400).json({ error: '该存储源类型已下线，请切换为其他存储源' })
    }
    config.storage.defaultSourceId = source.id
    // 同步遗留单存储字段，兼容旧读取路径（与整单保存一致）
    config.storage.type = source.type
    if (source[source.type] && typeof source[source.type] === 'object') {
      config.storage[source.type] = source[source.type]
    }
    await config.save()
    // 切换者本人解除存储组绑定，使新默认源对其即时生效
    let selfDetached = false
    if (applyToSelf && req.user.storageGroupId) {
      req.user.storageGroupId = null
      await req.user.save()
      selfDetached = true
    }
    res.json({
      message: '默认存储源已切换',
      source: { id: source.id, name: source.name, type: source.type },
      selfDetached
    })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// ===== Notion 同步配置 =====

const maskToken = (token) => {
  if (!token) return ''
  if (token.length <= 8) return '****'
  return `${token.slice(0, 4)}****${token.slice(-4)}`
}

// 读取 Notion 配置（token 脱敏返回）
router.get('/notion-config', auth, checkRole(['admin']), async (req, res) => {
  try {
    const config = await Config.findOne()
    const notion = config?.notion || {}
    res.json({
      enabled: !!notion.enabled,
      databaseId: notion.databaseId || '',
      tokenMasked: maskToken(notion.token),
      hasToken: !!notion.token,
      lastCheckAt: notion.lastCheckAt || null,
      lastCheckOk: notion.lastCheckOk ?? null,
      lastCheckError: notion.lastCheckError || ''
    })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 保存 Notion 配置（enabled 与凭据分步：凭据经测试接口校验）
router.put('/notion-config', auth, checkRole(['admin']), async (req, res) => {
  try {
    const { enabled, token, databaseId } = req.body
    const $set = {}
    if (enabled !== undefined) $set['notion.enabled'] = !!enabled
    if (token !== undefined) {
      const trimmed = String(token).trim()
      if (trimmed) {
        $set['notion.token'] = trimmed
        $set['notion.lastCheckOk'] = null
        $set['notion.lastCheckError'] = ''
        $set['notion.lastCheckAt'] = null
      }
    }
    if (databaseId !== undefined) {
      const trimmed = String(databaseId).trim()
      if (trimmed) {
        $set['notion.databaseId'] = trimmed
        $set['notion.lastCheckOk'] = null
        $set['notion.lastCheckError'] = ''
        $set['notion.lastCheckAt'] = null
      }
    }
    if (Object.keys($set).length === 0) {
      return res.status(400).json({ error: '没有可保存的配置项' })
    }
    await Config.findOneAndUpdate({}, { $set }, { upsert: true })
    res.json({ message: 'Notion 配置已保存，请测试连接' })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 测试 Notion 连接（校验 Token 与数据库可达性并回写状态）
router.post('/notion/test', auth, checkRole(['admin']), async (req, res) => {
  try {
    const result = await checkConnection(req.body || {})
    if (!result.ok) {
      return res.status(400).json({ error: result.error })
    }
    res.json({ message: result.message })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 自动创建缺失属性列（title 列重命名为「文件名」）
router.post('/notion/create-columns', auth, checkRole(['admin']), async (req, res) => {
  try {
    const config = await Config.findOne()
    const ctx = getNotionContext(config)
    if (!ctx.ready) {
      return res.status(400).json({ error: ctx.error })
    }
    try {
      const result = await ensureDatabaseColumns(ctx)
      res.json(result)
    } catch (error) {
      res.status(502).json({ error: `创建属性列失败：${error.message}` })
    }
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// Google 相册接入配置（凭据加密存储，读取只回显状态）
router.get('/google-photos-config', auth, checkRole(['admin']), async (req, res) => {
  try {
    const config = await Config.findOne()
    const gp = config?.googlePhotos || {}
    res.json({
      enabled: !!gp.enabled,
      mode: gp.mode === 'password' ? 'password' : 'cookie',
      email: gp.email || '',
      hasPassword: !!gp.password,
      hasCookie: !!gp.cookieText,
      cookieAt: gp.cookieAt || null,
      status: gp.status || '',
      lastError: gp.lastError || '',
      lastLoginAt: gp.lastLoginAt || null
    })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 保存 Google 相册基础配置（Cookie/密码密文落库）
router.put('/google-photos-config', auth, checkRole(['admin']), async (req, res) => {
  try {
    const { enabled, mode, email, password, cookieText } = req.body
    const $set = {}
    if (enabled !== undefined) $set['googlePhotos.enabled'] = !!enabled
    if (mode !== undefined) {
      if (!['cookie', 'password'].includes(mode)) {
        return res.status(400).json({ error: '接入模式仅支持 cookie / password' })
      }
      $set['googlePhotos.mode'] = mode
    }
    if (email !== undefined) $set['googlePhotos.email'] = String(email || '').trim()
    if (password !== undefined) {
      const value = String(password)
      if (value) $set['googlePhotos.password'] = encryptSecret(value)
      else $set['googlePhotos.password'] = ''
    }
    if (cookieText !== undefined) {
      const trimmed = String(cookieText || '').trim()
      if (trimmed) {
        const parsed = parseCookieText(trimmed)
        if (parsed.error) return res.status(400).json({ error: parsed.error })
        $set['googlePhotos.cookieText'] = encryptSecret(trimmed)
        $set['googlePhotos.cookieAt'] = new Date()
      } else {
        $set['googlePhotos.cookieText'] = ''
        $set['googlePhotos.cookieAt'] = null
      }
    }
    if (Object.keys($set).length === 0) {
      return res.status(400).json({ error: '没有可保存的配置项' })
    }
    await Config.findOneAndUpdate({}, { $set }, { upsert: true })
    res.json({ message: 'Google 相册配置已保存' })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 测试登录态：cookie 模式校验 Cookie 可达性；password 模式走无头浏览器登录并保存会话
router.post('/google-photos/test', auth, checkRole(['admin']), async (req, res) => {
  try {
    const body = req.body || {}
    const config = await Config.findOne()
    const gp = config?.googlePhotos || {}
    const mode = ['cookie', 'password'].includes(body.mode)
      ? body.mode
      : (gp.mode === 'password' ? 'password' : 'cookie')
    let result
    if (mode === 'password') {
      const email = String(body.email ?? gp.email ?? '').trim()
      const password = body.password !== undefined ? String(body.password) : decryptSecret(gp.password || '')
      result = await loginWithPassword({ email, password })
      const $set = {
        'googlePhotos.email': email,
        'googlePhotos.status': result.status,
        'googlePhotos.lastError': result.ok ? '' : result.error,
        'googlePhotos.lastLoginAt': new Date()
      }
      if (result.ok) {
        // 登录成功的会话即为可用 Cookie，落库后抓取与下载链路直接复用
        $set['googlePhotos.cookieText'] = encryptSecret(JSON.stringify(result.cookies))
        $set['googlePhotos.cookieAt'] = new Date()
      } else if (password) {
        $set['googlePhotos.password'] = encryptSecret(password)
      }
      await Config.findOneAndUpdate({}, { $set }, { upsert: true })
    } else {
      // cookie 模式：请求可携带新 Cookie，先解析入库再校验
      const trimmed = String(body.cookieText ?? '').trim()
      if (trimmed) {
        const parsed = parseCookieText(trimmed)
        if (parsed.error) return res.status(400).json({ error: parsed.error })
        await Config.findOneAndUpdate({}, { $set: {
          'googlePhotos.cookieText': encryptSecret(trimmed),
          'googlePhotos.cookieAt': new Date()
        } }, { upsert: true })
      }
      result = await validateSession()
      await Config.findOneAndUpdate({}, { $set: {
        'googlePhotos.status': result.status,
        'googlePhotos.lastError': result.ok ? '' : result.error,
        'googlePhotos.lastLoginAt': new Date()
      } }, { upsert: true })
    }
    if (!result.ok) {
      return res.status(400).json({ error: result.error, status: result.status })
    }
    res.json({ message: result.message || 'Google 相册登录态有效', status: 'ok' })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 存储源连接测试：保存前验证凭证与连通性
router.post('/storage/test', auth, checkRole(['admin']), async (req, res) => {
  try {
    const { source } = req.body
    if (!source || !source.type) {
      return res.status(400).json({ error: '缺少存储源或类型' })
    }
    const required = STORAGE_REQUIRED[source.type]
    if (!required) {
      return res.status(400).json({ error: `不支持测试的存储类型：${source.type}` })
    }
    const cfg = source[source.type] || {}
    const missing = required.filter(key => cfg[key] === undefined || cfg[key] === null || cfg[key] === '')
    if (missing.length > 0) {
      return res.status(400).json({ error: `存储源缺少必填项：${missing.join('、')}` })
    }
    const message = await testStorageSource(source)
    res.json({ success: true, message })
  } catch (err) {
    res.status(err.statusCode || 500).json({ error: err.message })
  }
})

// 上传水印图片
router.post('/upload-watermark', auth, checkRole(['admin']), upload.single('image'), async (req, res) => {
  try {
    const { file } = req
    if (!file) {
      return res.status(400).json({ error: '请选择要上传的图片' })
    }
    // 确保水印目录存在
    await fs.mkdir(path.join('uploads', 'watermarks'), { recursive: true })
    // 生成水印文件名
    const watermarkFilename = `watermark_${Date.now()}.png`
    const watermarkPath = path.join('uploads', 'watermarks', watermarkFilename)
    // 处理水印图片
    await sharp(file.path)
      .resize(200) // 限制水印大小
      .png() // 转换为PNG格式以支持透明度
      .toFile(watermarkPath)
    // 删除临时文件
    await fs.unlink(file.path)
    const relativePath = `/uploads/watermarks/${watermarkFilename}`
    // 更新配置中的水印图片路径
    await Config.findOneAndUpdate({}, { 'watermark.image.path': relativePath }, { upsert: true })
    res.json({ path: relativePath })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// ===== 本地代理服务配置 =====

const PROXY_CONTROLLER = process.env.PROXY_CONTROLLER_URL || 'http://127.0.0.1:9090'

// 渲染 mihomo 配置（订阅经 proxy-providers 拉取，组名固定 PROXY，组内始终含 DIRECT 兜底）
const renderMihomoConfig = (subscribeUrl, secret) => {
  const provider = subscribeUrl
    ? `  airport:\n    type: http\n    url: "${subscribeUrl}"\n    interval: 3600\n    path: ./providers/airport.yaml\n    health-check:\n      enable: true\n      url: http://www.gstatic.com/generate_204\n      interval: 300\n`
    : ''
  const groups = subscribeUrl
    ? `proxy-groups:\n  - name: PROXY\n    type: select\n    proxies: [DIRECT]\n    use: [airport]\n`
    : `proxy-groups:\n  - name: PROXY\n    type: select\n    proxies: [DIRECT]\n`
  return [
    'mixed-port: 7890',
    'allow-lan: true',
    'mode: rule',
    'log-level: info',
    `external-controller: 0.0.0.0:9090`,
    secret ? `secret: "${secret}"` : '',
    'dns:\n  enable: true\n  ipv6: false',
    provider ? `proxy-providers:\n${provider}` : '',
    groups,
    'rules:\n  - MATCH,PROXY',
    ''
  ].filter(line => line !== '').join('\n')
}

const proxyControllerHeaders = () => {
  const secret = process.env.PROXY_SECRET
  return secret ? { Authorization: `Bearer ${secret}` } : {}
}

// 将配置推送到本地代理服务（失败区分：连接不可达 vs 配置被拒）
const reloadProxyService = async (yamlPayload) => {
  try {
    const resp = await fetch(`${PROXY_CONTROLLER}/configs?force=true`, {
      method: 'PUT',
      headers: { ...proxyControllerHeaders(), 'Content-Type': 'application/json' },
      body: JSON.stringify({ path: './config.yaml', payload: yamlPayload }),
      signal: AbortSignal.timeout(8000)
    })
    if (!resp.ok) {
      const text = await resp.text()
      return { ok: false, unreachable: false, error: `代理服务拒绝配置(${resp.status}): ${text.slice(0, 200)}` }
    }
    return { ok: true }
  } catch (error) {
    if (error.name === 'AbortError') {
      return { ok: false, unreachable: false, error: '代理服务响应超时' }
    }
    return { ok: false, unreachable: true, error: `代理服务不可达：${error.message}` }
  }
}

// 探测代理地址是否支持 HTTP CONNECT 隧道（Telegram 等 HTTPS 出站依赖此能力）
const probeConnect = (proxyAddr) => new Promise((resolve) => {
  let target
  try {
    target = new URL(proxyAddr)
  } catch {
    return resolve({ ok: false, error: '代理地址格式无效，应形如 http://proxy:7890' })
  }
  const isTls = target.protocol === 'https:'
  const port = Number(target.port || (isTls ? 443 : 80))
  const mod = isTls ? https : http
  const req = mod.request({
    host: target.hostname,
    port,
    method: 'CONNECT',
    path: 'api.telegram.org:443',
    headers: { Host: 'api.telegram.org:443' },
    timeout: 6000
  })
  const fail = (error) => resolve({ ok: false, error })
  req.on('connect', (resp, socket) => {
    socket.destroy()
    if (resp.statusCode === 200) {
      resolve({ ok: true })
    } else {
      fail(`CONNECT 被代理拒绝（HTTP ${resp.statusCode}），该地址大概率是网站反代而非标准 HTTP 代理`)
    }
  })
  req.on('response', (resp) => {
    fail(`代理对 CONNECT 返回 HTTP ${resp.statusCode}，该地址不支持隧道，应填标准代理地址（形如 http://proxy:7890）`)
  })
  req.on('timeout', () => { req.destroy(); fail('CONNECT 探测超时') })
  req.on('error', (error) => {
    const hint = /altnames|certificate/i.test(error.message)
      ? '该地址返回的证书与隧道目标不符，通常是填了网站反代而非标准 HTTP 代理'
      : error.message
    fail(`CONNECT 探测失败：${hint}`)
  })
  req.end()
})

// 读取代理配置
router.get('/proxy-config', auth, checkRole(['admin']), async (req, res) => {
  try {
    const config = await Config.findOne()
    res.json({ proxy: config?.proxy || null })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 保存代理配置并热加载到本地代理服务
router.put('/proxy-config', auth, checkRole(['admin']), async (req, res) => {
  try {
    const { enabled, subscribeUrl, fallbackDirect, localAddress } = req.body
    const trimmedUrl = subscribeUrl ? String(subscribeUrl).trim() : ''
    if (trimmedUrl && !/^https?:\/\//i.test(trimmedUrl)) {
      return res.status(400).json({ error: '订阅地址须为 http:// 或 https:// 链接' })
    }
    const nextProxy = {
      enabled: enabled !== false,
      subscribeUrl: trimmedUrl,
      fallbackDirect: !!fallbackDirect,
      localAddress: localAddress || 'http://proxy:7890'
    }
    if (nextProxy.enabled && trimmedUrl) {
      const yaml = renderMihomoConfig(trimmedUrl, process.env.PROXY_SECRET || '')
      const reload = await reloadProxyService(yaml)
      if (!reload.ok && !reload.unreachable) {
        return res.status(400).json({ error: reload.error })
      }
      await Config.findOneAndUpdate({}, {
        $set: {
          proxy: {
            ...nextProxy,
            lastReloadAt: new Date(),
            lastTestResult: reload.ok ? { ok: true, at: new Date(), error: '' } : { ok: false, at: new Date(), error: reload.error }
          }
        }
      }, { upsert: true })
      return res.json({
        message: reload.ok ? '代理配置已保存并生效' : '代理配置已保存，代理服务未就绪，待其启动后自动拉取订阅',
        warning: reload.ok ? '' : reload.error
      })
    }
    await Config.findOneAndUpdate({}, { $set: { proxy: nextProxy } }, { upsert: true })
    res.json({ message: '代理配置已保存' })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 经本地代理做出口连通测试
router.post('/proxy/test', auth, checkRole(['admin']), async (req, res) => {
  try {
    const config = await Config.findOne()
    if (!config?.proxy?.enabled) {
      return res.status(400).json({ error: '本地代理未启用' })
    }
    // 先探测本地代理地址的 CONNECT 隧道能力（Telegram 上传走这里）
    const connect = config?.proxy?.localAddress
      ? await probeConnect(config.proxy.localAddress)
      : { ok: true }
    if (!connect.ok) {
      return res.status(400).json({ error: `代理地址 ${config.proxy.localAddress} 不可用：${connect.error}` })
    }
    const probeUrl = `https://www.gstatic.com/generate_204`
    const resp = await fetch(
      `${PROXY_CONTROLLER}/proxies/PROXY/delay?timeout=5000&url=${encodeURIComponent(probeUrl)}`,
      { headers: proxyControllerHeaders(), signal: AbortSignal.timeout(8000) }
    )
    if (!resp.ok) {
      const text = await resp.text()
      return res.status(400).json({ error: `代理探测失败(${resp.status}): ${text.slice(0, 200)}` })
    }
    const data = await resp.json()
    const result = { ok: true, delay: data.delay, connectOk: true, at: new Date() }
    await Config.findOneAndUpdate({}, { $set: { 'proxy.lastTestResult': result } }, { upsert: true })
    res.json({ message: `代理出口连通正常，隧道与延迟均可用（延迟 ${data.delay}ms）`, result })
  } catch ({ message }) {
    res.status(500).json({ error: `代理探测失败：${message}` })
  }
})

export default router 