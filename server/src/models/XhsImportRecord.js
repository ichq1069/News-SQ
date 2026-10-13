import mongoose from 'mongoose'

// 小红书主页导入记录：按 XHS user_id 记录已导入笔记，支撑增量导入
const xhsImportRecordSchema = new mongoose.Schema({
  // XHS user_id（主页 URL path 最后一段），稳定键
  userId: {
    type: String,
    required: true,
    unique: true,
    index: true
  },
  // 最近一次使用主页 URL（含 xsec_token，仅参考）
  userUrl: {
    type: String,
    default: ''
  },
  authorName: {
    type: String,
    default: ''
  },
  // 已导入的 XHS note_id 集合
  importedNoteIds: [{
    type: String
  }],
  lastImportedAt: {
    type: Date,
    default: null
  }
}, { timestamps: true })

export const XhsImportRecord = mongoose.model('XhsImportRecord', xhsImportRecordSchema)
