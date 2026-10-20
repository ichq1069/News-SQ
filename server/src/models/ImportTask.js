import mongoose from 'mongoose'

const importTaskSchema = new mongoose.Schema({
  name: {
    type: String,
    default: '导入任务',
    trim: true,
    maxlength: 64
  },
  // 任务类型：link=链接批量导入，web=网页图片导入，collect=列表页链接收集，cloud=云端链接入库
  type: {
    type: String,
    enum: ['link', 'web', 'collect', 'cloud'],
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
  // 任务链接清单；collect 类型任务为空，由路由层对 link/web 类型强制非空
  links: {
    type: [String],
    default: []
  },
  status: {
    type: String,
    // waiting_cloud：云端类型任务已登记、等待云端下载完成后再入库
    enum: ['pending', 'waiting_cloud', 'running', 'completed', 'failed', 'cancelled'],
    default: 'pending'
  },
  progress: {
    total: { type: Number, default: 0 },
    processed: { type: Number, default: 0 },
    succeeded: { type: Number, default: 0 },
    failed: { type: Number, default: 0 },
    ignored: { type: Number, default: 0 }
  },
  results: [
    {
      link: { type: String, required: true },
      // 云端任务的原始来源直链（入库时写入 Image.originUrl），其余类型为空
      originUrl: { type: String, default: '' },
      status: {
        type: String,
        enum: ['pending', 'parsing', 'parsed', 'storing', 'success', 'failed', 'skipped', 'ignored']
      },
      imageId: { type: mongoose.Schema.Types.ObjectId, ref: 'Image', default: null },
      // 跳过时关联的已有图片预览与名称，便于用户确认是否真的相同
      existingThumb: { type: String, default: '' },
      existingName: { type: String, default: '' },
      // 用户判定内容不同后，下一次执行跳过来源 URL 去重
      forceRequested: { type: Boolean, default: false },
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