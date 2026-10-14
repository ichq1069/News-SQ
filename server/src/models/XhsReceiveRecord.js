import mongoose from 'mongoose'

// XHS 推送接收记录：核查 STB 侧接收链路（来源笔记、计数、结果）
const xhsReceiveRecordSchema = new mongoose.Schema({
  // 来源笔记 ID 列表（XHS note_id）
  noteIds: [{
    type: String
  }],
  albumId: {
    type: String,
    default: ''
  },
  albumName: {
    type: String,
    default: ''
  },
  created: {
    type: Number,
    default: 0
  },
  skipped: {
    type: Number,
    default: 0
  },
  failed: {
    type: Number,
    default: 0
  },
  // 直链入库数量（未二次下载）
  linked: {
    type: Number,
    default: 0
  },
  ip: {
    type: String,
    default: ''
  },
  error: {
    type: String,
    default: ''
  }
}, { timestamps: true })

xhsReceiveRecordSchema.index({ createdAt: -1 })

export const XhsReceiveRecord = mongoose.model('XhsReceiveRecord', xhsReceiveRecordSchema)
