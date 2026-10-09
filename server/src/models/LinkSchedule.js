import mongoose from 'mongoose'

const linkScheduleSchema = new mongoose.Schema({
  url: {
    type: String,
    required: true,
    trim: true
  },
  pageFrom: {
    type: Number,
    default: 1,
    min: 1
  },
  pageTo: {
    type: Number,
    default: 1,
    min: 1
  },
  pageUrlPattern: {
    type: String,
    default: ''
  },
  selector: {
    type: String,
    default: '',
    maxlength: 200
  },
  // 收集间隔（分钟）
  intervalMinutes: {
    type: Number,
    default: 1440,
    min: 1
  },
  // 增量早停：某页无新增即结束（适配最新内容在第一页的倒序站点）
  earlyStop: {
    type: Boolean,
    default: true
  },
  enabled: {
    type: Boolean,
    default: true
  },
  lastRunAt: {
    type: Date,
    default: null
  },
  lastTaskId: {
    type: mongoose.Schema.Types.ObjectId,
    ref: 'ImportTask',
    default: null
  },
  createdBy: {
    type: mongoose.Schema.Types.ObjectId,
    ref: 'User',
    default: null
  }
}, { timestamps: true })

linkScheduleSchema.index({ enabled: 1, lastRunAt: 1 })

export const LinkSchedule = mongoose.model('LinkSchedule', linkScheduleSchema)
