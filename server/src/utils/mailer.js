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

// 邮件模板默认内容（与现有硬编码内容完全一致，确保未配置模板时行为不变）
// 导出供管理端配置接口带出，使「留空使用默认」的预览与发送内容一致
export const DEFAULT_TEMPLATES = {
  register: {
    subject: '注册账号 - {siteTitle}',
    body: `
      <div style="max-width: 600px; margin: 0 auto; padding: 20px;">
        <div style="text-align: center; margin-bottom: 20px;">
          <h1 style="color: #1890ff;">{siteTitle}</h1>
        </div>
        <h2>验证码</h2>
        <p>您好，您正在注册账号，验证码为：</p>
        <div style="background: #f5f5f5; padding: 10px; text-align: center; font-size: 24px; letter-spacing: 5px; margin: 20px 0;">
          <strong>{code}</strong>
        </div>
        <p>验证码有效期为5分钟，请尽快使用。</p>
        <p>如果这不是您的操作，请忽略此邮件。</p>
        <div style="margin-top: 30px; padding-top: 20px; border-top: 1px solid #eee; color: #999; font-size: 12px;">
          <p>此邮件由系统自动发送，请勿回复。</p>
          <p>© {year} {siteTitle} - {siteUrl}</p>
        </div>
      </div>
    `
  },
  reset: {
    subject: '找回密码 - {siteTitle}',
    body: `
      <div style="max-width: 600px; margin: 0 auto; padding: 20px;">
        <div style="text-align: center; margin-bottom: 20px;">
          <h1 style="color: #1890ff;">{siteTitle}</h1>
        </div>
        <h2>验证码</h2>
        <p>您好，您正在找回密码，验证码为：</p>
        <div style="background: #f5f5f5; padding: 10px; text-align: center; font-size: 24px; letter-spacing: 5px; margin: 20px 0;">
          <strong>{code}</strong>
        </div>
        <p>验证码有效期为5分钟，请尽快使用。</p>
        <p>如果这不是您的操作，请忽略此邮件。</p>
        <div style="margin-top: 30px; padding-top: 20px; border-top: 1px solid #eee; color: #999; font-size: 12px;">
          <p>此邮件由系统自动发送，请勿回复。</p>
          <p>© {year} {siteTitle} - {siteUrl}</p>
        </div>
      </div>
    `
  },
  changeEmail: {
    subject: '修改邮箱 - {siteTitle}',
    body: `
      <div style="max-width: 600px; margin: 0 auto; padding: 20px;">
        <div style="text-align: center; margin-bottom: 20px;">
          <h1 style="color: #1890ff;">{siteTitle}</h1>
        </div>
        <h2>验证码</h2>
        <p>您好，您正在修改邮箱，验证码为：</p>
        <div style="background: #f5f5f5; padding: 10px; text-align: center; font-size: 24px; letter-spacing: 5px; margin: 20px 0;">
          <strong>{code}</strong>
        </div>
        <p>验证码有效期为5分钟，请尽快使用。</p>
        <p>如果这不是您的操作，请忽略此邮件。</p>
        <div style="margin-top: 30px; padding-top: 20px; border-top: 1px solid #eee; color: #999; font-size: 12px;">
          <p>此邮件由系统自动发送，请勿回复。</p>
          <p>© {year} {siteTitle} - {siteUrl}</p>
        </div>
      </div>
    `
  },
  albumNotify: {
    subject: '{action} - {albumName}',
    body: `
      <div style="max-width: 600px; margin: 0 auto; padding: 20px;">
        <h2 style="color: #1890ff;">{action}</h2>
        <p>{body}</p>
        {extra}
        <div style="margin-top: 30px; padding-top: 20px; border-top: 1px solid #eee; color: #999; font-size: 12px;">
          <p>此邮件由系统自动发送，请勿回复。</p>
          <p>© {year} {siteUrl}</p>
        </div>
      </div>
    `
  },
  test: {
    subject: 'SMTP 测试邮件 - {siteTitle}',
    body: `
      <div style="max-width: 600px; margin: 0 auto; padding: 20px; font-family: sans-serif;">
        <h2 style="color: #1890ff;">{siteTitle} - SMTP 测试邮件</h2>
        <p>这是一封来自 {siteTitle} 的 SMTP 连通性测试邮件。</p>
        <p>发送时间：{date}</p>
        <p style="color: #999; font-size: 12px;">收到此邮件说明 SMTP 配置可用，本邮件无需回复。</p>
      </div>
    `
  }
}

// 验证码类型 → 模板类型映射（email=修改邮箱 → changeEmail）
const VERIFY_TYPE_MAP = { reset: 'reset', register: 'register', email: 'changeEmail' }

// 转义正则特殊字符
const escapeRegexp = (s) => String(s).replace(/[.*+?^${}()|[\]\\]/g, '\\$&')

