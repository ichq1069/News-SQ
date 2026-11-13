import crypto from 'crypto'
import { User } from '../models/User.js'
import { verifyAccessToken } from '../utils/jwt.js'

const isServicePath = (url = '') => {
  if (url.startsWith('/api/admin/')) return true
  if (/^\/api\/images\/albums\/[^/]+\/upload\/?(?:\?|$)/.test(url)) return true
  if (url.startsWith('/api/parse/admin/')) return true
  return /^\/api\/auth\/albums\/[^/]+\/tourist-uploads\//.test(url)
}

const serviceUser = async () => {
  const username = String(process.env.STB_SERVICE_USER || 'boy').trim()
  let user = username ? await User.findOne({ username }) : null
  if (!user) user = await User.findOne({ role: 'admin' })
  return user
}

export const auth = async (req, res, next) => {
  try {
    const expected = String(process.env.STB_SERVICE_TOKEN || '')
    const provided = String(req.header('X-STB-Service-Token') || '')
    if (expected && provided && isServicePath(req.originalUrl)) {
      const a = Buffer.from(provided)
      const b = Buffer.from(expected)
      if (a.length === b.length && crypto.timingSafeEqual(a, b)) {
        const user = await serviceUser()
        if (user) {
          req.user = user
          req.isService = true
          return next()
        }
      }
    }
    const token = req.header('Authorization')?.replace('Bearer ', '')
    if (!token) throw new Error()
    const decoded = verifyAccessToken(token)
    const user = await User.findById(decoded.userId)
    if (!user) throw new Error()
    req.user = user
    next()
  } catch (error) {
    res.status(401).json({ error: '请先登录' })
  }
}