import mongoose from 'mongoose'

const linkEntrySchema = new mongoose.Schema({
  url: {
    type: String,
    required: true,
    trim: true,
    unique: true
  },
  title: {
    type: String,
    default: '',
    maxlength: 300
  },
  sourceListUrl: {
    type: String,
    default: ''
  },
  status: {
    type: String,
    enum: ['unimported', 'imported', 'partial'],
    default: 'unimported'
  },
  importedAt: {
    type: Date,
    default: null
  },
  // 网页导入结果统计：用于区分已导入 / 已部分导入
  importedCount: {
    type: Number,
    default: 0
  },
  failedCount: {
    type: Number,
    default: 0
  },
  createdBy: {
    type: mongoose.Schema.Types.ObjectId,
    ref: 'User',
    default: null
  }
}, { timestamps: true })

linkEntrySchema.index({ status: 1 })
linkEntrySchema.index({ createdAt: -1 })

export const LinkEntry = mongoose.model('LinkEntry', linkEntrySchema)
