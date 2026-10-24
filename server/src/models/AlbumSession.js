import mongoose from 'mongoose'

const albumSessionSchema = new mongoose.Schema({
  album: { type: mongoose.Schema.Types.ObjectId, ref: 'Album', required: true, index: true },
  tokenHash: { type: String, required: true, unique: true },
  entryJti: { type: String, required: true, unique: true },
  linkId: { type: Number, required: true, index: true },
  viewerHash: { type: String, default: '' },
  dateMode: { type: String, default: '' },
  cutoff: { type: Date, default: null },
  dayStart: { type: Date, default: null },
  dayEnd: { type: Date, default: null },
  expiresAt: { type: Date, required: true },
  createdAt: { type: Date, default: Date.now }
}, { versionKey: false })

albumSessionSchema.index({ expiresAt: 1 }, { expireAfterSeconds: 0 })
albumSessionSchema.index({ linkId: 1, createdAt: -1 })

export const AlbumSession = mongoose.model('AlbumSession', albumSessionSchema)
