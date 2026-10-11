import { Notification } from '../models/Notification.js'
import { Album } from '../models/Album.js'
import { Config } from '../models/Config.js'
import { User } from '../models/User.js'
import { sendAlbumNotify } from './mailer.js'

const REVIEW_LINK = { path: '/admin/albums', query: { tab: 'review' } }

const reviewMailText = (type, albumName, applicant) => {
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

const sendReviewMail = async ({ applicant, text }) => {
  const config = await Config.findOne()
  if (!config?.smtp?.enabled) return false
  const raw = String(config?.notify?.reviewEmails || '').trim()
  let recipients = []
  if (raw) {
    recipients = raw.split(/[,，;；\s]+/).filter(Boolean)
  } else {
    const admins = await User.find({ role: 'admin' }, 'email').lean()
    recipients = admins.map(admin => String(admin.email || '')).filter(Boolean)
  }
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
      link: REVIEW_LINK,
      readBy: []
    })
    sendReviewMail({ applicant, text }).catch(error =>
      console.error('审核提醒邮件发送失败:', error.message)
    )
  } catch (error) {
    console.error('审核通知创建失败:', error.message)
  }
}
