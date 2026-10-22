import mongoose from 'mongoose'

const duplicateUploadSchema = new mongoose.Schema(
  {
    // 已存在的重复图片
    image: {
      type: mongoose.Schema.Types.ObjectId,
      ref: 'Image',
      required: true
    },
    // 本次要加入的目标相册
    targetAlbum: {
      type: mongoose.Schema.Types.ObjectId,
      ref: 'Album',
      required: true
    },
    // 图片当前所属相册，未归属时为空
    sourceAlbum: {
      type: mongoose.Schema.Types.ObjectId,
      ref: 'Album',
      default: null
    },
    uploaderEmail: { type: String, default: '' },
    // 发起方：游客、登录用户或系统导入
    reviewSource: {
      type: String,
      enum: ['guest', 'member', 'owner', 'import'],
      default: 'guest'
    },
    dedupType: {
      type: String,
      enum: ['md5', 'phash'],
      default: 'md5'
    },
    status: {
      type: String,
      enum: ['pending', 'joined', 'ignored'],
      default: 'pending',
      index: true
    },
    decidedBy: {
      type: mongoose.Schema.Types.ObjectId,
      ref: 'User',
      default: null
    },
    decidedAt: { type: Date, default: null }
  },
  { timestamps: true }
)

// 同一图片对同一相册只保留一条待处理请求，避免重复上传刷屏
duplicateUploadSchema.index(
  { image: 1, targetAlbum: 1 },
  { unique: true, partialFilterExpression: { status: 'pending' } }
)
duplicateUploadSchema.index({ status: 1, createdAt: -1 })
duplicateUploadSchema.index({ targetAlbum: 1, createdAt: -1 })

export const DuplicateUpload = mongoose.model('DuplicateUpload', duplicateUploadSchema)
