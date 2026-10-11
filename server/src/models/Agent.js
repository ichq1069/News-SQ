import mongoose from 'mongoose'
import { encryptSecret, decryptSecret } from '../utils/crypto.js'

const encrypt = encryptSecret
const decrypt = decryptSecret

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
      'notion_query', 'notion_update',
      'db_query'
    ]
  },
  apiConfig: {
    endpoint: { type: String, default: '' },
    apiKey: { type: String, default: '' },
    model: { type: String, default: 'gpt-4o' },
    temperature: { type: Number, default: 0.7, min: 0, max: 2 },
    maxTokens: { type: Number, default: 1024, min: 1, max: 8192 }
  },
  // 引用模型配置（优先于 apiConfig 手填参数）
  modelConfigId: { type: mongoose.Schema.Types.ObjectId, ref: 'ModelConfig', default: null },
  enabled: { type: Boolean, default: true },
  deletedAt: { type: Date, default: null }
}, { timestamps: true })

agentSchema.index({ deletedAt: 1 })
agentSchema.index({ enabled: 1 })

agentSchema.pre('save', function(next) {
  // 仅在密钥字段被修改时加密，避免每次保存对密文二次加密
  if (this.isModified('apiConfig.apiKey') && this.apiConfig && this.apiConfig.apiKey) {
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