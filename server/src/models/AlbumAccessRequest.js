import mongoose from 'mongoose'

const albumAccessRequestSchema = new mongoose.Schema({
  album: {
    type: mongoose.Schema.Types.ObjectId,
    ref: 'Album',
    required: true
  },
  user: {
    type: mongoose.Schema.Types.ObjectId,
    ref: 'User',
    required: true
  },
  status: {
    type: String,
    enum: ['pending', 'approved', 'rejected'],
    default: 'pending'
  },
  message: {
    type: String,
    maxlength: 200,
    default: ''
  },
  decidedAt: {
    type: Date,
    default: null
  }
}, { timestamps: true })

albumAccessRequestSchema.index({ album: 1, status: 1, createdAt: -1 })
albumAccessRequestSchema.index({ user: 1, createdAt: -1 })

export const AlbumAccessRequest = mongoose.model('AlbumAccessRequest', albumAccessRequestSchema)
