import mongoose from 'mongoose'

const zipImportJobSchema = new mongoose.Schema({
  token: {
    type: String,
    required: true,
    unique: true
  },
  status: {
    type: String,
    enum: ['pending', 'processing', 'done', 'failed'],
    default: 'pending'
  },
  user: {
    type: mongoose.Schema.Types.ObjectId,
    ref: 'User',
    default: null
  },
  tourist: {
    type: Boolean,
    default: false
  },
  ip: {
    type: String,
    default: ''
  },
  email: {
    type: String,
    default: ''
  },
  albumId: {
    type: mongoose.Schema.Types.ObjectId,
    ref: 'Album',
    default: null
  },
  isPublic: {
    type: Boolean,
    default: true
  },
  tags: {
    type: [String],
    default: []
  },
  zipPath: {
    type: String,
    required: true
  },
  // 原始压缩包 R2 备份：与导入任务并发执行，失败不影响导入
  backup: {
    status: { type: String, enum: ['pending', 'uploading', 'done', 'failed', 'skipped'], default: 'pending' },
    key: { type: String, default: '' },
    url: { type: String, default: '' },
    error: { type: String, default: '' },
    at: { type: Date, default: null }
  },
  // 原始压缩包文件名（历史列表展示；zipPath 任务结束即清理）
  fileName: {
    type: String,
    default: ''
  },
  total: {
    type: Number,
    default: 0
  },
  processed: {
    type: Number,
    default: 0
  },
  counts: {
    imported: { type: Number, default: 0 },
    md5Hits: { type: Number, default: 0 },
    md5Linked: { type: Number, default: 0 },
    md5Unlinked: { type: Number, default: 0 },
    phashHits: { type: Number, default: 0 },
    skippedNonImage: { type: Number, default: 0 },
    skippedTooLarge: { type: Number, default: 0 },
    skippedUnsafe: { type: Number, default: 0 },
    failed: { type: Number, default: 0 }
  },
  errors: {
    type: [{ name: String, reason: String }],
    default: []
  },
  // 条目级处理日志（入库/秒传/去重/跳过/失败），队列侧上限 2000 条
  logs: {
    type: [{ name: String, action: String, reason: String }],
    default: []
  },
  failureReason: {
    type: String,
    default: ''
  },
  createdAt: {
    type: Date,
    default: Date.now
  },
  updatedAt: {
    type: Date,
    default: Date.now
  },
  expiresAt: {
    type: Date,
    default: () => new Date(Date.now() + 24 * 60 * 60 * 1000)
  }
}, { suppressReservedKeysWarning: true })

zipImportJobSchema.index({ expiresAt: 1 }, { expireAfterSeconds: 0 })
zipImportJobSchema.index({ user: 1, status: 1 })

export const ZipImportJob = mongoose.model('ZipImportJob', zipImportJobSchema)
