import mongoose from 'mongoose'

const MAX_MESSAGES = 200

const chatMessageSchema = new mongoose.Schema({
  role: {
    type: String,
    enum: ['user', 'assistant'],
    required: true
  },
  content: {
    type: String,
    required: true,
    maxlength: 20000
  },
  tool: { type: String, default: '' },
  createdAt: { type: Date, default: Date.now }
}, { _id: false })

const chatHistorySchema = new mongoose.Schema({
  user: { type: mongoose.Schema.Types.ObjectId, ref: 'User', required: true },
  agent: { type: mongoose.Schema.Types.ObjectId, ref: 'Agent', required: true },
  messages: { type: [chatMessageSchema], default: [] }
}, { timestamps: true })

chatHistorySchema.index({ user: 1, agent: 1 }, { unique: true })

chatHistorySchema.methods.appendExchange = function(userMsg, assistantMsg) {
  this.messages.push(
    { role: 'user', content: userMsg, createdAt: new Date() },
    { role: 'assistant', content: assistantMsg.content, tool: assistantMsg.tool || '', createdAt: new Date() }
  )
  if (this.messages.length > MAX_MESSAGES) {
    this.messages = this.messages.slice(this.messages.length - MAX_MESSAGES)
  }
}

const ChatHistory = mongoose.model('ChatHistory', chatHistorySchema)

export { ChatHistory, MAX_MESSAGES }
