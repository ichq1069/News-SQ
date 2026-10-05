import mongoose from 'mongoose'

// Notion 存储源文件记录：filePath 为对外稳定链接的键，pageId 指向承载文件的 Notion 页
const notionStoredFileSchema = new mongoose.Schema({
  filePath: {
    type: String,
    required: true,
    unique: true
  },
  pageId: {
    type: String,
    required: true
  },
  fileUploadId: {
    type: String,
    default: null
  },
  filename: {
    type: String,
    default: ''
  },
  notionFileKey: {
    type: String,
    default: null
  },
  // 外链（external）文件的固定地址，可直接 302，无需回查 Notion
  sourceUrl: {
    type: String,
    default: ''
  },
  // 正文图片块 id（回填正文图时记录，解析时按块回查）
  blockId: {
    type: String,
    default: null
  },
  image: {
    type: mongoose.Schema.Types.ObjectId,
    ref: 'Image',
    default: null
  }
}, { timestamps: true })

notionStoredFileSchema.index({ pageId: 1 })
notionStoredFileSchema.index({ notionFileKey: 1 }, { unique: true, sparse: true })

export const NotionStoredFile = mongoose.model('NotionStoredFile', notionStoredFileSchema)
