import express from 'express'
import { auth } from '../middleware/auth.js'
import { checkRole } from '../middleware/checkRole.js'
import { StorageGroup } from '../models/StorageGroup.js'
import { Config } from '../models/Config.js'
import { User } from '../models/User.js'

const router = express.Router()

// 查找启用中的存储源
const findEnabledSource = async (storageSourceId) => {
  const config = await Config.findOne()
  const sources = config?.storage?.sources || []
  return sources.find(s => s.id === storageSourceId && s.enabled) || null
}

// 获取存储组列表（附带绑定源信息）
router.get('/', auth, checkRole(['admin']), async (req, res) => {
  try {
    const groups = await StorageGroup.find().sort({ createdAt: -1 })
    const config = await Config.findOne()
    const sources = config?.storage?.sources || []
    const defaultSourceId = config?.storage?.defaultSourceId || ''
    const items = groups.map(group => {
      const item = group.toObject()
      const source = sources.find(s => s.id === item.storageSourceId)
      item.storageSourceName = source ? source.name : '（存储源已删除）'
      item.storageSourceType = source ? source.type : ''
      item.storageSourceEnabled = !!(source && source.enabled)
      item.isDefault = item.storageSourceId === defaultSourceId
      return item
    })
    res.json(items)
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 新建存储组
router.post('/', auth, checkRole(['admin']), async (req, res) => {
  try {
    const { name, storageSourceId, enabled = true } = req.body
    if (!name || !storageSourceId) {
      return res.status(400).json({ error: '组名和存储源为必填项' })
    }
    const source = await findEnabledSource(storageSourceId)
    if (!source) {
      return res.status(400).json({ error: '绑定的存储源不存在或未启用' })
    }
    const exists = await StorageGroup.findOne({ name })
    if (exists) {
      return res.status(400).json({ error: '存储组名称已存在' })
    }
    const group = await StorageGroup.create({ name, storageSourceId, enabled })
    res.json({ message: '存储组创建成功', group })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 更新存储组
router.patch('/:id', auth, checkRole(['admin']), async (req, res) => {
  try {
    const { id } = req.params
    const { name, storageSourceId, enabled } = req.body
    const group = await StorageGroup.findById(id)
    if (!group) {
      return res.status(404).json({ error: '存储组不存在' })
    }
    if (name !== undefined) {
      const exists = await StorageGroup.findOne({ name, _id: { $ne: id } })
      if (exists) {
        return res.status(400).json({ error: '存储组名称已存在' })
      }
      group.name = name
    }
    if (storageSourceId !== undefined) {
      const source = await findEnabledSource(storageSourceId)
      if (!source) {
        return res.status(400).json({ error: '绑定的存储源不存在或未启用' })
      }
      group.storageSourceId = storageSourceId
    }
    if (enabled !== undefined) {
      group.enabled = !!enabled
    }
    await group.save()
    res.json({ message: '存储组更新成功', group })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 删除存储组（组内用户自动回到站点默认存储源）
router.delete('/:id', auth, checkRole(['admin']), async (req, res) => {
  try {
    const { id } = req.params
    const group = await StorageGroup.findById(id)
    if (!group) {
      return res.status(404).json({ error: '存储组不存在' })
    }
    await StorageGroup.deleteOne({ _id: id })
    await User.updateMany({ storageGroupId: id }, { $set: { storageGroupId: null } })
    res.json({ message: '存储组删除成功' })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

export default router
