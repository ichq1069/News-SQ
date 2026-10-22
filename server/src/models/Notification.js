import mongoose from 'mongoose'

const notificationSchema = new mongoose.Schema(
  {
    type: {
      type: String,
      enum: ['tourist_upload', 'duplicate_upload', 'access_request'],
      required: true
    },
    title: { type: String, required: true },
    body: { type: String, default: '' },
    link: {
      path: { type: String, default: '/admin/albums' },
      query: { type: Object, default: () => ({}) }
    },
    // 已读管理员列表：未读 = 不含当前管理员的通知
    readBy: [{ type: mongoose.Schema.Types.ObjectId, ref: 'User' }]
  },
  { timestamps: true }
)

notificationSchema.index({ createdAt: -1 })
notificationSchema.index({ type: 1, createdAt: -1 })

export const Notification = mongoose.model('Notification', notificationSchema)
