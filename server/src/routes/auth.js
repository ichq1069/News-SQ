import express from 'express'
import jwt from 'jsonwebtoken'
import mongoose from 'mongoose'
import bcrypt from 'bcryptjs'
import { User } from '../models/User.js'
import { auth } from '../middleware/auth.js'
import { Config } from '../models/Config.js'
import { Image } from '../models/Image.js'
import { deleteImage } from '../utils/deleteImage.js'
import { sendVerificationCode } from '../utils/mailer.js'
import { InviteCode } from '../models/InviteCode.js'
import { VerificationCode } from '../models/VerificationCode.js'
import { Album } from '../models/Album.js'
import { AlbumFollow } from '../models/AlbumFollow.js'
import { AlbumAccessRequest } from '../models/AlbumAccessRequest.js'
import { TouristUploadAudit } from '../models/TouristUploadAudit.js'
import { describeActiveStorage } from '../utils/storage.js'
import { sanitizeTags, TAGS_MAX_COUNT } from '../utils/tags.js'
import { sendAlbumNotify, albumRequestMail, imageReviewMail } from '../utils/mailer.js'
import { attachCoverFallback, attachCoverFallbackOne } from '../utils/cover.js'
import { notifyMiniReview } from '../services/xhsClient.js'

const router = express.Router()

// 将游客上传（指定邮箱且未关联账户）的图片关联到当前用户，幂等
const linkTouristImages = async (user) => {
  try {
    await Image.updateMany(
      { uploaderEmail: user.email, user: null },
      { $set: { user: user._id } }
    )
  } catch (error) {
    console.error('关联历史游客图片失败:', error.message)
  }
}

// 过滤出合法的图片ID，避免非法 ObjectId 触发 500
const pickImageIds = (imageIds) => (Array.isArray(imageIds) ? imageIds.filter(id => mongoose.isValidObjectId(id)) : [])

