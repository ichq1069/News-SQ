import { Config } from '../models/Config.js'
import { Image } from '../models/Image.js'
import { NotionSync } from '../models/NotionSync.js'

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

// 画廊视图：分页查询 Notion 数据库中的图片行
export const listImages = async ({ token, databaseId, page = 1, limit = 30, search = '' }) => {
  const skip = Math.max(0, (Number(page) - 1) * Number(limit))
  const maxLimit = Math.min(Number(limit), 500)
  const schema = await fetchDatabaseSchema({ token, databaseId })
  const titleProp = schema.titleProp || '文件名'
  const filter = {}
  if (search && String(search).trim()) {
    const kw = String(search).trim()
    const or = []
    if (schema.all.has(titleProp)) or.push({ property: titleProp, title: { contains: kw } })
    if (schema.all.has('标签')) or.push({ property: '标签', multi_select: { contains: kw } })
    if (schema.all.has('备注')) or.push({ property: '备注', rich_text: { contains: kw } })
    if (or.length) filter.or = or
  }
  // Notion 仅支持 start_cursor 链式翻页，按需向前翻页取到目标区间
  const collected = []
  let cursor
  let done = false
  while (collected.length < skip + maxLimit && !done) {
    const body = {
      page_size: Math.min(100, skip + maxLimit - collected.length),
      filter: Object.keys(filter).length ? filter : undefined
    }
    if (cursor) body.start_cursor = cursor
    const data = await notionFetch(`/databases/${databaseId}/query`, {
      method: 'POST',
      body,
      token
    })
    collected.push(...(data.results || []))
    if (!data.has_more || !data.next_cursor) {
      done = true
    } else {
      cursor = data.next_cursor
    }
  }
  const results = collected.slice(skip, skip + maxLimit).map((row) => {
    const props = row.properties || {}
    const plain = (seg) => seg?.plain_text ?? seg?.text?.content ?? ''
    const text = (name) => {
      const p = props[name]
      if (!p) return ''
      if (p.title) return p.title.map(plain).join('')
      if (p.rich_text) return p.rich_text.map(plain).join('')
      if (p.url) return p.url
      if (p.select) return p.select?.name || ''
      if (p.multi_select) return p.multi_select.map((t) => t.name).join('、')
      if (p.date) return p.date?.start || ''
      if (typeof p.number === 'number') return p.number
      return ''
    }
    return {
      id: row.id,
      name: text(titleProp),
      link: text('链接'),
      tags: text('标签'),
      note: text('备注'),
      album: text('相册'),
      storageType: text('存储类型'),
      size: text('大小(MB)'),
      uploader: text('上传者'),
      uploadedAt: text('上传时间'),
      md5: text('MD5')
    }
  })
  const hasMore = done ? collected.length > skip + maxLimit : true
  return {
    images: results,
    total: hasMore ? skip + results.length + 1 : collected.length,
    hasMore
  }
}

