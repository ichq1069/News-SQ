import test from 'node:test'
import assert from 'node:assert/strict'

import {
  sanitizeImageUrl,
  extractXhsImageId,
  xhsCiCandidates,
  XHS_CI_CATEGORY_PREFIXES
} from '../src/utils/xhsUrl.js'

const TOKEN = '1040g2sg31abcdefghijklmn'

test('sanitizeImageUrl 保留 notes_pre_post 品类并改写为 ci 直连', () => {
  const raw = 'https://sns-webpic-qc.xhscdn.com/20240101/abc123/notes_pre_post/1040g2sg31abcdefghijklmn!nc_n_webp_mw_1?sign=xxx&imageView2/0/q/100'
  const out = sanitizeImageUrl(raw)
  assert.ok(out.startsWith('https://ci.xiaohongshu.com/notes_pre_post/1040g2sg31abcdefghijklmn'))
  assert.ok(!out.includes('sign=xxx'))
})

test('sanitizeImageUrl 支持 spectrum 品类（原缺失导致回退签名 URL 过期后 404）', () => {
  const raw = 'https://sns-webpic-qc.xhscdn.com/20240101/abc123/spectrum/1040g2sg31abcdefghijklmn!nd_dft'
  const out = sanitizeImageUrl(raw)
  assert.ok(out.startsWith('https://ci.xiaohongshu.com/spectrum/1040g2sg31abcdefghijklmn'))
})

test('sanitizeImageUrl 支持 note_pre_post_uhdr 品类', () => {
  const raw = 'https://sns-img-qc.xhscdn.com/20240101/abc/note_pre_post_uhdr/1040g2sg31abcdefghijklmn'
  const out = sanitizeImageUrl(raw)
  assert.ok(out.startsWith('https://ci.xiaohongshu.com/note_pre_post_uhdr/1040g2sg31abcdefghijklmn'))
})

test('xhsCiCandidates 裸 token 返回三个品类候选', () => {
  const bare = `https://ci.xiaohongshu.com/${TOKEN}?imageView2/0/q/100!/format/jpg`
  const out = xhsCiCandidates(bare)
  assert.equal(out.length, XHS_CI_CATEGORY_PREFIXES.length)
  for (const prefix of XHS_CI_CATEGORY_PREFIXES) {
    assert.ok(out.includes(`https://ci.xiaohongshu.com/${prefix}/${TOKEN}?imageView2/0/q/100!/format/jpg`))
  }
})

test('xhsCiCandidates 裸 token 无 query 时保持无 query', () => {
  const out = xhsCiCandidates(`https://ci.xiaohongshu.com/${TOKEN}`)
  assert.deepEqual(out, [
    `https://ci.xiaohongshu.com/notes_pre_post/${TOKEN}`,
    `https://ci.xiaohongshu.com/spectrum/${TOKEN}`,
    `https://ci.xiaohongshu.com/note_pre_post_uhdr/${TOKEN}`
  ])
})

test('xhsCiCandidates 非裸 token 原样返回单元素', () => {
  const url = `https://ci.xiaohongshu.com/notes_pre_post/${TOKEN}`
  assert.deepEqual(xhsCiCandidates(url), [url])
})

test('extractXhsImageId 支持 spectrum 品类', () => {
  assert.equal(extractXhsImageId(`https://ci.xiaohongshu.com/spectrum/${TOKEN}!nd_dft`), TOKEN)
})
