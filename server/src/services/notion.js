import fs from 'fs/promises'
import { Config } from '../models/Config.js'
import { Image } from '../models/Image.js'
import { NotionSync } from '../models/NotionSync.js'
import { NotionStoredFile } from '../models/NotionStoredFile.js'

const NOTION_API = process.env.NOTION_API_BASE || 'https://api.notion.com/v1'
const NOTION_VERSION = '2022-06-28'
const TAG_LIMIT = 100
const TAG_NAME_LIMIT = 100

const notionFetch = async (path, { method = 'POST', body, token }) => {
  const send = () => fetch(`${NOTION_API}${path}`, {
    method,
    headers: {
      Authorization: `Bearer ${token}`,
      'Notion-Version': NOTION_VERSION,
      'Content-Type': 'application/json'
    },
    body: JSON.stringify(body),
    signal: AbortSignal.timeout(15000)
  })
  let resp = await send()
  if (resp.status === 429) {
    await new Promise(resolve => setTimeout(resolve, 1000))
    resp = await send()
  }
  const text = await resp.text()
  let data = {}
  try {
    data = JSON.parse(text)
  } catch {
    data = { message: text.slice(0, 300) }
  }
  if (!resp.ok) {
    const error = new Error(data.message || `Notion API HTTP ${resp.status}`)
    error.status = resp.status
    throw error
  }
  return data
}

const richText = (content) => [{ type: 'text', text: { content: String(content).slice(0, 2000) } }]

// 上传时间统一按北京时间（+08:00）口径写入
const toBeijingIso = (value) => {
  const ms = value instanceof Date ? value.getTime() : Number(value)
  if (Number.isNaN(ms)) return null
  return `${new Date(ms + 8 * 3600 * 1000).toISOString().replace('Z', '+08:00')}`
}

export const buildProperties = (image, siteUrl = '', schema = null) => {
  const properties = {}
  // title 列跟随数据库实际列名（如「文件名」被改过），schema 缺列时该字段自动跳过
  const titleKey = (schema && schema.titleProp) || '文件名'
  const put = (key, value) => {
    if (!schema || schema.all.has(key)) properties[key] = value
  }
  properties[titleKey] = { title: richText(image.name || image.filename || '未命名图片') }

  const rawUrl = image.url || ''
  const fullUrl = /^https?:\/\//i.test(rawUrl)
    ? rawUrl
    : `${String(siteUrl).replace(/\/+$/, '')}${rawUrl}`
  if (fullUrl) {
    put('链接', { url: fullUrl })
  }

  const seen = new Set()
  const tags = []
  for (const raw of Array.isArray(image.tags) ? image.tags : []) {
    const name = String(raw).trim().slice(0, TAG_NAME_LIMIT)
    if (!name) continue
    const key = name.toLowerCase()
    if (seen.has(key)) continue
    seen.add(key)
    tags.push(name)
    if (tags.length >= TAG_LIMIT) break
  }
  if (tags.length > 0) {
    put('标签', { multi_select: tags.map(name => ({ name })) })
  }

  if (image.album && image.album.name) {
    put('相册', { select: { name: String(image.album.name).slice(0, 100) } })
  }
  if (image.type) {
    put('存储类型', { select: { name: String(image.type) } })
  }
  if (typeof image.size === 'number') {
    put('大小(MB)', { number: Math.round((image.size / 1048576) * 100) / 100 })
  }
  const start = toBeijingIso(image.date)
  if (start) {
    put('上传时间', { date: { start } })
  }
  if (image.user && image.user.username) {
    put('上传者', { select: { name: String(image.user.username) } })
  }
  if (image.remarks) {
    put('备注', { rich_text: richText(image.remarks) })
  }
  if (image.md5) {
    put('MD5', { rich_text: richText(image.md5) })
  }
  return properties
}

const saveSync = async (imageId, patch) => {
  await NotionSync.findOneAndUpdate(
    { image: imageId },
    { $set: { ...patch, pushedAt: new Date() } },
    { upsert: true }
  )
}

// ==================== 数据库 Schema ====================

