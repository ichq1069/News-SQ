import express from 'express'
import mongoose from 'mongoose'
import { auth } from '../middleware/auth.js'
import { checkRole } from '../middleware/checkRole.js'
import { Album } from '../models/Album.js'
import { Image } from '../models/Image.js'
import { AlbumLinkView } from '../models/AlbumLinkView.js'
import { SHANGHAI_TZ, shanghaiDayRange } from '../utils/shanghaiTime.js'

const router = express.Router()

// 单次批量查询上限，超过时由调用方分片
export const MAX_BATCH_SIZE = 200

// days 参数只接受 7 / 30，缺省为 7；其它值返回 null 交由路由返回 400
export const parseDays = (raw) => {
  if (raw === undefined || raw === null || raw === '') return 7
  const days = Number(String(raw).trim())
  return days === 7 || days === 30 ? days : null
}

// linkIds：非空数组、正整数、单次不超过上限
export const normalizePositiveIntIds = (raw, limit = MAX_BATCH_SIZE) => {
  if (!Array.isArray(raw)) return { ok: false, error: 'linkIds 必须是数组' }
  if (raw.length > limit) return { ok: false, error: `linkIds 单次最多 ${limit} 个` }
  for (const value of raw) {
    if (typeof value !== 'number' || !Number.isInteger(value) || value <= 0) {
      return { ok: false, error: 'linkIds 元素必须是正整数' }
    }
  }
  return { ok: true, value: [...raw] }
}

// albumIds：非空字符串数组、单次不超过上限
export const normalizeAlbumIds = (raw, limit = MAX_BATCH_SIZE) => {
  if (!Array.isArray(raw)) return { ok: false, error: 'albumIds 必须是数组' }
  if (raw.length > limit) return { ok: false, error: `albumIds 单次最多 ${limit} 个` }
  for (const value of raw) {
    if (typeof value !== 'string' || !value.trim()) {
      return { ok: false, error: 'albumIds 元素必须是非空字符串' }
    }
  }
  return { ok: true, value: raw.map((value) => value.trim()) }
}

// 过滤掉非法 ObjectId，直接跳过而不是报错
export const filterValidObjectIds = (ids = []) => {
  const result = []
  for (const id of ids) {
    if (!mongoose.isValidObjectId(id)) continue
    try {
      result.push(new mongoose.Types.ObjectId(String(id)))
    } catch {
      // 非法 id 直接跳过
    }
  }
  return result
}

// 按北京自然日补齐零值日轴
export const buildDailySeries = (keys = [], rows = []) => {
  const counts = new Map()
  for (const row of rows) {
    const day = String(row?._id ?? row?.day ?? '')
    if (!day) continue
    const value = Number(row?.images ?? row?.count ?? 0) || 0
    counts.set(day, (counts.get(day) || 0) + value)
  }
  return keys.map((day) => ({ day, images: counts.get(day) || 0 }))
}

// 把 AlbumLinkView 的按 (linkId, dateKey) 聚合结果汇总成接口响应
export const summarizeAlbumViews = (rows = []) => {
  const grouped = new Map()
  for (const row of rows) {
    const linkId = Number(row?.linkId)
    if (!Number.isInteger(linkId) || linkId <= 0) continue
    let item = grouped.get(linkId)
    if (!item) {
      item = { linkId, count: 0, dayKeys: new Set(), firstAt: null, lastAt: null }
      grouped.set(linkId, item)
    }
    item.count += Number(row?.count) || 0
    if (row?.dateKey) item.dayKeys.add(String(row.dateKey))
    const firstAt = row?.firstAt ? new Date(row.firstAt) : null
    const lastAt = row?.lastAt ? new Date(row.lastAt) : null
    if (firstAt && !Number.isNaN(firstAt.getTime()) && (!item.firstAt || firstAt < item.firstAt)) {
      item.firstAt = firstAt
    }
    if (lastAt && !Number.isNaN(lastAt.getTime()) && (!item.lastAt || lastAt > item.lastAt)) {
      item.lastAt = lastAt
    }
  }
  return [...grouped.values()]
    .sort((a, b) => a.linkId - b.linkId)
    .map((item) => {
      let { firstAt, lastAt } = item
      // 历史数据可能出现 firstAt 略晚于 lastAt（两次 new Date() 分开取时）
      if (firstAt && lastAt && firstAt > lastAt) [firstAt, lastAt] = [lastAt, firstAt]
      return {
        linkId: item.linkId,
        count: item.count,
        days: item.dayKeys.size,
        dateKeys: [...item.dayKeys].sort(),
        firstAt,
        lastAt
      }
    })
}

