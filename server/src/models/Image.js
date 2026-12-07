import mongoose from 'mongoose'
import { Album } from './Album.js'

const imageSchema = new mongoose.Schema({
  // 原文件名
  name: {
    type: String,
    required: true
  },
  // 现文件名
  filename: {
    type: String,
    required: true
  },
  // 缩略图链接
  thumb: {
    type: String
  },
  // 原图链接
  url: {
    type: String,
    required: true
  },
  // 图片健康状态
  safe: {
    type: String,
    required: true,
    default: 'Pass'
  },
  label: {
    type: String,
    required: true,
    default: 'Normal'
  },
  md5: {
    type: String,
    required: true,
    unique: true
  },
  user: {
    type: mongoose.Schema.Types.ObjectId,
    ref: 'User',
    required: false,
    default: null
  },
  width: {
    type: Number,
    required: true
  },
  height: {
    type: Number,
    required: true
  },
  date: {
    type: Date,
    default: Date.now
  },
  ip: {
    type: String,
    required: true
  },
  size: {
    type: Number,
    required: true
  },
  type: {
    type: String,
    required: true
  },
  sha1: {
    type: String,
    required: true
  },
  sha256: {
    type: String,
    default: ''
  },
  // 感知指纹 dHash64（16 位 hex），null 表示未计算
  phash: {
    type: String,
    default: null
  },
  filePath: {
    type: String,
    required: true
  },
  // 遗留 notion 源回退提示：仅随上传响应返回，save 之后才赋值、不写入数据库
  storageFallback: {
    type: String
  },
  // 来源：upload=手动上传，parse=链接解析存入
  source: {
    type: String,
    enum: ['upload', 'parse'],
    default: 'upload'
  },
  // 解析存入时的来源平台，手动上传为空
  platform: {
    type: String,
    default: null
  },
  // 解析存入时的原始外链（转换/转存前的来源地址），手动上传为空
  originUrl: {
    type: String,
    default: null
  },
  // 解析存入时的原作者名称与主页 ID，手动上传为空
  authorName: {
    type: String,
    default: null
  },
  authorId: {
    type: String,
    default: null
  },
  // 网页导入：来源网页地址
  sourcePageUrl: {
    type: String,
    default: null
  },
  // 网页导入：来源网页标题
  sourcePageTitle: {
    type: String,
    default: null
  },
  // 解析入库：图片在帖子媒体中的位置（0 基）与来源平台图片唯一标识
  sourceIndex: {
    type: Number,
    default: null
  },
  sourceImageId: {
    type: String,
    default: null
  },
  // 解析入库时帖子媒体总数，用于判断后续是否增删图
  sourceImageCount: {
    type: Number,
    default: null
  },
  // 网页导入：来源页图片 alt 文本（图片标题）
  originAlt: {
    type: String,
    default: null
  },
  // 原图副本：访问地址、存储 key/本地路径与文件名（keepOriginal 关闭或推送失败时为空）
  originalUrl: {
    type: String,
    default: null
  },
  originalPath: {
    type: String,
    default: null
  },
  originalFilename: {
    type: String,
    default: null
  },
  // 多副本镜像：R2 地址与对象 key（key 与 uploadToR2 的 key 规则一致，无副本为空）
  r2Url: {
    type: String,
    default: null
  },
  r2Key: {
    type: String,
    default: null
  },
  // 多副本镜像：Telegram 直链与消息 id（删除用；主存储为 telegram 时 fileId 落在 filePath，此处为空）
  telegramUrl: {
    type: String,
    default: null
  },
  telegramFileId: {
    type: String,
    default: null
  },
  // 原图 Telegram 冷备：document file_id 与消息 id，仅在原图缺失时按需拉取
  telegramOriginalFileId: {
    type: String,
    default: null
  },
  telegramOriginalMessageId: {
    type: String,
    default: null
  },
  telegramOriginalChatId: {
    type: String,
    default: null
  },
  telegramOriginalSize: {
    type: Number,
    default: 0
  },
  telegramOriginalAt: {
    type: Date,
    default: null
  },
  // Telegram 镜像补推：上次尝试时间与连续失败次数（失败冷却，避免死链每轮重试）
  mirrorAttemptAt: {
    type: Date,
    default: null
  },
  mirrorFailCount: {
    type: Number,
    default: 0
  },
  // 上传时使用的存储源 id，删除时按该源处理；旧数据为空
  storageSourceId: {
    type: String,
    required: false,
    default: null
  },
  thumbnailUrl: {
    type: String,
    required: false
  },
  // 关联的相册 (如果图片属于某个相册)
  album: {
    type: mongoose.Schema.Types.ObjectId,
    ref: 'Album',
    default: null
  },
  // 是否公开到图片广场与公开相册分享页，用户可自行切换
  isPublic: {
    type: Boolean,
    default: true
  },
  // 审核状态：游客上传进入 pending，审核人通过/拒绝后变更
  // 普通用户上传默认 approved，不影响既有逻辑
  status: {
    type: String,
    enum: ['pending', 'approved', 'rejected'],
    default: 'approved'
  },
  // 游客上传时的上传者邮箱，用于审核通知与登录后身份关联
  uploaderEmail: {
    type: String,
    default: null
  },
  // 进入审核队列的来源：guest=游客上传，member=登录用户投递到他人相册；未进过队列为 null
  reviewSource: {
    type: String,
    enum: ['guest', 'member', null],
    default: null
  },
  // 图片标签
  tags: [{
    type: String,
    trim: true,
    maxlength: 50
  }],
  // 添加备注字段
  remarks: {
    type: String
  },
  // 媒体类型：image=图片，video=视频
  mediaType: {
    type: String,
    enum: ['image', 'video'],
    default: 'image'
  },
  // 拍摄时间：EXIF DateTimeOriginal，缺失或视频回退上传时间
  capturedAt: {
    type: Date,
    default: null
  },
  // 视频时长（秒），图片为 null
  duration: {
    type: Number,
    default: null
  },
  // 计划可见日期：管理员排期用，按北京时间当日 00:00 表示；
  // 为空时按 createdAt（上传时间）参与相册可见性计算
  publishAt: {
    type: Date,
    default: null
  },
  // 原图地址失效（404/过期）标记：为 true 时列表与统计不再展示，等待重新拉取或删除
  broken: {
    type: Boolean,
    default: false
  },
  brokenAt: {
    type: Date,
    default: null
  },
  // 失效原因：preview=客户端预览加载失败，probe=服务端探测失败
  brokenReason: {
    type: String,
    default: null
  }
}, { timestamps: true })

