import nodemailer from 'nodemailer'
import { Config } from '../models/Config.js'

// 创建邮件发送器（smtpConfig 缺省时读取 Config 中保存的配置）
const createTransporter = async (smtpConfig) => {
  const smtp = smtpConfig || (await Config.findOne()).smtp
  // 根据加密方式设置 secure 选项
  const secure = smtp.secure === 'ssl' ? true : false
  return nodemailer.createTransport({
    host: smtp.host,
    port: Number(smtp.port),
    secure: secure,
    auth: {
      user: smtp.username,
      pass: smtp.password
    }
  })
}

// 发送 SMTP 测试邮件：使用调用方传入的当前表单配置，即时发送不落库
export const sendTestMail = async (smtpConfig, toEmail) => {
  const { site } = await Config.findOne()
  const transporter = await createTransporter(smtpConfig)
  await transporter.sendMail({
    from: `"${smtpConfig.fromName || site.title}" <${smtpConfig.from}>`,
    to: toEmail,
    subject: `SMTP 测试邮件 - ${site.title}`,
    html: `
      <div style="max-width: 600px; margin: 0 auto; padding: 20px; font-family: sans-serif;">
        <h2 style="color: #1890ff;">${site.title} - SMTP 测试邮件</h2>
        <p>这是一封来自 ${site.title} 的 SMTP 连通性测试邮件。</p>
        <p>发送时间：${new Date().toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai' })}</p>
        <p style="color: #999; font-size: 12px;">收到此邮件说明 SMTP 配置可用，本邮件无需回复。</p>
      </div>
    `
  })
}

// 发送验证码邮件
export const sendVerificationCode = async (email, code, type = 'reset') => {
  try {
    const { smtp, site } = await Config.findOne()
    const transporter = await createTransporter()
    // 根据验证类型设置不同的标题和内容
    const content = {
      reset: '找回密码',
      register: '注册账号',
      email: '修改邮箱'
    }
    const mailOptions = {
      from: `"${smtp.fromName}" <${smtp.from}>`,
      to: email,
      subject: `${content[type]} - ${site.title}`,
      html: `
        <div style="max-width: 600px; margin: 0 auto; padding: 20px;">
          <div style="text-align: center; margin-bottom: 20px;">
            <h1 style="color: #1890ff;">${site.title}</h1>
          </div>
          <h2>验证码</h2>
          <p>您好，您正在${content[type]}，验证码为：</p>
          <div style="background: #f5f5f5; padding: 10px; text-align: center; font-size: 24px; letter-spacing: 5px; margin: 20px 0;">
            <strong>${code}</strong>
          </div>
          <p>验证码有效期为5分钟，请尽快使用。</p>
          <p>如果这不是您的操作，请忽略此邮件。</p>
          <div style="margin-top: 30px; padding-top: 20px; border-top: 1px solid #eee; color: #999; font-size: 12px;">
            <p>此邮件由系统自动发送，请勿回复。</p>
            <p>© ${new Date().getFullYear()} ${site.title} - ${site.url}</p>
          </div>
        </div>
      `
    }
    await transporter.sendMail(mailOptions)
    return true
  } catch (error) {
    console.error('发送邮件失败:', error)
    throw new Error('发送邮件失败')
  }
}

// 相册申请/审批通知模板
export const albumRequestMail = ({ kind, albumName, applicant, message, siteUrl }) => {
  const texts = {
    request: {
      title: '新的访问申请',
      body: `用户 <strong>${applicant}</strong> 申请加入你的相册 <strong>${albumName}</strong>，请尽快处理。`,
      extra: message ? `<p>留言：${escapeHtml(message)}</p>` : ''
    },
    approved: {
      title: '申请已通过',
      body: `你对相册 <strong>${albumName}</strong> 的访问申请已通过，现在可以访问该相册。`,
      extra: ''
    },
    rejected: {
      title: '申请未通过',
      body: `你对相册 <strong>${albumName}</strong> 的访问申请未通过，如有疑问请联系相册创建者。`,
      extra: ''
    }
  }
  const t = texts[kind] || texts.request
  return {
    subject: `${t.title} - ${albumName}`,
    html: `
      <div style="max-width: 600px; margin: 0 auto; padding: 20px;">
        <h2 style="color: #1890ff;">${t.title}</h2>
        <p>${t.body}</p>
        ${t.extra}
        <div style="margin-top: 30px; padding-top: 20px; border-top: 1px solid #eee; color: #999; font-size: 12px;">
          <p>此邮件由系统自动发送，请勿回复。</p>
          <p>© ${new Date().getFullYear()} ${siteUrl || ''}</p>
        </div>
      </div>
    `
  }
}

const escapeHtml = (value) => String(value)
  .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
  .replace(/"/g, '&quot;').replace(/'/g, '&#39;')

// 相册通知通用发送：未配置/未启用/失败一律静默返回 false，不阻塞业务
export const sendAlbumNotify = async ({ to, subject, html }) => {
  if (!to) return false
  try {
    const { smtp } = await Config.findOne()
    if (!smtp?.enabled) return false
    const transporter = await createTransporter()
    await transporter.sendMail({
      from: `"${smtp.fromName}" <${smtp.from}>`,
      to,
      subject,
      html
    })
    return true
  } catch (error) {
    console.error('相册通知邮件发送失败:', error.message)
    return false
  }
}