// 标准属性列定义：自动创建与建库指引共用
export const NOTION_COLUMN_DEFS = [
  { name: '文件名', type: 'title' },
  { name: '文件', type: 'files' },
  { name: '链接', type: 'url' },
  { name: '标签', type: 'multi_select' },
  { name: '相册', type: 'select' },
  { name: '存储类型', type: 'select' },
  { name: '大小(MB)', type: 'number', number: { format: 'number' } },
  { name: '上传时间', type: 'date' },
  { name: '上传者', type: 'select' },
  { name: '备注', type: 'rich_text' },
  { name: 'MD5', type: 'rich_text' }
]

const schemaCache = new Map()
const SCHEMA_TTL_MS = 10 * 60 * 1000

export const invalidateDatabaseSchema = (databaseId) => {
  if (databaseId) schemaCache.delete(databaseId)
}

// 读取数据库实际属性结构（缓存 10 分钟）：title 列名、files 列名、全部列名
const fetchDatabaseSchema = async ({ token, databaseId }, force = false) => {
  const key = String(databaseId)
  if (!force) {
    const hit = schemaCache.get(key)
    if (hit && Date.now() - hit.at < SCHEMA_TTL_MS) return hit
  }
  const db = await notionFetch(`/databases/${databaseId}`, { method: 'GET', token })
  const props = db.properties || {}
  let titleProp = null
  const filesProps = []
  const all = new Set(Object.keys(props))
  for (const [name, def] of Object.entries(props)) {
    if (def && def.type === 'title' && !titleProp) titleProp = name
    if (def && def.type === 'files') filesProps.push(name)
  }
  const schema = { at: Date.now(), titleProp, filesProps, all }
  schemaCache.set(key, schema)
  return schema
}

export const getDatabaseSchema = (ctx) => fetchDatabaseSchema(ctx)

// 自动创建缺失属性列；已有 title 列若名不同则重命名为「文件名」（幂等）
export const ensureDatabaseColumns = async ({ token, databaseId }) => {
  const schema = await fetchDatabaseSchema({ token, databaseId }, true)
  const properties = {}
  const created = []
  const renamed = []

  const titleDef = NOTION_COLUMN_DEFS.find(d => d.type === 'title')
  if (schema.titleProp && schema.titleProp !== titleDef.name) {
    properties[schema.titleProp] = { name: titleDef.name, title: {} }
    renamed.push(`${schema.titleProp} → ${titleDef.name}`)
  } else if (!schema.titleProp) {
    properties[titleDef.name] = { title: {} }
    created.push(titleDef.name)
  }

  for (const def of NOTION_COLUMN_DEFS) {
    if (def.type === 'title') continue
    if (schema.all.has(def.name)) continue
    properties[def.name] = { [def.type]: def.type === 'number' ? { format: 'number' } : {} }
    created.push(def.name)
  }

  if (Object.keys(properties).length === 0) {
    invalidateDatabaseSchema(databaseId)
    return { ok: true, created, renamed, message: '属性列已齐全' }
  }

  await notionFetch(`/databases/${databaseId}`, {
    method: 'PATCH',
    body: { properties },
    token
  })
  invalidateDatabaseSchema(databaseId)
  const parts = []
  if (created.length > 0) parts.push(`新建 ${created.length} 列`)
  if (renamed.length > 0) parts.push(`重命名 ${renamed.length} 列`)
  return { ok: true, created, renamed, message: parts.join('，') }
}

// 有映射则更新既有 page，否则创建新行；page 被外部删除时自动重建
export const pushImage = async (image, { token, databaseId, siteUrl }) => {
  const schema = await getDatabaseSchema({ token, databaseId }).catch(() => null)
  const properties = buildProperties(image, siteUrl, schema)
  const sync = await NotionSync.findOne({ image: image._id })

  if (sync && sync.pageId) {
    try {
      const page = await notionFetch(`/pages/${sync.pageId}`, {
        method: 'PATCH',
        body: { properties },
        token
      })
      await saveSync(image._id, { pageId: page.id || sync.pageId, status: 'synced', lastError: '' })
      return { ok: true, pageId: page.id || sync.pageId, updated: true }
    } catch (error) {
      if (error.status !== 404) {
        await saveSync(image._id, { status: 'failed', lastError: error.message })
        throw error
      }
      // Notion 页面已被手动删除：清除映射后重建
      sync.pageId = ''
      await sync.save()
    }
  }

  try {
    const page = await notionFetch('/pages', {
      body: { parent: { database_id: databaseId }, properties },
      token
    })
    await saveSync(image._id, { pageId: page.id, status: 'synced', lastError: '' })
    return { ok: true, pageId: page.id, created: true }
  } catch (error) {
    await saveSync(image._id, { status: 'failed', lastError: error.message })
    throw error
  }
}

