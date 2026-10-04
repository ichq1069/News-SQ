import mongoose from 'mongoose'

const albumFollowSchema = new mongoose.Schema({
  user: {
    type: mongoose.Schema.Types.ObjectId,
    ref: 'User',
    required: true
  },
  album: {
    type: mongoose.Schema.Types.ObjectId,
    ref: 'Album',
    required: true
  }
}, { timestamps: true })

albumFollowSchema.index({ user: 1, album: 1 }, { unique: true })
albumFollowSchema.index({ album: 1, createdAt: -1 })

export const AlbumFollow = mongoose.model('AlbumFollow', albumFollowSchema)
