import mongoose from 'mongoose'

const touristUploadAuditSchema = new mongoose.Schema({
  // 审核的图片
  image: {
    type: mongoose.Schema.Types.ObjectId,
    ref: 'Image',
    required: true
  },
  // 图片所属相册
  album: {
    type: mongoose.Schema.Types.ObjectId,
    ref: 'Album',
    required: true
  },
  // 审核人
  reviewer: {
    type: mongoose.Schema.Types.ObjectId,
    ref: 'User',
    required: true
  },
  // 审核动作
  action: {
    type: String,
    enum: ['approve', 'reject'],
    required: true
  },
  // 拒绝原因（可选）
  reason: {
    type: String,
    default: ''
  }
}, { timestamps: true })

touristUploadAuditSchema.index({ image: 1 }, { unique: true })
touristUploadAuditSchema.index({ album: 1, createdAt: -1 })
touristUploadAuditSchema.index({ reviewer: 1, createdAt: -1 })

export const TouristUploadAudit = mongoose.model('TouristUploadAudit', touristUploadAuditSchema)