// 相册总量 + 图片数映射，缺失相册由调用方过滤
export const mapAlbumStats = (albums = [], countRows = []) => {
  const counts = new Map()
  for (const row of countRows) {
    const id = String(row?._id ?? row?.albumId ?? '')
    if (!id) continue
    counts.set(id, Number(row?.imageCount ?? row?.count ?? 0) || 0)
  }
  return albums.map((album) => {
    const albumId = String(album?._id ?? album?.albumId ?? '')
    return {
      albumId,
      viewCount: Number(album?.viewCount) || 0,
      followerCount: Number(album?.followerCount) || 0,
      imageCount: counts.get(albumId) || 0
    }
  })
}

// GET /api/admin/unified/stats?days=7|30
router.get('/stats', auth, checkRole(['admin']), async (req, res) => {
  try {
    const days = parseDays(req.query?.days)
    if (days === null) return res.status(400).json({ error: 'days 仅支持 7 或 30' })

    const range = shanghaiDayRange(days)

    const [albums, images, storageRows, uploads, dailyRows] = await Promise.all([
      Album.countDocuments(),
      Image.countDocuments(),
      Image.aggregate([
        { $group: { _id: null, total: { $sum: '$size' } } }
      ]),
      Image.countDocuments({ date: { $gte: range.start, $lt: range.end } }),
      Image.aggregate([
        { $match: { date: { $gte: range.start, $lt: range.end } } },
        {
          $group: {
            _id: {
              $dateToString: {
                format: '%Y-%m-%d',
                date: '$date',
                timezone: SHANGHAI_TZ
              }
            },
            images: { $sum: 1 }
          }
        }
      ])
    ])

    res.json({
      albums,
      images,
      storageBytes: Number(storageRows?.[0]?.total) || 0,
      uploads,
      daily: buildDailySeries(range.keys, dailyRows),
      timezone: SHANGHAI_TZ
    })
  } catch (error) {
    console.error('统一统计接口失败:', error.message)
    res.status(500).json({ error: error.message || '统计失败' })
  }
})

// POST /api/admin/unified/album-views { linkIds: number[] }
router.post('/album-views', auth, checkRole(['admin']), async (req, res) => {
  try {
    const parsed = normalizePositiveIntIds(req.body?.linkIds)
    if (!parsed.ok) return res.status(400).json({ error: parsed.error })
    if (parsed.value.length === 0) return res.json({ items: [] })

    const rows = await AlbumLinkView.aggregate([
      { $match: { linkId: { $in: parsed.value } } },
      {
        $group: {
          _id: { linkId: '$linkId', dateKey: '$dateKey' },
          count: { $sum: '$count' },
          firstAt: { $min: '$firstAt' },
          lastAt: { $max: '$lastAt' }
        }
      },
      {
        $project: {
          _id: 0,
          linkId: '$_id.linkId',
          dateKey: '$_id.dateKey',
          count: 1,
          firstAt: 1,
          lastAt: 1
        }
      }
    ])

    res.json({ items: summarizeAlbumViews(rows) })
  } catch (error) {
    console.error('相册浏览统计失败:', error.message)
    res.status(500).json({ error: error.message || '相册浏览统计失败' })
  }
})

// POST /api/admin/unified/albums { albumIds: string[] }
router.post('/albums', auth, checkRole(['admin']), async (req, res) => {
  try {
    const parsed = normalizeAlbumIds(req.body?.albumIds)
    if (!parsed.ok) return res.status(400).json({ error: parsed.error })

    const objectIds = filterValidObjectIds(parsed.value)
    if (objectIds.length === 0) return res.json({ items: [] })

    const [albums, countRows] = await Promise.all([
      Album.find({ _id: { $in: objectIds } })
        .select('_id viewCount followerCount')
        .lean(),
      Image.aggregate([
        { $match: { album: { $in: objectIds } } },
        { $group: { _id: '$album', imageCount: { $sum: 1 } } }
      ])
    ])

    res.json({ items: mapAlbumStats(albums, countRows) })
  } catch (error) {
    console.error('相册总量统计失败:', error.message)
    res.status(500).json({ error: error.message || '相册总量统计失败' })
  }
})

export default router
