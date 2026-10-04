import mongoose from 'mongoose'

const storageGroupSchema = new mongoose.Schema({
  // 组名，站点内唯一
  name: {
    type: String,
    required: true,
    unique: true,
    trim: true,
    maxlength: 50
  },
  // 绑定的存储源 id，一组绑定一个启用中的存储源
  storageSourceId: {
    type: String,
    required: true
  },
  // 是否启用，停用后组内用户回落站点默认存储源
  enabled: {
    type: Boolean,
    default: true
  }
}, { timestamps: true })

storageGroupSchema.index({ storageSourceId: 1 })

export const StorageGroup = mongoose.model('StorageGroup', storageGroupSchema)
