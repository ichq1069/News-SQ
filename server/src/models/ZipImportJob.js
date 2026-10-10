import mongoose from 'mongoose'

const zipImportJobSchema = new mongoose.Schema({
  token: {
    type: String,
    required: true,
    unique: true
  },
  status: {
    type: String,
    enum: ['pending', 'processing', 'done', 'failed'],
    default: 'pending'
  },
  user: {
    type: mongoose.Schema.Types.ObjectId,
    ref: 'User',
    default: null
  },
  tourist: {
    type: Boolean,
    default: false
  },
  ip: {
    type: String,
    default: ''
  },
  email: {
    type: String,
    default: ''
  },
  albumId: {
    type: mongoose.Schema.Types.ObjectId,
    ref: 'Album',
    default: null
  },
  isPublic: {
    type: Boolean,
    default: true
  },
  tags: {
    type: [String],
    default: []
  },
  zipPath: {
    type: String,
    required: true
  },
  total: {
    type: Number,
    default: 0
  },
  processed: {
    type: Number,
    default: 0
  },
  counts: {
    imported: { type: Number, default: 0 },
    md5Hits: { type: Number, default: 0 },
    phashHits: { type: Number, default: 0 },
    skippedNonImage: { type: Number, default: 0 },
    skippedTooLarge: { type: Number, default: 0 },
    skippedUnsafe: { type: Number, default: 0 },
    failed: { type: Number, default: 0 }
  },
  errors: {
    type: [{ name: String, reason: String }],
    default: []
  },
  failureReason: {
    type: String,
    default: ''
  },
  createdAt: {
    type: Date,
    default: Date.now
  },
  updatedAt: {
    type: Date,
    default: Date.now
  },
  expiresAt: {
    type: Date,
    default: () => new Date(Date.now() + 24 * 60 * 60 * 1000)
  }
}, { suppressReservedKeysWarning: true })

zipImportJobSchema.index({ expiresAt: 1 }, { expireAfterSeconds: 0 })
zipImportJobSchema.index({ user: 1, status: 1 })

export const ZipImportJob = mongoose.model('ZipImportJob', zipImportJobSchema)
