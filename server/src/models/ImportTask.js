import mongoose from 'mongoose'

const importTaskSchema = new mongoose.Schema({
  name: {
    type: String,
    default: '导入任务',
    trim: true,
    maxlength: 64
  },
  // 任务类型：link=链接批量导入，web=网页图片导入
  type: {
    type: String,
    enum: ['link', 'web'],
    default: 'link'
  },
  // 网页导入上下文：来源页、目标相册与可见性
  meta: {
    type: mongoose.Schema.Types.Mixed,
    default: null
  },
  createdBy: {
    type: mongoose.Schema.Types.ObjectId,
    ref: 'User',
    default: null
  },
  links: {
    type: [String],
    required: [true, '链接列表非空'],
    validate: {
      validator: (v) => Array.isArray(v) && v.length > 0 && v.length <= 200,
      message: '请至少输入一个链接，单次最多 200 个'
    }
  },
  status: {
    type: String,
    enum: ['pending', 'running', 'completed', 'failed', 'cancelled'],
    default: 'pending'
  },
  progress: {
    total: { type: Number, default: 0 },
    processed: { type: Number, default: 0 },
    succeeded: { type: Number, default: 0 },
    failed: { type: Number, default: 0 }
  },
  results: [
    {
      link: { type: String, required: true },
      status: {
        type: String,
        enum: ['pending', 'parsing', 'parsed', 'storing', 'success', 'failed', 'skipped']
      },
      imageId: { type: mongoose.Schema.Types.ObjectId, ref: 'Image', default: null },
      error: { type: String, default: '' },
      alt: { type: String, default: '' }
    }
  ],
  deletedAt: { type: Date, default: null }
}, { timestamps: true })

importTaskSchema.index({ status: 1 })
importTaskSchema.index({ createdAt: -1 })
importTaskSchema.index({ deletedAt: 1 })

importTaskSchema.query.notDeleted = function() {
  return this.where({ deletedAt: null })
}

export const ImportTask = mongoose.model('ImportTask', importTaskSchema)