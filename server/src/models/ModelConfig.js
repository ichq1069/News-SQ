import mongoose from 'mongoose'
import { encryptSecret, decryptSecret, maskSecret } from '../utils/crypto.js'

const modelConfigSchema = new mongoose.Schema({
  name: {
    type: String,
    required: [true, '名称必填'],
    unique: true,
    trim: true,
    maxlength: 64
  },
  endpoint: {
    type: String,
    required: [true, '接口地址必填'],
    trim: true
  },
  protocol: {
    type: String,
    enum: ['openai', 'custom'],
    default: 'openai'
  },
  modelId: {
    type: String,
    required: [true, '模型 ID 必填'],
    trim: true
  },
  apiKeyEnc: { type: String, default: '' },
  deletedAt: { type: Date, default: null }
}, { timestamps: true })

modelConfigSchema.index({ deletedAt: 1 })

modelConfigSchema.query.notDeleted = function() {
  return this.where({ deletedAt: null })
}

modelConfigSchema.methods.getApiKey = function() {
  return decryptSecret(this.apiKeyEnc)
}

modelConfigSchema.methods.setApiKey = function(plain) {
  this.apiKeyEnc = encryptSecret(plain || '')
}

modelConfigSchema.methods.maskedKey = function() {
  return maskSecret(this.getApiKey())
}

// 对外安全视图：不含密文与明文密钥
modelConfigSchema.methods.toSafeJSON = function() {
  return {
    _id: this._id,
    name: this.name,
    endpoint: this.endpoint,
    protocol: this.protocol,
    modelId: this.modelId,
    apiKeyMasked: this.maskedKey(),
    createdAt: this.createdAt,
    updatedAt: this.updatedAt
  }
}

export const ModelConfig = mongoose.model('ModelConfig', modelConfigSchema)
