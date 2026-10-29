import { Config } from '../models/Config.js'
import fs from 'fs/promises'

export const checkIpWhitelist = async (req, res, next) => {
  try {
    // 确保配置存在
    const { ip } = await Config.findOne()
    const { enabled, blacklist = [] } = ip
    // 检查 IP 功能是否启用
    if (!enabled) return next()
    // 使用前端传来的IP，如果没有则使用请求IP；服务令牌调用需采信转发的客户端 IP
    const bodyIpValue = req.body && typeof req.body.ip === 'string' ? req.body.ip : ''
    const hasBodyIp = Boolean(bodyIpValue) && !bodyIpValue.includes('127.0.0.1') && !bodyIpValue.includes('::1')
    const rawIp = req.ip || ''
    const reqBodyIp = hasBodyIp ? bodyIpValue : rawIp
    const reqIp = req.isService && hasBodyIp
      ? reqBodyIp
      : (rawIp.includes('::1') || rawIp.includes('127.0.0.1') || !rawIp ? reqBodyIp : rawIp)
    const bodyIp = reqIp || reqBodyIp
    // 检查黑名单
    if (blacklist.includes(bodyIp)) {
      if (req.file?.path) await fs.unlink(req.file.path).catch(() => {})
      return res.status(403).json({ error: 'IP在黑名单中' })
    }
    next()
  } catch (error) {
    if (req.file?.path) await fs.unlink(req.file.path).catch(() => {})
    res.status(500).json({ error: 'IP检查失败' })
  }
}