export const getNotionContext = (config) => {
  const notion = config && config.notion
  if (!notion || !notion.token || !notion.databaseId) {
    return { ready: false, error: '请先在配置页填写 Notion Token 与 Database ID' }
  }
  if (notion.lastCheckOk === false) {
    return { ready: false, error: `Notion 凭据未通过校验：${notion.lastCheckError || '请重新测试连接'}` }
  }
  return {
    ready: true,
    token: notion.token,
    databaseId: notion.databaseId,
    siteUrl: config.site && config.site.url
  }
}

// 上传入库后的后台自动推送：跳过秒传记录，失败仅记录不阻塞
export const autoPush = async (imageId) => {
  try {
    const config = await Config.findOne()
    if (!config || !config.notion || !config.notion.enabled) return { skipped: true, reason: 'disabled' }
    const ctx = getNotionContext(config)
    if (!ctx.ready) return { skipped: true, reason: ctx.error }
    const image = await Image.findById(imageId).populate('album', 'name').populate('user', 'username')
    if (!image) return { skipped: true, reason: 'image-not-found' }
    return await pushImage(image, ctx)
  } catch (error) {
    console.error(`Notion auto push failed (${imageId}):`, error.message)
    return { ok: false, error: error.message }
  }
}

// 连通性校验：读取目标数据库并回写校验状态
export const checkConnection = async ({ token, databaseId }) => {
  const before = await Config.findOne()
  const targetToken = token !== undefined ? token : (before?.notion?.token || '')
  const targetDb = databaseId !== undefined ? databaseId : (before?.notion?.databaseId || '')
  if (!targetToken || !targetDb) {
    return { ok: false, error: 'Token 与 Database ID 均不能为空' }
  }
  try {
    await notionFetch(`/databases/${targetDb}`, { method: 'GET', token: targetToken })
    await Config.findOneAndUpdate({}, {
      $set: {
        'notion.token': targetToken,
        'notion.databaseId': targetDb,
        'notion.lastCheckAt': new Date(),
        'notion.lastCheckOk': true,
        'notion.lastCheckError': ''
      }
    }, { upsert: true })
    return { ok: true, message: 'Notion 连接成功，自动同步已可用' }
  } catch (error) {
    let hint = error.message
    if (error.status === 401 || error.status === 403) {
      hint = 'Token 无效或无权限，请检查 Integration Token'
    } else if (error.status === 404) {
      hint = '数据库不存在或未授权给该 Integration，请在数据库右上角 … → Connections 中添加集成'
    }
    await Config.findOneAndUpdate({}, {
      $set: {
        'notion.token': targetToken,
        'notion.databaseId': targetDb,
        'notion.lastCheckAt': new Date(),
        'notion.lastCheckOk': false,
        'notion.lastCheckError': hint
      }
    }, { upsert: true })
    return { ok: false, error: hint }
  }
}

// ==================== Notion 存储源 ====================

export const FILE_PROPERTY = '文件'

// 临时签名 URL 缓存：key = filePath，过期前 60s 主动刷新
const fileUrlCache = new Map()

export const invalidateNotionFileCache = (filePath) => {
  if (filePath) fileUrlCache.delete(filePath)
}

