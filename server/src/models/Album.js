import mongoose from 'mongoose'

const albumSchema = new mongoose.Schema({
  name: {
    type: String,
    required: true,
    trim: true,
    maxlength: 100
  },
  user: {
    type: mongoose.Schema.Types.ObjectId,
    ref: 'User',
    required: true
  },
  permission: {
    type: String,
    enum: ['public', 'private', 'restricted'],
    default: 'public'
  },
  // 私域相册访问密码（bcrypt hash），仅 restricted 相册可设置
  accessPassword: {
    type: String,
    default: null
  },
  // 私域相册白名单用户
  whitelist: [{
    type: mongoose.Schema.Types.ObjectId,
    ref: 'User'
  }],
  followerCount: {
    type: Number,
    default: 0
  },
  coverImage: {
    type: mongoose.Schema.Types.ObjectId,
    ref: 'Image',
    default: null
  },
}, { timestamps: true })

// 添加索引以优化查询
albumSchema.index({ user: 1, createdAt: -1 })
albumSchema.index({ user: 1, permission: 1, createdAt: -1 })
albumSchema.index({ permission: 1, updatedAt: -1 })
albumSchema.index({ tags: 1 })


export const Album = mongoose.model('Album', albumSchema)
