import test from 'node:test'
import assert from 'node:assert/strict'

import { notifyMiniReview } from '../src/services/xhsClient.js'

const withEnv = (values) => {
  const previous = {}
  for (const [key, value] of Object.entries(values)) {
    previous[key] = process.env[key]
    if (value === undefined) delete process.env[key]
    else process.env[key] = value
  }
  return () => {
    for (const [key, value] of Object.entries(previous)) {
      if (value === undefined) delete process.env[key]
      else process.env[key] = value
    }
  }
}

test('notifyMiniReview 携带服务令牌回传审核结果', async () => {
  const restore = withEnv({ XHS_API_BASE: 'https://xhs.example', STB_SERVICE_TOKEN: 'service-token' })
  const originalFetch = globalThis.fetch
  const calls = []
  globalThis.fetch = async (url, options) => {
    calls.push({ url, options })
    return { ok: true, status: 200, json: async () => ({ ok: true, sent: true }) }
  }
  try {
    const result = await notifyMiniReview({
      album_id: 'album-1',
      image_id: 'image-1',
      image_name: 'photo.jpg',
      status: 'approved',
      reason: '',
      uploader_email: 'mini-3-12@wechat.local'
    })

    assert.equal(result.sent, true)
    assert.equal(calls.length, 1)
    assert.equal(calls[0].url, 'https://xhs.example/api/wechat/mini/review-callback')
    assert.equal(calls[0].options.headers['X-STB-Service-Token'], 'service-token')
    assert.deepEqual(JSON.parse(calls[0].options.body), {
      album_id: 'album-1',
      image_id: 'image-1',
      image_name: 'photo.jpg',
      status: 'approved',
      reason: '',
      uploader_email: 'mini-3-12@wechat.local'
    })
  } finally {
    globalThis.fetch = originalFetch
    restore()
  }
})

test('notifyMiniReview 缺少配置时直接报错且不发请求', async () => {
  const restore = withEnv({ XHS_API_BASE: undefined, STB_SERVICE_TOKEN: undefined })
  const originalFetch = globalThis.fetch
  let called = false
  globalThis.fetch = async () => {
    called = true
    return { ok: true, status: 200, json: async () => ({}) }
  }
  try {
    await assert.rejects(
      notifyMiniReview({ album_id: 'a', image_id: 'i', image_name: 'n', status: 'approved' }),
      /XHS 服务地址/
    )
    assert.equal(called, false)
  } finally {
    globalThis.fetch = originalFetch
    restore()
  }
})

test('notifyMiniReview 透传 XHS 错误信息', async () => {
  const restore = withEnv({ XHS_API_BASE: 'https://xhs.example', STB_SERVICE_TOKEN: 'service-token' })
  const originalFetch = globalThis.fetch
  globalThis.fetch = async () => ({
    ok: false,
    status: 403,
    json: async () => ({ detail: '无效的服务令牌' })
  })
  try {
    await assert.rejects(
      notifyMiniReview({ album_id: 'a', image_id: 'i', image_name: 'n', status: 'approved' }),
      /无效的服务令牌/
    )
  } finally {
    globalThis.fetch = originalFetch
    restore()
  }
})