// 获取站点配置
router.post('/config', async (req, res) => {
  try {
    let config = await Config.findOne()
    if (!config) {
      return res.status(404).json({ error: config })
    }
    const { upload, site, ai, smtp, oauth, registration, thumbnail } = config
    const storage = await describeActiveStorage(req.user || null, config)
    res.json({
      upload,
      thumbnail,
      site,
      storage,
      registration: {
        enabled: registration?.enabled !== false,
        mode: ['direct', 'verify_code', 'invite_code'].includes(registration?.mode)
          ? registration.mode
          : 'verify_code'
      },
      ai: {
        enabled: ai.enabled
      },
      smtp: {
        enabled: smtp.enabled
      },
      oauth: {
        enabled: oauth.enabled,
        github: {
          enabled: oauth.github.enabled
        },
        google: {
          enabled: oauth.google.enabled
        },
        linuxdo: {
          enabled: oauth.linuxdo.enabled
        }
      }
    })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 获取当前用户信息
router.post('/info', auth, async (req, res) => {
  try {
    const user = await User.findById(req.user._id).select('-password')
    if (!user) {
      return res.status(404).json({ error: '用户不存在' })
    }
    const { _id, username, role, status, email, founder, avatar, oauth } = user
    // 更新最后登录时间
    user.lastLogin = Date.now()
    await user.save()
    const storage = await describeActiveStorage(user)
    res.json({
      _id,
      username,
      role,
      status,
      email,
      founder,
      avatar,
      oauth,
      storage
    })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 获取我的图片列表
router.post('/my', auth, async (req, res) => {
  try {
    const { page, limit, albumId } = req.body
    const userId = req.user._id

    const pageMath = Math.max(1, parseInt(page))
    const limitMath = Math.max(1, parseInt(limit))
    const skip = (pageMath - 1) * limitMath

    const query = { user: userId }

    if (albumId === 'standalone') {
      // 查询不属于任何相册的图片
      query.album = null
    } else if (albumId) {
      // 查询属于特定相册的图片
      query.album = albumId
    } else {
      // 默认查询所有图片，包括相册内的和独立的 (或者只查独立的？根据前端需求调整)
      // 目前保持查所有，前端可以再做分组
      // 如果只想查独立的，可以将 albumId 默认设为 'standalone' 或 null 在前端控制
    }

    const images = await Image.find(query)
      .sort({ date: -1 })
      .populate('user', 'username')
      .skip(skip)
      .limit(limitMath)

    const total = await Image.countDocuments(query)

    res.json({ images, total })
  } catch ({ message }) {
    console.error('获取我的图片列表失败:', message)
    res.status(500).json({ error: message })
  }
})

// 删除图片
router.delete('/images/:id', auth, async (req, res) => {
  try {
    const image = await Image.findOne({
      _id: req.params.id,
      user: req.user._id
    })
    if (!image) {
      return res.status(404).json({ error: '图片不存在' })
    }
    await deleteImage(image, req.params.id)
    res.json({ message: '删除成功' })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 发送注册验证码
router.post('/register/send-code', async (req, res) => {
  try {
    const { email, username } = req.body
    const config = await Config.findOne()
    // 检查是否开启注册
    if (!config.registration?.enabled) {
      return res.status(403).json({ error: '注册已关闭' })
    }
    // 仅「邮箱验证码」模式才需要发送验证码
    if (config.registration?.mode !== 'verify_code') {
      return res.status(400).json({ error: '当前注册方式无需验证码' })
    }
    // 验证码依赖 SMTP 通道
    if (!config.smtp?.enabled) {
      return res.status(400).json({ error: '未开启邮箱验证功能' })
    }
    // 检查用户名是否已存在
    const existingUsername = await User.findOne({ username })
    if (existingUsername) {
      return res.status(400).json({ error: '用户名已存在' })
    }
    // 检查邮箱是否已注册
    const existingUser = await User.findOne({ email })
    if (existingUser) {
      return res.status(400).json({ error: '该邮箱已注册' })
    }
    // 存储验证码
    let verificationCodeRecord = await VerificationCode.findOne({ email, type: 'register' })
    if (!verificationCodeRecord) {
      verificationCodeRecord = new VerificationCode({ email, type: 'register' })
    }
    // 生成验证码并设置过期时间为 5 分钟
    const code = verificationCodeRecord.generateCode()
    verificationCodeRecord.setExpires(5 * 60 * 1000)
    await verificationCodeRecord.save()
    // 发送验证码邮件
    await sendVerificationCode(email, code, 'register')
    res.json({ message: '验证码已发送' })
  } catch ({ message }) {
    console.error('发送注册验证码失败:', message)
    res.status(500).json({ error: message })
  }
})

// 注册接口
router.post('/register', async (req, res) => {
  try {
    const { username, password, email, code, inviteCode, ip } = req.body
    const config = await Config.findOne()
    const { site, smtp } = config
    // 检查是否开启注册
    if (!config.registration?.enabled) {
      return res.status(403).json({ error: '注册已关闭' })
    }
    // 检查是否开启邀请码注册（仅 invite_code 模式需要）
    if (config.registration?.mode === 'invite_code') {
      if (!inviteCode) {
        return res.status(400).json({ error: '需要提供邀请码才能注册' })
      }
      const codeRecord = await InviteCode.findOne({ code: inviteCode })
      if (!codeRecord || codeRecord.status === 'used') {
        return res.status(400).json({ error: '无效的邀请码或邀请码已被使用' })
      }
    }
    // 检查用户名是否已存在
    const existingUsername = await User.findOne({ username })
    if (existingUsername) {
      return res.status(400).json({ error: '用户名已存在' })
    }
    // 检查邮箱是否已注册
    const existingEmail = await User.findOne({ email })
    if (existingEmail) {
      return res.status(400).json({ error: '邮箱已被注册' })
    }
    // 邮箱验证码仅在 verify_code 模式且 SMTP 可用时要求（SMTP 未启用时按直接注册处理）
    if (config.registration?.mode === 'verify_code' && smtp.enabled) {
      if (!code) {
        return res.status(400).json({ error: '请输入验证码' })
      }
      // 查找验证码记录并验证
      const verificationCodeRecord = await VerificationCode.findOne({ email, type: 'register' })
      if (!verificationCodeRecord || verificationCodeRecord.code !== code || verificationCodeRecord.expires < new Date()) {
        // 验证失败或过期后删除该记录
        if (verificationCodeRecord) {
          await VerificationCode.deleteOne({ _id: verificationCodeRecord._id })
        }
        return res.status(400).json({ error: '验证码错误或已过期' })
      }
      // 验证成功后删除记录
      await VerificationCode.deleteOne({ _id: verificationCodeRecord._id })
    }
    // 密码长度验证
    if (!password || password.length < 6) {
      return res.status(400).json({ error: '密码长度不能小于6位' })
    }
    // 查询当前用户列表数量，确定是否为创始人
    const userCount = await User.countDocuments()
    // 创建新用户
    const user = new User({
      ip: {
        ipv4: ip?.ipv4,
        ipv6: ip?.ipv6
      },
      username,
      password,
      email,
      role: !userCount ? 'admin' : 'user',
      founder: !userCount ? true : false,
      lastLogin: Date.now(),
      status: 'active'
    })
    await user.save()
    // 关联该邮箱的历史游客上传图片（幂等）
    await linkTouristImages(user)
    // 如果使用了邀请码，更新邀请码状态（仅 invite_code 模式）
    if (config.registration?.mode === 'invite_code' && inviteCode) {
      const codeRecord = await InviteCode.findOne({ code: inviteCode })
      if (codeRecord) {
        codeRecord.status = 'used'
        codeRecord.usedBy = user._id
        codeRecord.usedAt = new Date()
        await codeRecord.save()
      }
    }
    res.status(201).json({
      message: '注册成功',
      token: jwt.sign({ userId: user._id, role: user.role }, process.env.JWT_SECRET),
      user: {
        _id: user._id,
        username: user.username,
        role: user.role,
        status: user.status,
        email: user.email,
        founder: user.founder,
        avatar: user.avatar, // 确保返回 avatar 字段
        oauth: user.oauth // 确保返回 oauth 字段
      }
    })
  } catch ({ message }) {
    res.status(400).json({ error: message })
  }
})

// 登录账号
router.post('/login', async (req, res) => {
  try {
    const { username, password } = req.body
    const user = await User.findOne({ username })
    if (!user || !(await user.comparePassword(password))) {
      throw new Error('用户名或密码错误')
    }
    const { _id, role, status, email, founder, avatar, oauth } = user
    if (status === 'disabled') {
      throw new Error('账号已被禁用')
    }
    // 更新最后登录时间
    user.lastLogin = Date.now()
    await user.save()
    // 关联该邮箱的历史游客上传图片（幂等）
    await linkTouristImages(user)
    const token = jwt.sign({ userId: _id, role }, process.env.JWT_SECRET)
    res.json({
      token,
      user: {
        _id,
        username,
        role,
        status,
        email,
        founder,
        avatar,
        oauth
      }
    })
  } catch ({ message }) {
    res.status(400).json({ error: message })
  }
})

// 发送验证码
router.post('/send-code', async (req, res) => {
  try {
    const { email, type } = req.body
    const { smtp } = await Config.findOne()
    // 检查是否开启邮箱验证
    if (!smtp.enabled) {
      return res.status(400).json({ error: '未开启邮箱验证功能' })
    }
    const user = await User.findOne({ email })
    if (!user) {
      return res.status(404).json({ error: '用户不存在' })
    }
    // 存储验证码
    let verificationCodeRecord = await VerificationCode.findOne({ email, type })
    if (!verificationCodeRecord) {
      verificationCodeRecord = new VerificationCode({ email, type })
    }
    // 生成验证码并设置过期时间为 5 分钟
    const code = verificationCodeRecord.generateCode()
    verificationCodeRecord.setExpires(5 * 60 * 1000)
    await verificationCodeRecord.save()
    // 发送验证码邮件
    await sendVerificationCode(email, code, type)
    res.json({ message: '验证码已发送' })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 验证验证码
router.post('/verify-code', async (req, res) => {
  try {
    const { email, code } = req.body
    if (!email) {
      return res.status(400).json({ error: '邮箱为空' })
    }
    if (!code) {
      return res.status(400).json({ error: '请输入验证码' })
    }
    const user = await User.findOne({ email })
    if (!user) {
      return res.status(404).json({ error: '用户不存在' })
    }
    // 查找验证码记录并验证
    const verificationCodeRecord = await VerificationCode.findOne({ email })
    if (!verificationCodeRecord || verificationCodeRecord.code !== code || verificationCodeRecord.expires < new Date()) {
      // 验证失败或过期后删除该记录
      if (verificationCodeRecord) {
        await VerificationCode.deleteOne({ _id: verificationCodeRecord._id })
      }
      return res.status(400).json({ error: '验证码错误或已过期' })
    }
    // 验证成功后删除记录
    await VerificationCode.deleteOne({ _id: verificationCodeRecord._id })
    // 生成临时令牌
    const token = jwt.sign(
      { userId: user._id, type: 'reset' },
      process.env.JWT_SECRET,
      { expiresIn: '15m' }
    )
    res.json({ token })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 重置密码
router.post('/reset-password', async (req, res) => {
  try {
    const { token, password } = req.body
    const decoded = jwt.verify(token, process.env.JWT_SECRET)
    if (decoded.type !== 'reset') {
      return res.status(400).json({ error: '无效的令牌' })
    }
    const user = await User.findById(decoded.userId)
    if (!user) {
      return res.status(404).json({ error: '用户不存在' })
    }
    if (password.length < 6) {
      return res.status(400).json({ error: '密码长度不能小于6位' })
    }
    // 更新密码
    user.password = password
    user.verificationCode = null // 清除验证码
    await user.save()
    res.json({ message: '密码重置成功' })
  } catch ({ message }) {
    if (message === 'jwt expired') {
      return res.status(400).json({ error: '令牌已过期' })
    }
    res.status(500).json({ error: message })
  }
})

// 修改密码
router.post('/change-password', auth, async (req, res) => {
  try {
    const { oldPassword, newPassword } = req.body
    const user = await User.findById(req.user._id)
    // 验证旧密码
    if (!(await user.comparePassword(oldPassword))) {
      return res.status(400).json({ error: '旧密码错误' })
    }
    if (newPassword.length < 6) {
      return res.status(400).json({ error: '新密码长度不能小于6位' })
    }
    // 更新密码
    user.password = newPassword
    await user.save()
    res.json({ message: '密码修改成功' })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 给新邮箱发送验证码
router.post('/user/send-code', auth, async (req, res) => {
  try {
    const { email, type } = req.body
    const config = await Config.findOne()
    // 检查是否开启邮箱验证
    if (!config.smtp.enabled) {
      return res.status(400).json({ error: '未开启邮箱验证功能' })
    }
    const user = await User.findById(req.user._id)
    if (!user) {
      return res.status(404).json({ error: '用户不存在' })
    }
    // 存储验证码
    let verificationCodeRecord = await VerificationCode.findOne({ email, type })
    if (!verificationCodeRecord) {
      verificationCodeRecord = new VerificationCode({ email, type })
    }
    // 生成验证码并设置过期时间为 5 分钟
    const code = verificationCodeRecord.generateCode()
    verificationCodeRecord.setExpires(5 * 60 * 1000)
    await verificationCodeRecord.save()
    await user.save()
    // 发送验证码邮件
    await sendVerificationCode(email, code, type)
    res.json({ message: '验证码已发送' })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 验证邮箱验证码
router.post('/user/verify-code', auth, async (req, res) => {
  try {
    const { email, code } = req.body
    if (!email || !code) {
      return res.status(400).json({ error: '邮箱或验证码为空' })
    }
    const user = await User.findById(req.user._id)
    if (!user) {
      return res.status(404).json({ error: '用户不存在' })
    }
    // 查找验证码记录并验证
    const verificationCodeRecord = await VerificationCode.findOne({ email })
    if (!verificationCodeRecord || verificationCodeRecord.code !== code || verificationCodeRecord.expires < new Date()) {
      // 验证失败或过期后删除该记录
      if (verificationCodeRecord) {
        await VerificationCode.deleteOne({ _id: verificationCodeRecord._id })
      }
      return res.status(400).json({ error: '验证码错误或已过期' })
    }
    // 验证成功后删除记录
    await VerificationCode.deleteOne({ _id: verificationCodeRecord._id })
    user.email = email
    await user.save()
    res.json({ message: '邮箱修改成功' })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 创建相册
router.post('/albums', auth, async (req, res) => {
  try {
    const { name, permission, tags, coverImage, accessPassword, allowTouristUpload } = req.body
    const userId = req.user._id

    if (!name) {
      return res.status(400).json({ error: '相册名称为必填项' })
    }
    const album = new Album({
      name,
      user: userId,
      permission: permission || 'public',
      tags: tags || [],
      coverImage: coverImage || null,
      allowTouristUpload: !!allowTouristUpload
    })
    if (permission === 'restricted' && accessPassword) {
      album.accessPassword = await bcrypt.hash(String(accessPassword), 10)
    }
    await album.save()
    res.status(201).json({ message: '相册创建成功', album: album.toObject({ virtuals: false, transform: (doc, ret) => { delete ret.accessPassword; return ret } }) })
  } catch ({ message }) {
    console.error('创建相册失败:', message)
    res.status(500).json({ error: message })
  }
})

// 获取我的相册列表
router.post('/albums/my', auth, async (req, res) => {
  try {
    const { page, limit } = req.body // 可以添加分页参数
    const userId = req.user._id

    // 相册列表附图片数量，按最近更新排序
    const [aggregated] = await Album.aggregate([
      { $match: { user: userId } },
      { $lookup: { from: 'images', localField: '_id', foreignField: 'album', as: 'imgDocs' } },
      { $addFields: { imageCount: { $size: '$imgDocs' } } },
      { $project: { imgDocs: 0 } },
      { $sort: { updatedAt: -1 } },
      { $facet: {
        list: [],
        total: [{ $count: 'count' }]
      } }
    ])
    const albums = await Album.populate(aggregated.list, [
      { path: 'coverImage', select: 'thumb url' }
    ])

    // 可以同时获取独立图片的数量
    const standaloneCount = await Image.countDocuments({ user: userId, album: null })
    await attachCoverFallback(albums)
    res.json({ albums, standaloneCount })
  } catch ({ message }) {
    console.error('获取我的相册列表失败:', message)
    res.status(500).json({ error: message })
  }
})

// 获取单个相册详情
router.get('/albums/:id', auth, async (req, res) => {
  try {
    const { id } = req.params
    const userId = req.user._id
    const album = await (req.user.role === 'admin'
      ? Album.findById(id)
      : Album.findOne({ _id: id, user: userId })
    )
      .populate('coverImage', 'thumb url')
      .populate('whitelist', 'username avatar')
      .select('-accessPassword')
    if (!album) {
      return res.status(404).json({ error: '相册不存在或无权访问' })
    }
    await attachCoverFallbackOne(album)
    res.json({ album })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})


// 更新相册
router.patch('/albums/:id', auth, async (req, res) => {
  try {
    const { id } = req.params
    const userId = req.user._id
    const updates = req.body
    const album = await Album.findOne({ _id: id, user: userId })
    if (!album) {
      return res.status(404).json({ error: '相册不存在或无权修改' })
    }
    // 允许更新的字段
    const allowedUpdates = ['name', 'permission', 'coverImage', 'allowTouristUpload']
    const actualUpdates = {}
    Object.keys(updates).forEach(key => {
      if (allowedUpdates.includes(key)) {
        actualUpdates[key] = updates[key]
      }
    })
    // 访问密码：字符串为重设，null 为清除
    if ('accessPassword' in updates) {
      if (updates.accessPassword === null || updates.accessPassword === '') {
        actualUpdates.accessPassword = null
      } else if (typeof updates.accessPassword === 'string') {
        actualUpdates.accessPassword = await bcrypt.hash(updates.accessPassword, 10)
      }
    }
    if (Object.keys(actualUpdates).length === 0) {
      return res.status(400).json({ error: '没有要更新的字段' })
    }
    // 降级为私有：移除他人关注、清空关注数、驳回待审批申请
    if (actualUpdates.permission === 'private' && album.permission !== 'private') {
      await AlbumFollow.deleteMany({ album: album._id })
      await AlbumAccessRequest.updateMany(
        { album: album._id, status: 'pending' },
        { $set: { status: 'rejected', decidedAt: new Date() } }
      )
      actualUpdates.followerCount = 0
    }
    Object.assign(album, actualUpdates)
    await album.save()
    const updatedAlbum = await Album.findById(album._id)
      .populate('coverImage', 'thumb url')
      .select('-accessPassword')
    await attachCoverFallbackOne(updatedAlbum)
    res.json({ message: '相册更新成功', album: updatedAlbum })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 删除相册
router.delete('/albums/:id', auth, async (req, res) => {
  try {
    const { id } = req.params
    const userId = req.user._id
    const album = await Album.findOne({ _id: id, user: userId })
    if (!album) {
      return res.status(404).json({ error: '相册不存在或无权删除' })
    }
    await Image.updateMany({ album: id }, { $set: { album: null } })
    await AlbumFollow.deleteMany({ album: id })
    await AlbumAccessRequest.deleteMany({ album: id })
    await album.deleteOne()
    res.json({ message: '相册删除成功' })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// ===== 私域白名单与审批 =====

// 添加白名单用户名
router.post('/albums/:id/whitelist', auth, async (req, res) => {
  try {
    const { id } = req.params
    const { username } = req.body
    const album = await (req.user.role === 'admin'
      ? Album.findById(id)
      : Album.findOne({ _id: id, user: req.user._id }))
    if (!album) {
      return res.status(404).json({ error: '相册不存在或无权管理' })
    }
    if (!username || !String(username).trim()) {
      return res.status(400).json({ error: '请输入用户名' })
    }
    const target = await User.findOne({ username: String(username).trim() })
    if (!target) {
      return res.status(400).json({ error: '用户不存在' })
    }
    if (String(target._id) === String(album.user)) {
      return res.status(400).json({ error: '相册创建者默认可访问' })
    }
    album.whitelist.addToSet(target._id)
    await album.save()
    // 白名单生效后自动通过其待审批申请
    await AlbumAccessRequest.updateMany(
      { album: album._id, user: target._id, status: 'pending' },
      { $set: { status: 'approved', decidedAt: new Date() } }
    )
    res.json({ message: '已加入白名单', user: { _id: target._id, username: target.username } })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 移除白名单用户
router.delete('/albums/:id/whitelist/:userId', auth, async (req, res) => {
  try {
    const { id, userId } = req.params
    const album = await (req.user.role === 'admin'
      ? Album.findById(id)
      : Album.findOne({ _id: id, user: req.user._id }))
    if (!album) {
      return res.status(404).json({ error: '相册不存在或无权管理' })
    }
    if (!mongoose.isValidObjectId(userId)) {
      return res.status(400).json({ error: '用户 ID 格式错误' })
    }
    album.whitelist = album.whitelist.filter(uid => String(uid) !== String(userId))
    await album.save()
    res.json({ message: '已移出白名单' })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 访问申请列表（相册主）
router.get('/albums/:id/access-requests', auth, async (req, res) => {
  try {
    const { id } = req.params
    const album = await (req.user.role === 'admin'
      ? Album.findById(id)
      : Album.findOne({ _id: id, user: req.user._id }))
    if (!album) {
      return res.status(404).json({ error: '相册不存在或无权查看' })
    }
    const { status } = req.query
    const filter = { album: album._id }
    if (status && ['pending', 'approved', 'rejected'].includes(status)) {
      filter.status = status
    }
    const requests = await AlbumAccessRequest.find(filter)
      .sort({ createdAt: -1 })
      .populate('user', 'username avatar')
      .limit(100)
    res.json({ requests })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 审批访问申请：approve 加入白名单 / reject 驳回
router.patch('/access-requests/:id', auth, async (req, res) => {
  try {
    const { id } = req.params
    const { action } = req.body
    if (!['approve', 'reject'].includes(action)) {
      return res.status(400).json({ error: 'action 须为 approve 或 reject' })
    }
    if (!mongoose.isValidObjectId(id)) {
      return res.status(400).json({ error: '申请 ID 格式错误' })
    }
    const request = await AlbumAccessRequest.findById(id)
    if (!request) {
      return res.status(404).json({ error: '申请不存在' })
    }
    const album = await (req.user.role === 'admin'
      ? Album.findById(request.album)
      : Album.findOne({ _id: request.album, user: req.user._id }))
    if (!album) {
      return res.status(404).json({ error: '相册不存在或无权审批' })
    }
    if (request.status !== 'pending') {
      return res.status(200).json({ message: '申请已处理', request })
    }
    if (action === 'approve') {
      album.whitelist.addToSet(request.user)
      await album.save()
      request.status = 'approved'
      // 自动关注：幂等，首次加入才累加关注数
      try {
        if (String(album.user) !== String(request.user)) {
          const follow = await AlbumFollow.findOneAndUpdate(
            { user: request.user, album: album._id },
            { $setOnInsert: { user: request.user, album: album._id } },
            { upsert: true, new: false, rawResult: true }
          )
          if (!follow.value) {
            await Album.updateOne({ _id: album._id }, { $inc: { followerCount: 1 } })
          }
        }
      } catch (error) {
        console.error('审批自动关注失败:', error.message)
      }
    } else {
      request.status = 'rejected'
    }
    request.decidedAt = new Date()
    await request.save()
    // 通知申请人（fire-and-forget，失败不影响审批）
    try {
      const applicant = await User.findById(request.user).select('email username')
      const mail = await albumRequestMail({
        kind: action === 'approve' ? 'approved' : 'rejected',
        albumName: album.name,
        applicant: applicant?.username || ''
      })
      sendAlbumNotify({ to: applicant?.email, subject: mail.subject, html: mail.html })
    } catch (error) {
      console.error('审批通知触发失败:', error.message)
    }
    res.json({ message: action === 'approve' ? '已通过申请' : '已驳回申请', request })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// ===== 游客上传审核 =====

// 查看待审核图片（相册主可见自己相册，管理员可见全部）
router.get('/albums/:id/tourist-uploads', auth, async (req, res) => {
  try {
    const { id } = req.params
    const { status = 'pending' } = req.query
    const album = await Album.findById(id)
    if (!album) {
      return res.status(404).json({ error: '相册不存在' })
    }
    if (String(album.user) !== String(req.user._id) && req.user.role !== 'admin') {
      return res.status(403).json({ error: '无权查看该相册的审核队列' })
    }
    const filter = { album: album._id, status }
    const images = await Image.find(filter).sort({ createdAt: -1 }).limit(100)
    res.json({ images })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 审核游客上传图片（通过/拒绝），幂等
const reviewTouristUpload = async (req, res, action) => {
  try {
    const { id, imageId } = req.params
    const { reason } = req.body
    if (!mongoose.isValidObjectId(imageId)) {
      return res.status(400).json({ error: '图片 ID 格式错误' })
    }
    const album = await Album.findById(id)
    if (!album) {
      return res.status(404).json({ error: '相册不存在' })
    }
    if (String(album.user) !== String(req.user._id) && req.user.role !== 'admin') {
      return res.status(403).json({ error: '无权审核该相册' })
    }
    const image = await Image.findOne({ _id: imageId, album: album._id })
    if (!image) {
      return res.status(404).json({ error: '图片不存在或不属于该相册' })
    }
    if (image.status !== 'pending') {
      return res.status(409).json({ error: '该图片已被处理', status: image.status })
    }
    const uploaderEmail = image.uploaderEmail
    image.status = action === 'approve' ? 'approved' : 'rejected'
    if (action === 'approve' && (image.reviewSource || image.uploaderEmail)) {
      // 游客/非相册主投递按推送相册时间参与默认排序，EXIF 旧日期不参与
      const pushTime = image.createdAt || new Date()
      image.capturedAt = pushTime
      image.date = pushTime
    }
    await image.save()
    // 审核留痕
    await TouristUploadAudit.create({
      image: image._id,
      album: album._id,
      reviewer: req.user._id,
      action,
      reason: action === 'reject' ? (reason || '') : ''
    })
    // 邮箱通知上传者（fire-and-forget）
    if (uploaderEmail) {
      try {
        // 图片审核结果使用独立文案，区别于相册访问申请通过/驳回
        const mail = await imageReviewMail({
          kind: action === 'approve' ? 'approved' : 'rejected',
          albumName: album.name,
          filename: image.name,
          reason: action === 'reject' ? (reason || '') : ''
        })
        sendAlbumNotify({ to: uploaderEmail, subject: mail.subject, html: mail.html })
      } catch (notifyError) {
        console.error('审核通知触发失败:', notifyError.message)
      }
    }
    // 小程序上传的图片审核完成后回传 XHS，用户已授权时发送订阅消息
    if (uploaderEmail && uploaderEmail.startsWith('mini-')) {
      notifyMiniReview({
        album_id: String(album._id),
        image_id: String(image._id),
        image_name: image.name || '',
        status: action === 'approve' ? 'approved' : 'rejected',
        reason: action === 'reject' ? (reason || '') : '',
        uploader_email: uploaderEmail
      }).catch((error) => {
        console.error('审核结果回传 XHS 失败:', error.message)
      })
    }
    res.json({ message: action === 'approve' ? '已通过' : '已拒绝', image })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
}

router.post('/albums/:id/tourist-uploads/:imageId/approve', auth, async (req, res) => {
  await reviewTouristUpload(req, res, 'approve')
})

router.post('/albums/:id/tourist-uploads/:imageId/reject', auth, async (req, res) => {
  await reviewTouristUpload(req, res, 'reject')
})

// ===== 关注与动态 =====

// 关注/取关切换（仅公开与私域相册）
router.post('/albums/:id/follow', auth, async (req, res) => {
  try {
    const { id } = req.params
    const userId = req.user._id
    if (!mongoose.isValidObjectId(id)) {
      return res.status(400).json({ error: '相册 ID 格式错误' })
    }
    const album = await Album.findById(id)
    if (!album || album.permission === 'private') {
      return res.status(404).json({ error: '相册不存在或不可关注' })
    }
    if (String(album.user) === String(userId)) {
      return res.status(400).json({ error: '无需关注自己的相册' })
    }
    const removed = await AlbumFollow.findOneAndDelete({ user: userId, album: album._id })
    if (removed) {
      await Album.updateOne({ _id: album._id }, { $inc: { followerCount: -1 } })
    } else {
      await AlbumFollow.create({ user: userId, album: album._id })
      await Album.updateOne({ _id: album._id }, { $inc: { followerCount: 1 } })
    }
    const fresh = await Album.findById(album._id).select('followerCount')
    res.json({ following: !removed, followerCount: Math.max(0, fresh?.followerCount || 0) })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 我的关注相册列表（按相册最近更新排序）
router.post('/follow/albums', auth, async (req, res) => {
  try {
    const userId = req.user._id
    const follows = await AlbumFollow.find({ user: userId })
      .sort({ createdAt: -1 })
      .populate({
        path: 'album',
        select: '-accessPassword',
        populate: [
          { path: 'coverImage', select: 'thumb url' },
          { path: 'user', select: 'username' }
        ]
      })
    const albums = follows.map(f => f.album).filter(a => a && a.permission !== 'private')
    albums.sort((a, b) => new Date(b.updatedAt) - new Date(a.updatedAt))
    const counts = await Album.aggregate([
      { $match: { _id: { $in: albums.map(a => a._id) } } },
      { $lookup: { from: 'images', localField: '_id', foreignField: 'album', pipeline: [{ $match: { status: { $nin: ['pending', 'rejected'] } } }], as: 'imgDocs' } },
      { $addFields: { imageCount: { $size: '$imgDocs' } } },
      { $project: { imageCount: 1 } }
    ])
    const countMap = Object.fromEntries(counts.map(c => [String(c._id), c.imageCount]))
    await attachCoverFallback(albums)
    res.json({
      albums: albums.map(a => ({ ...a.toObject(), imageCount: countMap[String(a._id)] || 0 }))
    })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 动态 feed：我的最新图片流水（仅本人已通过审核的图片）
router.post('/follow/feed', auth, async (req, res) => {
  try {
    const userId = req.user._id
    const { page = 1, limit = 20 } = req.body
    const pageMath = Math.max(1, parseInt(page))
    const limitMath = Math.min(50, Math.max(1, parseInt(limit)))
    const skip = (pageMath - 1) * limitMath
    const query = { user: userId, status: 'approved' }
    const [images, total] = await Promise.all([
      Image.find(query)
        .sort({ createdAt: -1 })
        .skip(skip)
        .limit(limitMath)
        .select('url thumb type date album user mediaType duration width height')
        .populate('album', 'name permission coverImage'),
      Image.countDocuments(query)
    ])
    await attachCoverFallback(images.map((image) => image.album).filter(Boolean))
    res.json({ images, total })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})


// 批量移动图片到相册（albumId 传 null 移出为独立图片）
router.patch('/images/album/batch', auth, async (req, res) => {
  try {
    const { albumId } = req.body
    const imageIds = pickImageIds(req.body.imageIds)
    if (imageIds.length === 0) {
      return res.status(400).json({ error: '请选择要移动的图片' })
    }
    if (imageIds.length > 200) {
      return res.status(400).json({ error: '单次最多移动 200 张图片' })
    }
    const userId = req.user._id
    if (albumId) {
      const album = await Album.findOne({ _id: albumId, user: userId })
      if (!album) {
        return res.status(404).json({ error: '相册不存在或无权操作' })
      }
    }
    const result = await Image.updateMany(
      { _id: { $in: imageIds }, user: userId },
      { album: albumId || null }
    )
    res.json({
      message: albumId ? `已将 ${result.modifiedCount} 张图片加入相册` : `已将 ${result.modifiedCount} 张图片移出相册`,
      modified: result.modifiedCount
    })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 将图片添加到相册 或 从相册移除
router.patch('/images/:id/album', auth, async (req, res) => {
  try {
    const { id } = req.params
    const { albumId } = req.body
    const userId = req.user._id
    const image = await Image.findOne({ _id: id, user: userId })
    if (!image) {
      return res.status(404).json({ error: '图片不存在或无权操作' })
    }
    if (albumId) {
      // 将图片添加到相册，检查相册是否存在且属于当前用户
      const album = await Album.findOne({ _id: albumId, user: userId })
      if (!album) {
        return res.status(404).json({ error: '相册不存在或无权操作' })
      }
      image.album = albumId
    } else {
      image.album = null
    }
    await image.save()
    res.json({ message: albumId ? '图片已添加到相册' : '图片已移出相册' })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

const REMARKS_MAX_LENGTH = 2000

// 修改图片备注（单图）
router.patch('/images/:id/remarks', auth, async (req, res) => {
  try {
    const { id } = req.params
    const { remarks } = req.body
    if (typeof remarks !== 'string') {
      return res.status(400).json({ error: '备注格式不正确' })
    }
    const text = remarks.trim()
    if (text.length > REMARKS_MAX_LENGTH) {
      return res.status(400).json({ error: `备注不能超过 ${REMARKS_MAX_LENGTH} 个字符` })
    }
    const image = await Image.findOne({ _id: id, user: req.user._id })
    if (!image) {
      return res.status(404).json({ error: '图片不存在或无权操作' })
    }
    image.remarks = text
    await image.save()
    res.json({ message: '备注更新成功', remarks: image.remarks })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 共享事件手记合并保存：文本写入组内最新上传图（代表图），其余图备注清空
router.post('/albums/:id/notes/merge', auth, async (req, res) => {
  try {
    const { id } = req.params
    const { imageIds, text } = req.body
    if (!mongoose.isValidObjectId(id)) {
      return res.status(400).json({ error: '相册 ID 格式错误' })
    }
    const album = await Album.findById(id)
    if (!album || String(album.user) !== String(req.user._id)) {
      return res.status(404).json({ error: '图片不存在或无权操作' })
    }
    const uniqueIds = [...new Set(pickImageIds(imageIds))]
    if (!uniqueIds.length) {
      return res.status(400).json({ error: '没有可写入的图片' })
    }
    if (typeof text !== 'string') {
      return res.status(400).json({ error: '备注格式不正确' })
    }
    const merged = text.trim()
    if (merged.length > REMARKS_MAX_LENGTH) {
      return res.status(400).json({ error: `备注不能超过 ${REMARKS_MAX_LENGTH} 个字符` })
    }
    const images = await Image.find({ _id: { $in: uniqueIds }, album: id, user: req.user._id })
    if (images.length !== uniqueIds.length) {
      return res.status(404).json({ error: '图片不存在或无权操作' })
    }
    const replica = images.reduce((a, b) => (a.createdAt >= b.createdAt ? a : b))
    await Promise.all(images.map(img => {
      img.remarks = img === replica ? merged : ''
      return img.save()
    }))
    res.json({ message: '手记保存成功', replicaImageId: replica._id, remarks: merged })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 修改图片标签
router.patch('/images/:id/tags', auth, async (req, res) => {
  try {
    const { id } = req.params
    const { tags } = req.body
    const image = await Image.findOne({ _id: id, user: req.user._id })
    if (!image) {
      return res.status(404).json({ error: '图片不存在或无权操作' })
    }
    // 验证 tags 是否是数组
    if (!Array.isArray(tags)) {
      return res.status(400).json({ error: '标签数据格式不正确' })
    }
    if (tags.filter(t => typeof t === 'string' && t.trim()).length > TAGS_MAX_COUNT) {
      return res.status(400).json({ error: `标签数量不能超过 ${TAGS_MAX_COUNT} 个` })
    }
    image.tags = sanitizeTags(tags)
    await image.save()
    res.json({ message: '图片标签更新成功', tags: image.tags })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 设置图片是否公开到图片广场
router.patch('/images/:id/public', auth, async (req, res) => {
  try {
    const { id } = req.params
    const { isPublic } = req.body
    if (typeof isPublic !== 'boolean') {
      return res.status(400).json({ error: 'isPublic 必须为布尔值' })
    }
    const image = await Image.findOne({ _id: id, user: req.user._id })
    if (!image) {
      return res.status(404).json({ error: '图片不存在或无权操作' })
    }
    image.isPublic = isPublic
    await image.save()
    res.json({ message: isPublic ? '图片已公开到图片广场' : '图片已设为私密', isPublic: image.isPublic })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 批量设置图片公开状态
router.patch('/images/public/batch', auth, async (req, res) => {
  try {
    const { isPublic } = req.body
    const imageIds = pickImageIds(req.body.imageIds)
    if (imageIds.length === 0) {
      return res.status(400).json({ error: '请选择要操作的图片' })
    }
    if (imageIds.length > 200) {
      return res.status(400).json({ error: '单次最多操作 200 张图片' })
    }
    if (typeof isPublic !== 'boolean') {
      return res.status(400).json({ error: 'isPublic 必须为布尔值' })
    }
    const result = await Image.updateMany(
      { _id: { $in: imageIds }, user: req.user._id },
      { isPublic }
    )
    res.json({
      message: `已将 ${result.modifiedCount} 张图片${isPublic ? '公开到图片广场' : '设为私密'}`,
      modified: result.modifiedCount
    })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

// 批量删除图片
router.post('/images/delete/batch', auth, async (req, res) => {
  try {
    const imageIds = pickImageIds(req.body.imageIds)
    if (imageIds.length === 0) {
      return res.status(400).json({ error: '请选择要删除的图片' })
    }
    if (imageIds.length > 200) {
      return res.status(400).json({ error: '单次最多删除 200 张图片' })
    }
    const images = await Image.find({ _id: { $in: imageIds }, user: req.user._id })
    if (images.length === 0) {
      return res.status(404).json({ error: '图片不存在或无权操作' })
    }
    let deleted = 0
    const errors = []
    for (const image of images) {
      try {
        await deleteImage(image, image._id)
        deleted++
      } catch ({ message }) {
        errors.push(`${image.filename}: ${message}`)
      }
    }
    res.json({
      message: `已删除 ${deleted} 张图片${errors.length ? `，${errors.length} 张失败` : ''}`,
      deleted,
      errors
    })
  } catch ({ message }) {
    res.status(500).json({ error: message })
  }
})

export default router 