// 创建 File Upload → PUT 字节 → 完成确认 → 建存储页附文件 → upsert 映射
export const uploadFileToNotion = async ({ filePath, filename, contentType, sourcePath }) => {
  const config = await Config.findOne()
  const ctx = getNotionContext(config)
  if (!ctx.ready) throw new Error(ctx.error)
  const type = contentType || 'application/octet-stream'

  const schema = await getDatabaseSchema(ctx).catch(() => null)
  const titleKey = (schema && schema.titleProp) || '文件名'
  const filesKey = schema && schema.filesProps && schema.filesProps[0]
  if (schema && !filesKey) {
    throw new Error('数据库缺少 Files 类型属性，请在管理端 Notion 面板点「自动创建属性列」后再上传')
  }

  const created = await notionFetch('/file_uploads', {
    body: { filename, content_type: type },
    token: ctx.token
  })

  const buffer = await fs.readFile(sourcePath)
  const putResp = await fetch(created.upload_url, {
    method: 'PUT',
    headers: { 'Content-Type': type },
    body: buffer,
    signal: AbortSignal.timeout(120000)
  })
  if (!putResp.ok) {
    const text = await putResp.text().catch(() => '')
    throw new Error(`Notion 文件写入失败 HTTP ${putResp.status}${text ? `: ${text.slice(0, 200)}` : ''}`)
  }

  const completeResp = await fetch(created.complete_url, {
    method: 'POST',
    headers: { Authorization: `Bearer ${ctx.token}`, 'Notion-Version': NOTION_VERSION },
    signal: AbortSignal.timeout(30000)
  })
  if (!completeResp.ok) {
    const text = await completeResp.text().catch(() => '')
    throw new Error(`Notion 上传确认失败 HTTP ${completeResp.status}${text ? `: ${text.slice(0, 200)}` : ''}`)
  }

  let page
  try {
    page = await notionFetch('/pages', {
      body: {
        parent: { database_id: ctx.databaseId },
        properties: {
          [titleKey]: { title: richText(filename) },
          [filesKey]: {
            files: [{ type: 'file_upload', file_upload: { id: created.id }, name: filename }]
          }
        }
      },
      token: ctx.token
    })
  } catch (error) {
    if (error.status === 400) {
      throw new Error(`数据库属性与结构不符，请在 Notion 面板点「自动创建属性列」核对：${error.message}`)
    }
    throw error
  }

  const stored = await NotionStoredFile.findOneAndUpdate(
    { filePath },
    {
      $set: {
        pageId: page.id,
        fileUploadId: created.id,
        filename,
        notionFileKey: `${page.id}:${filename}`
      }
    },
    { upsert: true, new: true }
  )
  invalidateNotionFileCache(filePath)
  return { pageId: page.id, fileUploadId: created.id, storedId: stored._id }
}

// 解析稳定链接 → 当前有效的 Notion 临时 URL（带内存缓存）
export const getNotionFileTarget = async (filePath) => {
  const hit = fileUrlCache.get(filePath)
  if (hit && hit.expiresAt > Date.now()) {
    return { url: hit.url, cached: true }
  }
  const stored = await NotionStoredFile.findOne({ filePath })
  if (!stored) return null
  const config = await Config.findOne()
  const ctx = getNotionContext(config)
  if (!ctx.ready) throw new Error(ctx.error)

  // 外链文件地址固定，直接 302
  if (stored.sourceUrl) {
    fileUrlCache.set(filePath, { url: stored.sourceUrl, expiresAt: Date.now() + 30 * 60000 })
    return { url: stored.sourceUrl, cached: false }
  }

  let page
  try {
    page = await notionFetch(`/pages/${stored.pageId}`, { method: 'GET', token: ctx.token })
  } catch (error) {
    if (error.status === 404) {
      throw Object.assign(new Error('Notion 文件不存在或已被移除'), { status: 410 })
    }
    throw error
  }

  // 正文图片块：按块回查最新签名地址
  if (stored.blockId) {
    let cursor = null
    for (let round = 0; round < 5; round++) {
      let data
      try {
        data = await queryPageBlocks({ pageId: stored.pageId, cursor })
      } catch (error) {
        if (error.status === 404) {
          throw Object.assign(new Error('Notion 文件不存在或已被移除'), { status: 410 })
        }
        throw error
      }
      const block = (data.results || []).find(b => b.id === stored.blockId)
      const img = block && block.image
      const url = img && ((img.type === 'file' && img.file?.url) || (img.type === 'external' && img.external?.url))
      if (url) {
        const expiry = img.type === 'file' && img.file.expiry_time
          ? Date.parse(img.file.expiry_time)
          : Date.now() + 30 * 60000
        const expiresAt = Math.max(Date.now() + 60000, expiry - 60000)
        fileUrlCache.set(filePath, { url, expiresAt })
        return { url, cached: false }
      }
      if (!data.hasMore || !data.cursor) break
      cursor = data.cursor
    }
    throw Object.assign(new Error('Notion 文件不存在或已被移除'), { status: 410 })
  }

  const schema = await getDatabaseSchema(ctx).catch(() => null)
  const filesKey = (schema && schema.filesProps && schema.filesProps[0]) || FILE_PROPERTY
  const files = (page.properties && page.properties[filesKey] && page.properties[filesKey].files) || []
  const item = files.find(f => f.name === stored.filename) ||
    files.find(f => (f.type === 'file' && f.file && f.file.url) || (f.type === 'external' && f.external && f.external.url))
  if (!item) {
    throw Object.assign(new Error('Notion 文件不存在或已被移除'), { status: 410 })
  }
  const target = item.type === 'external' ? item.external : item.file
  const expiry = target.expiry_time ? Date.parse(target.expiry_time) : Date.now() + 5 * 60000
  const expiresAt = Math.max(Date.now() + 60000, expiry - 60000)
  fileUrlCache.set(filePath, { url: target.url, expiresAt })
  return { url: target.url, cached: false }
}

