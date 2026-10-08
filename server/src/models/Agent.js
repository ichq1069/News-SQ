import mongoose from 'mongoose'
import crypto from 'crypto'

const ENCRYPTION_KEY = process.env.AGENT_KEY_SECRET || process.env.JWT_SECRET || 'default-agent-key'
const ALGORITHM = 'aes-256-gcm'

const encrypt = (text) => {
  if (!text) return ''
  const iv = crypto.randomBytes(16)
  const cipher = crypto.createCipheriv(ALGORITHM, Buffer.from(ENCRYPTION_KEY.padEnd(32).slice(0, 32)), iv)
  let encrypted = cipher.update(text, 'utf8', 'hex')
  encrypted += cipher.final('hex')
  const authTag = cipher.getAuthTag().toString('hex')
  return `${iv.toString('hex')}:${authTag}:${encrypted}`
}

const decrypt = (text) => {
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

const agentSchema = new mongoose.Schema({
  name: {
    type: String,
    required: [true, '名称必填'],
    unique: true,
    trim: true,
    maxlength: 64
  },
  skills: {
    type: [String],
    required: [true, '技能列表非空'],
    validate: {
      validator: (v) => Array.isArray(v) && v.length > 0,
      message: '技能列表非空'
    },
    enum: [
      'image_audit', 'tag_generate', 'desc_translate', 'ocr', 'nsfw_check',
      'browser_navigate', 'browser_screenshot', 'browser_extract',
      'notion_query', 'notion_update'
    ]
  },
  apiConfig: {
    endpoint: { type: String, default: '' },
    apiKey: { type: String, default: '' },
    model: { type: String, default: 'gpt-4o' },
    temperature: { type: Number, default: 0.7, min: 0, max: 2 },
    maxTokens: { type: Number, default: 1024, min: 1, max: 8192 }
  },
  enabled: { type: Boolean, default: true },
  deletedAt: { type: Date, default: null }
}, { timestamps: true })

agentSchema.index({ deletedAt: 1 })
agentSchema.index({ enabled: 1 })

agentSchema.pre('save', function(next) {
  if (this.apiConfig && this.apiConfig.apiKey) {
    this.apiConfig.apiKey = encrypt(this.apiConfig.apiKey)
  }
  next()
})

agentSchema.methods.getApiConfig = function() {
  const cfg = { ...this.apiConfig }
  if (cfg.apiKey) cfg.apiKey = decrypt(cfg.apiKey)
  return cfg
}

agentSchema.methods.setApiKey = function(key) {
  this.apiConfig.apiKey = encrypt(key)
}

agentSchema.query.notDeleted = function() {
  return this.where({ deletedAt: null })
}

export const Agent = mongoose.model('Agent', agentSchema)
export { encrypt, decrypt }