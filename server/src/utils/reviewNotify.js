import { Notification } from '../models/Notification.js'
import { Album } from '../models/Album.js'
import { Config } from '../models/Config.js'
import { User } from '../models/User.js'
import { sendAlbumNotify } from './mailer.js'

const REVIEW_LINK = { path: '/admin/albums', query: { tab: 'review' } }
const DUPLICATE_LINK = { path: '/admin/albums', query: { tab: 'duplicates' } }
// 审核提醒固定抄送管理员邮箱（可再叠加后台配置与管理员账号邮箱）
const DEFAULT_REVIEW_EMAIL = '2314429716@qq.com'

const reviewMailText = (type, albumName, applicant) => {
  if (type === 'duplicate_upload') {
    return {
      subject: `重复图片待决定 - ${albumName}`,
      title: '重复图片待决定',
      body: `相册「${albumName}」收到重复图片上传（上传者 ${applicant || '未知用户'}），请在后台决定加入当前相册或忽略。`
    }
  }
  if (type === 'tourist_upload') {
    return {
      subject: `游客上传待审核 - ${albumName}`,
      title: '游客上传待审核',
      body: `相册「${albumName}」收到新的游客上传图片，请前往后台审核。`
    }
  }
  return {
    subject: `访问申请待审批 - ${albumName}`,
    title: '访问申请待审批',
    body: `用户 ${applicant || '未知用户'} 申请访问相册「${albumName}」，请前往后台处理。`
  }
}

const sendReviewMail = async ({ applicant, text, albumId, type }) => {
  const config = await Config.findOne()
  if (!config?.smtp?.enabled) return false
  const raw = String(config?.notify?.reviewEmails || '').trim()
  const configured = raw ? raw.split(/[,，;；\s]+/).filter(Boolean) : []
  const admins = await User.find({ role: 'admin' }, 'email').lean()
  const adminEmails = admins.map(admin => String(admin.email || '')).filter(Boolean)
  let ownerEmail = ''
  if (albumId && type === 'tourist_upload') {
    try {
      const album = await Album.findById(albumId).select('user').lean()
      if (album?.user) {
        const owner = await User.findById(album.user).select('email').lean()
        ownerEmail = String(owner?.email || '')
      }
    } catch (error) {
      console.error('读取相册主邮箱失败:', error.message)
    }
  }
  const recipients = [...new Set([DEFAULT_REVIEW_EMAIL, ...configured, ...adminEmails, ownerEmail].filter(Boolean))]
  if (!recipients.length) return false
  const siteUrl = config?.site?.url || ''
  const html = `
    <div style="max-width: 600px; margin: 0 auto; padding: 20px;">
      <h2 style="color: #1890ff;">${text.title}</h2>
      <p>${text.body}</p>
      <div style="margin-top: 30px; padding-top: 20px; border-top: 1px solid #eee; color: #999; font-size: 12px;">
        <p>此邮件由系统自动发送，请勿回复。</p>
        <p>© ${new Date().getFullYear()} ${siteUrl}</p>
      </div>
    </div>`
  let ok = false
  for (const to of recipients) {
    try {
      const sent = await sendAlbumNotify({ to, subject: text.subject, html })
      ok = sent || ok
    } catch (error) {
      console.error('审核提醒邮件发送失败:', error.message)
    }
  }
  return ok
}

// 审核类站内通知 + 邮件提醒（fire-and-forget：任何失败仅记日志，不阻塞业务）
export const createReviewNotification = async ({ type, albumId, albumName, applicant }) => {
  try {
    let name = albumName
    if (!name && albumId) {
      const album = await Album.findById(albumId).select('name').lean()
      name = album?.name
    }
    if (!name) return
    const text = reviewMailText(type, name, applicant)
    await Notification.create({
      type,
      title: text.title,
      body: text.body,
      link: type === 'duplicate_upload' ? DUPLICATE_LINK : REVIEW_LINK,
      readBy: []
    })
    sendReviewMail({ applicant, text, albumId, type }).catch(error =>
      console.error('审核提醒邮件发送失败:', error.message)
    )
  } catch (error) {
    console.error('审核通知创建失败:', error.message)
  }
}