// 优化搜索
imageSchema.index({ name: 'text', md5: 'text', sha1: 'text', remarks: 'text', tags: 'text' })
imageSchema.index({ user: 1, date: -1 })
imageSchema.index({ album: 1, date: -1 })
imageSchema.index({ album: 1, mediaType: 1 })
imageSchema.index({ album: 1, capturedAt: -1 })
imageSchema.index({ album: 1, publishAt: 1 })
imageSchema.index({ capturedAt: 1 })
imageSchema.index({ isPublic: 1, date: -1 })
imageSchema.index({ tags: 1 })
imageSchema.index({ status: 1, album: 1 })
// 上传查重：按 MD5 精确命中相册内素材
imageSchema.index({ md5: 1, album: 1 })
imageSchema.index({ uploaderEmail: 1, user: 1 })
imageSchema.index({ album: 1, broken: 1 })
imageSchema.index({ sourcePageUrl: 1, sourceIndex: 1 })

// 图片增删改时刷新所属相册 updatedAt（圈子「最近更新时间」）
const touchAlbum = (albumId) => {
  if (!albumId) return
  Album.updateOne({ _id: albumId }, { $set: { updatedAt: new Date() } })
    .catch(err => console.error('touch album updatedAt 失败:', err.message))
}

imageSchema.post('save', (doc) => touchAlbum(doc.album))

imageSchema.pre('findOneAndDelete', async function () {
  const doc = await this.model.findOne(this.getFilter()).select('album').lean()
  this._touchedAlbum = doc?.album
})
imageSchema.post('findOneAndDelete', function () {
  touchAlbum(this._touchedAlbum)
})

imageSchema.pre('findOneAndUpdate', async function () {
  const doc = await this.model.findOne(this.getFilter()).select('album').lean()
  this._prevAlbum = doc?.album
})
imageSchema.post('findOneAndUpdate', async function () {
  const doc = await this.model.findOne(this.getFilter()).select('album').lean()
  touchAlbum(this._prevAlbum)
  touchAlbum(doc?.album)
})

imageSchema.pre('updateMany', async function () {
  this._prevAlbums = await this.model.distinct('album', this.getFilter())
})
imageSchema.post('updateMany', async function () {
  const postAlbums = await this.model.distinct('album', this.getFilter())
  const all = new Set([...(this._prevAlbums || []), ...postAlbums].filter(Boolean).map(String))
  all.forEach(id => touchAlbum(id))
})

imageSchema.pre('deleteOne', { document: false, query: true }, async function () {
  const doc = await this.model.findOne(this.getFilter()).select('album').lean()
  this._touchedAlbum = doc?.album
})
imageSchema.post('deleteOne', { document: false, query: true }, function () {
  touchAlbum(this._touchedAlbum)
})

imageSchema.pre('deleteMany', { document: false, query: true }, async function () {
  this._prevAlbums = await this.model.distinct('album', this.getFilter())
})
imageSchema.post('deleteMany', { document: false, query: true }, function () {
  const all = new Set((this._prevAlbums || []).filter(Boolean).map(String))
  all.forEach(id => touchAlbum(id))
})

export const Image = mongoose.model('Image', imageSchema) 