// 渲染邮件模板：取 Config.smtp.templates[type]，缺省使用 DEFAULT_TEMPLATES；
// 模板中的 {var} 由 vars 替换为实际值，缺失变量保留占位符字面量（不静默发送空内容）
export const renderTemplate = (type, vars = {}, templates) => {
  const tpl = templates && templates[type]
  const fallback = DEFAULT_TEMPLATES[type] || { subject: '', body: '' }
  const subjectTemplate = (tpl && tpl.subject) || fallback.subject
  const bodyTemplate = (tpl && tpl.body) || fallback.body
  const replace = (str) => {
    let out = String(str || '')
    for (const [key, value] of Object.entries(vars)) {
      if (value === undefined || value === null || value === '') continue
      const re = new RegExp('\\{' + escapeRegexp(key) + '\\}', 'g')
      out = out.replace(re, String(value))
    }
    return out
  }
  return { subject: replace(subjectTemplate), html: replace(bodyTemplate) }
}

// 发送 SMTP 测试邮件：使用调用方传入的当前表单配置，即时发送不落库；正文走模板
export const sendTestMail = async (smtpConfig, toEmail) => {
  const { site, smtp } = await Config.findOne()
  const transporter = await createTransporter(smtpConfig)
  const { subject, html } = renderTemplate('test', {
    siteTitle: site.title,
    siteUrl: site.url,
    link: site.url,
    date: new Date().toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai' }),
    year: new Date().getFullYear()
  }, smtp?.templates)
  await transporter.sendMail({
    from: `"${smtpConfig.fromName || site.title}" <${smtpConfig.from}>`,
    to: toEmail,
    subject,
    html
  })
}

// 发送验证码邮件
export const sendVerificationCode = async (email, code, type = 'reset') => {
  try {
    const { smtp, site } = await Config.findOne()
    const transporter = await createTransporter()
    const templateType = VERIFY_TYPE_MAP[type] || 'reset'
    const now = new Date()
    const { subject, html } = renderTemplate(templateType, {
      code,
      siteTitle: site.title,
      siteUrl: site.url,
      link: site.url,
      date: now.toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai' }),
      year: now.getFullYear()
    }, smtp?.templates)
    const mailOptions = {
      from: `"${smtp.fromName}" <${smtp.from}>`,
      to: email,
      subject,
      html
    }
    await transporter.sendMail(mailOptions)
    return true
  } catch (error) {
    console.error('发送邮件失败:', error)
    throw new Error('发送邮件失败')
  }
}

// 相册申请/审批通知：按 kind 生成模板变量后走 renderTemplate（albumNotify 类型）
export const albumRequestMail = async ({ kind, albumName, applicant, message, siteUrl }) => {
  const { smtp, site } = await Config.findOne()
  const texts = {
    request: { action: '新的访问申请', body: `用户 <strong>${escapeHtml(applicant)}</strong> 申请加入你的相册 <strong>${escapeHtml(albumName)}</strong>，请尽快处理。`, extra: message ? `<p>留言：${escapeHtml(message)}</p>` : '' },
    approved: { action: '申请已通过', body: `你对相册 <strong>${escapeHtml(albumName)}</strong> 的访问申请已通过，现在可以访问该相册。`, extra: '' },
    rejected: { action: '申请未通过', body: `你对相册 <strong>${escapeHtml(albumName)}</strong> 的访问申请未通过，如有疑问请联系相册创建者。`, extra: '' }
  }
  const t = texts[kind] || texts.request
  const albumUrl = siteUrl || site.url
  const now = new Date()
  const { subject, html } = renderTemplate('albumNotify', {
    action: t.action,
    albumName,
    body: t.body,
    extra: t.extra,
    siteTitle: site.title,
    siteUrl: albumUrl,
    link: albumUrl,
    date: now.toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai' }),
    year: now.getFullYear()
  }, smtp?.templates)
  return { subject, html }
}

// 图片审核邮件：提交待审/通过/拒绝三类文案，与访问申请（albumRequestMail）区分
export const imageReviewMail = async ({ kind, albumName, filename, reason, siteUrl }) => {
  const { smtp, site } = await Config.findOne()
  const name = escapeHtml(albumName || '相册')
  const file = filename ? ` <strong>${escapeHtml(filename)}</strong>` : ''
  const texts = {
    submitted: {
      action: '图片已提交审核',
      body: `你上传到相册 <strong>${name}</strong> 的图片${file} 已提交审核，审核结果会通过邮件通知。`,
      extra: '<p>审核期间该图片不会公开显示。</p>'
    },
    approved: {
      action: '图片审核已通过',
      body: `你上传到相册 <strong>${name}</strong> 的图片${file} 已通过审核，现在可以在相册中查看。`,
      extra: ''
    },
    rejected: {
      action: '图片审核未通过',
      body: `你上传到相册 <strong>${name}</strong> 的图片${file} 未通过审核。`,
      extra: reason ? `<p>审核说明：${escapeHtml(reason)}</p>` : ''
    }
  }
  const t = texts[kind] || texts.submitted
  const albumUrl = siteUrl || site.url
  const now = new Date()
  const { subject, html } = renderTemplate('albumNotify', {
    action: t.action,
    albumName: albumName || '相册',
    body: t.body,
    extra: t.extra,
    siteTitle: site.title,
    siteUrl: albumUrl,
    link: albumUrl,
    date: now.toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai' }),
    year: now.getFullYear()
  }, smtp?.templates)
  return { subject, html }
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