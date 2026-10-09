import mongoose from 'mongoose'

const linkEntrySchema = new mongoose.Schema({
  url: {
    type: String,
    required: true,
    trim: true,
    unique: true
  },
  title: {
    type: String,
    default: '',
    maxlength: 300
  },
  sourceListUrl: {
    type: String,
    default: ''
  },
  status: {
    type: String,
    enum: ['unimported', 'imported'],
    default: 'unimported'
  },
  importedAt: {
    type: Date,
    default: null
  },
  createdBy: {
    type: mongoose.Schema.Types.ObjectId,
    ref: 'User',
    default: null
  }
}, { timestamps: true })

linkEntrySchema.index({ status: 1 })
linkEntrySchema.index({ createdAt: -1 })

export const LinkEntry = mongoose.model('LinkEntry', linkEntrySchema)
