import mongoose from 'mongoose'

const notionSyncSchema = new mongoose.Schema({
  image: {
    type: mongoose.Schema.Types.ObjectId,
    ref: 'Image',
    required: true,
    unique: true
  },
  pageId: {
    type: String,
    default: ''
  },
  status: {
    type: String,
    enum: ['synced', 'failed'],
    default: 'failed'
  },
  lastError: {
    type: String,
    default: ''
  },
  pushedAt: {
    type: Date,
    default: null
  }
}, { timestamps: true })

export const NotionSync = mongoose.model('NotionSync', notionSyncSchema)
