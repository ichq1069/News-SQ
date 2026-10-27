import test from 'node:test'
import assert from 'node:assert/strict'

import { auth } from '../src/middleware/auth.js'
import {
  parseDays,
  normalizePositiveIntIds,
  normalizeAlbumIds,
  filterValidObjectIds,
  buildDailySeries,
  summarizeAlbumViews,
  mapAlbumStats,
  MAX_BATCH_SIZE
} from '../src/routes/unified.js'

test('parseDays 仅接受 7 / 30，缺省 7', () => {
  assert.equal(parseDays(undefined), 7)
  assert.equal(parseDays(''), 7)
  assert.equal(parseDays('7'), 7)
  assert.equal(parseDays(30), 30)
  assert.equal(parseDays('30'), 30)
  assert.equal(parseDays('14'), null)
  assert.equal(parseDays('abc'), null)
  assert.equal(parseDays('0'), null)
})

test('normalizePositiveIntIds 校验数组、正整数与上限', () => {
  assert.deepEqual(normalizePositiveIntIds([1, 2, 3]), { ok: true, value: [1, 2, 3] })
  assert.deepEqual(normalizePositiveIntIds([]), { ok: true, value: [] })

  assert.equal(normalizePositiveIntIds('1,2').ok, false)
  assert.equal(normalizePositiveIntIds([0]).ok, false)
  assert.equal(normalizePositiveIntIds([-1]).ok, false)
  assert.equal(normalizePositiveIntIds([1.5]).ok, false)
  assert.equal(normalizePositiveIntIds(['1']).ok, false)

  const tooMany = Array.from({ length: MAX_BATCH_SIZE + 1 }, (_, index) => index + 1)
  assert.equal(normalizePositiveIntIds(tooMany).ok, false)
})

test('normalizeAlbumIds 校验数组、非空字符串与上限', () => {
  assert.deepEqual(normalizeAlbumIds(['a', ' b ']), { ok: true, value: ['a', 'b'] })
  assert.deepEqual(normalizeAlbumIds([]), { ok: true, value: [] })

  assert.equal(normalizeAlbumIds('abc').ok, false)
  assert.equal(normalizeAlbumIds(['']).ok, false)
  assert.equal(normalizeAlbumIds(['   ']).ok, false)
  assert.equal(normalizeAlbumIds([1]).ok, false)

  const tooMany = Array.from({ length: MAX_BATCH_SIZE + 1 }, (_, index) => String(index))
  assert.equal(normalizeAlbumIds(tooMany).ok, false)
})

test('filterValidObjectIds 跳过非法 id', () => {
  const valid = '507f1f77bcf86cd799439011'
  const result = filterValidObjectIds([valid, 'not-an-id', '', '123'])
  assert.equal(result.length, 1)
  assert.equal(String(result[0]), valid)
})

test('buildDailySeries 对日轴零填充并累加计数', () => {
  const keys = ['2026-10-25', '2026-10-26', '2026-10-27']
  const rows = [
    { _id: '2026-10-25', images: 2 },
    { _id: '2026-10-27', images: 5 },
    { _id: '2026-09-01', images: 99 }
  ]
  assert.deepEqual(buildDailySeries(keys, rows), [
    { day: '2026-10-25', images: 2 },
    { day: '2026-10-26', images: 0 },
    { day: '2026-10-27', images: 5 }
  ])
  assert.deepEqual(buildDailySeries(keys, []), [
    { day: '2026-10-25', images: 0 },
    { day: '2026-10-26', images: 0 },
    { day: '2026-10-27', images: 0 }
  ])
})

test('summarizeAlbumViews 按 linkId 汇总、days 去重、取首末时间', () => {
  const rows = [
    {
      linkId: 11,
      dateKey: '2026-10-26',
      count: 2,
      firstAt: new Date('2026-10-26T01:00:00Z'),
      lastAt: new Date('2026-10-26T03:00:00Z')
    },
    {
      linkId: 11,
      dateKey: '2026-10-26',
      count: 3,
      firstAt: new Date('2026-10-26T00:30:00Z'),
      lastAt: new Date('2026-10-26T04:00:00Z')
    },
    {
      linkId: 11,
      dateKey: '2026-10-27',
      count: 1,
      firstAt: new Date('2026-10-27T01:00:00Z'),
      lastAt: new Date('2026-10-27T02:00:00Z')
    },
    {
      linkId: 22,
      dateKey: '2026-10-27',
      count: 4,
      firstAt: new Date('2026-10-27T05:00:00Z'),
      lastAt: new Date('2026-10-27T05:00:00Z')
    }
  ]

  const items = summarizeAlbumViews(rows)
  assert.equal(items.length, 2)

  const first = items.find((item) => item.linkId === 11)
  assert.equal(first.count, 6)
  assert.equal(first.days, 2)
  assert.deepEqual(first.dateKeys, ['2026-10-26', '2026-10-27'])
  assert.equal(first.firstAt.toISOString(), '2026-10-26T00:30:00.000Z')
  assert.equal(first.lastAt.toISOString(), '2026-10-27T02:00:00.000Z')

  const second = items.find((item) => item.linkId === 22)
  assert.equal(second.count, 4)
  assert.equal(second.days, 1)
})

test('summarizeAlbumViews 修正 firstAt 晚于 lastAt 的历史数据', () => {
  const items = summarizeAlbumViews([
    {
      linkId: 33,
      dateKey: '2026-10-24',
      count: 1,
      firstAt: new Date('2026-10-24T11:55:20.594Z'),
      lastAt: new Date('2026-10-24T11:55:20.593Z')
    }
  ])

  assert.equal(items[0].firstAt.toISOString(), '2026-10-24T11:55:20.593Z')
  assert.equal(items[0].lastAt.toISOString(), '2026-10-24T11:55:20.594Z')
})

test('summarizeAlbumViews 空结果与非法行安全处理', () => {
  assert.deepEqual(summarizeAlbumViews([]), [])
  assert.deepEqual(summarizeAlbumViews([{ linkId: 'bad', count: 1 }]), [])
})

test('mapAlbumStats 映射图片数并跳过缺失相册', () => {
  const albums = [
    { _id: '507f1f77bcf86cd799439011', viewCount: 10, followerCount: 3 },
    { _id: '507f1f77bcf86cd799439012', viewCount: undefined, followerCount: undefined }
  ]
  const countRows = [
    { _id: '507f1f77bcf86cd799439011', imageCount: 7 }
  ]
  const items = mapAlbumStats(albums, countRows)

  assert.equal(items.length, 2)
  assert.deepEqual(items[0], {
    albumId: '507f1f77bcf86cd799439011',
    viewCount: 10,
    followerCount: 3,
    imageCount: 7
  })
  assert.deepEqual(items[1], {
    albumId: '507f1f77bcf86cd799439012',
    viewCount: 0,
    followerCount: 0,
    imageCount: 0
  })
})

test('auth 缺少令牌时返回 401', async () => {
  const req = {
    header: () => undefined,
    originalUrl: '/api/admin/unified/stats'
  }
  let statusCode = 0
  let body = null
  const res = {
    status(code) {
      statusCode = code
      return this
    },
    json(payload) {
      body = payload
      return this
    }
  }

  await auth(req, res, () => {
    throw new Error('不应通过鉴权')
  })

  assert.equal(statusCode, 401)
  assert.equal(body.error, '请先登录')
})
