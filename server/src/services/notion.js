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

export const buildProperties = (image, siteUrl = '') => {
  const properties = {}
  properties['文件名'] = { title: richText(image.name || image.filename || '未命名图片') }

  const rawUrl = image.url || ''
  const fullUrl = /^https?:\/\//i.test(rawUrl)
    ? rawUrl
    : `${String(siteUrl).replace(/\/+$/, '')}${rawUrl}`
  if (fullUrl) {
    properties['链接'] = { url: fullUrl }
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
    properties['标签'] = { multi_select: tags.map(name => ({ name })) }
  }

  if (image.album && image.album.name) {
    properties['相册'] = { select: { name: String(image.album.name).slice(0, 100) } }
  }
  if (image.type) {
    properties['存储类型'] = { select: { name: String(image.type) } }
  }
  if (typeof image.size === 'number') {
    properties['大小(MB)'] = { number: Math.round((image.size / 1048576) * 100) / 100 }
  }
  const start = toBeijingIso(image.date)
  if (start) {
    properties['上传时间'] = { date: { start } }
  }
  if (image.user && image.user.username) {
    properties['上传者'] = { select: { name: String(image.user.username) } }
  }
  if (image.remarks) {
    properties['备注'] = { rich_text: richText(image.remarks) }
  }
  if (image.md5) {
    properties['MD5'] = { rich_text: richText(image.md5) }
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

// 有映射则更新既有 page，否则创建新行；page 被外部删除时自动重建
export const pushImage = async (image, { token, databaseId, siteUrl }) => {
  const properties = buildProperties(image, siteUrl)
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
