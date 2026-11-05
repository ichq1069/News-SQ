import crypto from 'crypto'
import jwt from 'jsonwebtoken'
import axios from 'axios'
import { AlbumSession } from '../models/AlbumSession.js'
import { AlbumLinkView } from '../models/AlbumLinkView.js'

const shanghaiDay = (value = new Date()) => new Intl.DateTimeFormat('sv-SE', {
  timeZone: 'Asia/Shanghai', year: 'numeric', month: '2-digit', day: '2-digit'
}).format(new Date(value))

const hash = (value) => crypto.createHash('sha256').update(String(value || '')).digest('hex')
const hmac = (value) => crypto.createHmac('sha256', process.env.ALBUM_LINK_SECRET || process.env.JWT_SECRET || '')
  .update(String(value || '')).digest('hex')

export const verifyEntryToken = (token) => {
  const secret = process.env.ALBUM_LINK_SECRET
  if (!secret) throw new Error('ALBUM_LINK_SECRET 未配置')
  const payload = jwt.verify(String(token || ''), secret, { algorithms: ['HS256'] })
  if (payload.sub !== 'album-entry' || payload.aud !== 'stb-album') {
    const error = new Error('入口令牌无效')
    error.status = 403
    throw error
  }
  return payload
}

const reportEvent = (payload, req) => {
  const base = (process.env.SQ_INTERNAL_BASE || '').replace(/\/+$/, '')
  const token = process.env.SQ_INTERNAL_TOKEN || ''
  if (!base || !token) return
  axios.post(`${base}/api/wechat/internal/album-events`, payload, {
    headers: { 'X-Internal-Token': token },
    timeout: 5000
  }).catch((error) => {
    console.error('相册事件回传失败:', error.message)
  })
}

export const createAlbumSession = async ({ albumId, token, req }) => {
  const payload = verifyEntryToken(token)
  if (String(payload.albumId) !== String(albumId)) {
    const error = new Error('入口令牌与相册不匹配')
    error.status = 403
    throw error
  }
  const raw = crypto.randomBytes(32).toString('base64url')
  const ttl = Math.max(300, Number(payload.sessionTtl) || 7200)
  const expiresAt = new Date(Date.now() + ttl * 1000)
  const session = await AlbumSession.create({
    album: albumId,
    tokenHash: hash(raw),
    entryJti: String(payload.jti || ''),
    linkId: Number(payload.linkId) || 0,
    viewerHash: String(payload.viewerHash || ''),
    dateMode: String(payload.dateMode || ''),
    cutoff: payload.cutoff ? new Date(payload.cutoff) : null,
    dayStart: payload.dayStart ? new Date(payload.dayStart) : null,
    dayEnd: payload.dayEnd ? new Date(payload.dayEnd) : null,
    expiresAt
  })
  const ip = req.headers['x-forwarded-for']?.split(',')[0]?.trim() || req.ip || ''
  const ua = String(req.headers['user-agent'] || '')
  const dayKey = shanghaiDay()
  const now = new Date()
  await AlbumLinkView.updateOne(
    { linkId: session.linkId, viewerHash: session.viewerHash, dateKey: dayKey },
    {
      $set: { lastAt: now, ipHash: hmac(ip), uaHash: hmac(ua) },
      $setOnInsert: { firstAt: now },
      $inc: { count: 1 }
    },
    { upsert: true }
  ).catch(() => {})
  reportEvent({
    link_id: session.linkId,
    event_type: 'session_exchange',
    viewer_hash: session.viewerHash,
    ip,
    user_agent: ua,
    detail: { album_id: String(albumId), date_mode: session.dateMode }
  }, req)
  return {
    token: raw,
    cutoff: session.cutoff,
    dateMode: session.dateMode,
    dayStart: session.dayStart,
    dayEnd: session.dayEnd,
    expiresAt
  }
}

export const reportAlbumStay = ({ session, seconds, req }) => {
  const amount = Math.min(Math.round(Number(seconds) || 0), 3600)
  if (!session || amount < 5) return
  reportEvent({
    link_id: session.linkId,
    event_type: 'album_stay',
    viewer_hash: session.viewerHash,
    detail: { seconds: amount, channel: 'web' }
  }, req)
}

export const resolveAlbumSession = async (albumId, token) => {
  if (!token) return null
  return AlbumSession.findOne({
    album: albumId,
    tokenHash: hash(token),
    expiresAt: { $gt: new Date() }
  }).lean()
}
