import test from 'node:test'
import assert from 'node:assert/strict'

import {
  SHANGHAI_TZ,
  shanghaiDayKey,
  startOfShanghaiDay,
  startOfShanghaiWeek,
  startOfShanghaiMonth,
  addShanghaiDays,
  shanghaiDayRange,
  formatShanghai
} from '../src/utils/shanghaiTime.js'

test('SHANGHAI_TZ 固定为 Asia/Shanghai', () => {
  assert.equal(SHANGHAI_TZ, 'Asia/Shanghai')
})

test('shanghaiDayKey 以北京时间为准划分自然日', () => {
  assert.equal(shanghaiDayKey(new Date('2026-10-26T15:59:59Z')), '2026-10-26')
  // 北京时间 00:00（UTC 前一日 16:00）进入新的一天
  assert.equal(shanghaiDayKey(new Date('2026-10-26T16:00:00Z')), '2026-10-27')
  assert.equal(shanghaiDayKey(new Date('2026-10-26T16:00:01Z')), '2026-10-27')
})

test('startOfShanghaiDay 对应北京当日 00:00 的 UTC 时刻', () => {
  assert.equal(
    startOfShanghaiDay(new Date('2026-10-27T05:30:00Z')).toISOString(),
    '2026-10-26T16:00:00.000Z'
  )
  assert.equal(
    startOfShanghaiDay(new Date('2026-10-26T15:59:59Z')).toISOString(),
    '2026-10-25T16:00:00.000Z'
  )
})

test('startOfShanghaiDay 跨月、跨年正确', () => {
  assert.equal(
    startOfShanghaiDay(new Date('2026-11-01T00:00:00Z')).toISOString(),
    '2026-10-31T16:00:00.000Z'
  )
  assert.equal(
    startOfShanghaiDay(new Date('2027-01-01T03:00:00Z')).toISOString(),
    '2026-12-31T16:00:00.000Z'
  )
})

test('startOfShanghaiWeek 以周一为起点', () => {
  // 2026-10-27 是周二，本周一为 2026-10-26（北京）
  assert.equal(
    startOfShanghaiWeek(new Date('2026-10-27T03:00:00Z')).toISOString(),
    '2026-10-25T16:00:00.000Z'
  )
  // 2026-11-01 是周日，仍归入 2026-10-26 那一周
  assert.equal(
    startOfShanghaiWeek(new Date('2026-11-01T03:00:00Z')).toISOString(),
    '2026-10-25T16:00:00.000Z'
  )
})

test('startOfShanghaiMonth 对应北京当月 1 日 00:00', () => {
  assert.equal(
    startOfShanghaiMonth(new Date('2026-11-15T03:00:00Z')).toISOString(),
    '2026-10-31T16:00:00.000Z'
  )
  assert.equal(
    startOfShanghaiMonth(new Date('2026-01-01T00:00:00Z')).toISOString(),
    '2025-12-31T16:00:00.000Z'
  )
})

test('addShanghaiDays 支持跨月跨年与负数', () => {
  assert.equal(addShanghaiDays('2026-12-31', 1), '2027-01-01')
  assert.equal(addShanghaiDays('2026-03-01', -1), '2026-02-28')
  assert.equal(addShanghaiDays('2026-10-27', 0), '2026-10-27')
})

test('shanghaiDayRange 输出 [start, end) 与零填充日轴', () => {
  const end = new Date('2026-10-27T03:00:00Z')
  const range = shanghaiDayRange(7, end)
  assert.equal(range.days, 7)
  assert.equal(range.keys.length, 7)
  assert.equal(range.keys[0], '2026-10-21')
  assert.equal(range.keys.at(-1), '2026-10-27')
  assert.equal(range.start.toISOString(), '2026-10-20T16:00:00.000Z')
  // end 直接取传入时刻
  assert.equal(range.end.getTime(), end.getTime())
  assert.ok(range.start < range.end)
})

test('所有函数都不修改传入的 Date', () => {
  const value = new Date('2026-10-27T05:30:00Z')
  const before = value.getTime()
  shanghaiDayKey(value)
  startOfShanghaiDay(value)
  startOfShanghaiWeek(value)
  startOfShanghaiMonth(value)
  shanghaiDayRange(7, value)
  assert.equal(value.getTime(), before)
})

test('formatShanghai 按北京时间渲染', () => {
  assert.equal(
    formatShanghai(new Date('2026-10-26T17:30:00Z'), {
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit'
    }),
    '2026/10/27 01:30'
  )
  assert.equal(formatShanghai('not-a-date'), '')
})