// 删除存储页（Notion 归档进回收站）
export const deleteNotionPage = async (pageId) => {
  const config = await Config.findOne()
  const ctx = getNotionContext(config)
  if (!ctx.ready) throw new Error(ctx.error)
  await notionFetch(`/pages/${pageId}`, { method: 'DELETE', token: ctx.token })
}

// 删除单个存储文件：同页仍有其它文件时定向移除（属性列条目 / 正文图块），仅剩该文件时归档整页
export const removeNotionStoredFile = async (stored) => {
  const siblings = await NotionStoredFile.countDocuments({
    pageId: stored.pageId,
    _id: { $ne: stored._id }
  })
  if (siblings === 0) {
    try {
      await deleteNotionPage(stored.pageId)
    } catch (error) {
      if (error.status !== 404) throw error
    }
    return { archived: true }
  }

  const config = await Config.findOne()
  const ctx = getNotionContext(config)
  if (!ctx.ready) throw new Error(ctx.error)

  if (stored.blockId) {
    try {
      await notionFetch(`/blocks/${stored.blockId}`, { method: 'DELETE', token: ctx.token })
    } catch (error) {
      if (error.status !== 404) throw error
    }
    return { archived: false }
  }

  const page = await notionFetch(`/pages/${stored.pageId}`, { method: 'GET', token: ctx.token })
  const schema = await getDatabaseSchema(ctx).catch(() => null)
  const keys = (schema && schema.filesProps) || [FILE_PROPERTY]
  const properties = {}
  for (const key of keys) {
    const files = page.properties && page.properties[key] && page.properties[key].files
    if (!Array.isArray(files) || files.length === 0) continue
    const next = files.filter(f => f.name !== stored.filename)
    if (next.length === files.length) continue
    // Notion files 列写回：file 用临时签名地址、external 用固定地址
    properties[key] = {
      files: next.map(f => f.type === 'external'
        ? { type: 'external', name: f.name, external: f.external }
        : { type: 'file', name: f.name, file: { url: f.file.url, expiry_time: f.file.expiry_time } })
    }
  }
  if (Object.keys(properties).length > 0) {
    try {
      await notionFetch(`/pages/${stored.pageId}`, { method: 'PATCH', body: { properties }, token: ctx.token })
    } catch (error) {
      if (error.status !== 404) throw error
    }
  }
  return { archived: false }
}

// 分页查询目标数据库（回填用）
export const queryNotionDatabase = async ({ cursor, pageSize = 50 }) => {
  const config = await Config.findOne()
  const ctx = getNotionContext(config)
  if (!ctx.ready) throw new Error(ctx.error)
  const body = { page_size: Math.min(Math.max(pageSize, 1), 100) }
  if (cursor) body.start_cursor = cursor
  const data = await notionFetch(`/databases/${ctx.databaseId}/query`, { body, token: ctx.token })
  return {
    results: data.results || [],
    hasMore: !!data.has_more,
    cursor: data.next_cursor || null
  }
}

// 读取页面正文块（回填用）
export const queryPageBlocks = async ({ pageId, cursor, pageSize = 100 }) => {
  const config = await Config.findOne()
  const ctx = getNotionContext(config)
  if (!ctx.ready) throw new Error(ctx.error)
  const qs = new URLSearchParams({ page_size: String(Math.min(Math.max(pageSize, 1), 100)) })
  if (cursor) qs.set('start_cursor', cursor)
  const data = await notionFetch(`/blocks/${pageId}/children?${qs}`, { method: 'GET', token: ctx.token })
  return {
    results: data.results || [],
    hasMore: !!data.has_more,
    cursor: data.next_cursor || null
  }
}
