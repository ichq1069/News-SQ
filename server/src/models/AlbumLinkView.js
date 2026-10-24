import mongoose from 'mongoose'

const albumLinkViewSchema = new mongoose.Schema({
  linkId: { type: Number, required: true },
  viewerHash: { type: String, default: '' },
  dateKey: { type: String, required: true },
  count: { type: Number, default: 0 },
  firstAt: { type: Date, default: Date.now },
  lastAt: { type: Date, default: Date.now },
  ipHash: { type: String, default: '' },
  uaHash: { type: String, default: '' }
}, { versionKey: false })

albumLinkViewSchema.index({ linkId: 1, viewerHash: 1, dateKey: 1 }, { unique: true })

export const AlbumLinkView = mongoose.model('AlbumLinkView', albumLinkViewSchema)
