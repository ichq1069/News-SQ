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
  // 游客访问次数（设备指纹去重后累计）
  viewCount: {
    type: Number,
    default: 0
  },
coverImage: {
    type: mongoose.Schema.Types.ObjectId,
    ref: 'Image',
    default: null
  },
  // 读时回填：无手动封面时 = date 倒序首张图片 {_id, thumb, url}（不持久化业务语义）
  coverFallback: {
    type: mongoose.Schema.Types.Mixed,
    default: null
  },
  // 是否允许游客上传：相册级开关，默认关闭
  allowTouristUpload: {
    type: Boolean,
    default: false
  },
  // 相册域名后缀：拼在后台配置的相册主域名后，如 mpic.dhso.top/xc001
  domainSlug: {
    type: String,
    trim: true,
    lowercase: true
  }
}, { timestamps: true })

// 添加索引以优化查询
albumSchema.index({ user: 1, createdAt: -1 })
albumSchema.index({ user: 1, permission: 1, createdAt: -1 })
albumSchema.index({ permission: 1, updatedAt: -1 })
albumSchema.index({ tags: 1 })
albumSchema.index({ allowTouristUpload: 1 })
albumSchema.index({ domainSlug: 1 }, { unique: true, sparse: true })


export const Album = mongoose.model('Album', albumSchema)

// 相册访问记录：每个设备指纹对每个相册只计一次
const albumVisitSchema = new mongoose.Schema({
  album: {
    type: mongoose.Schema.Types.ObjectId,
    ref: 'Album',
    required: true
  },
  fingerprint: {
    type: String,
    required: true,
    minlength: 8,
    maxlength: 64
  }
}, { timestamps: true })

albumVisitSchema.index({ album: 1, fingerprint: 1 }, { unique: true })

export const AlbumVisit = mongoose.model('AlbumVisit', albumVisitSchema)
