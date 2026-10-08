import crypto from 'crypto'

const ENCRYPTION_KEY = process.env.AGENT_KEY_SECRET || process.env.JWT_SECRET || 'default-agent-key'
const ALGORITHM = 'aes-256-gcm'

// AES-256-GCM 加密，返回 iv:authTag:cipher 十六进制串
export const encryptSecret = (text) => {
  if (!text) return ''
  const iv = crypto.randomBytes(16)
  const cipher = crypto.createCipheriv(ALGORITHM, Buffer.from(ENCRYPTION_KEY.padEnd(32).slice(0, 32)), iv)
  let encrypted = cipher.update(text, 'utf8', 'hex')
  encrypted += cipher.final('hex')
  const authTag = cipher.getAuthTag().toString('hex')
  return `${iv.toString('hex')}:${authTag}:${encrypted}`
}

// 解密 encryptSecret 产物；非本格式输入原样返回
export const decryptSecret = (text) => {
  if (!text) return ''
  const [ivHex, authTag, encrypted] = text.split(':')
  if (!ivHex || !authTag || !encrypted) return text
  const decipher = crypto.createDecipheriv(
    ALGORITHM,
    Buffer.from(ENCRYPTION_KEY.padEnd(32).slice(0, 32)),
    Buffer.from(ivHex, 'hex')
  )
  decipher.setAuthTag(Buffer.from(authTag, 'hex'))
  let decrypted = decipher.update(encrypted, 'hex', 'utf8')
  decrypted += decipher.final('utf8')
  return decrypted
}

// 密钥脱敏：保留首尾各 2 位，过短密钥整体打码
export const maskSecret = (plain) => {
  if (!plain) return ''
  if (plain.length <= 6) return '******'
  return `${plain.slice(0, 2)}***${plain.slice(-2)}`
}
