import {
  deleteFromOSS, deleteFromCOS, deleteFromS3,
  deleteFromR2, deleteFromQiNiu, deleteFromUpyun,
  deleteFromSftp, deleteFromFtp, deleteFromWebdav,
  deleteFromTelegram, deleteFromGithub
} from '../utils/oss.js'
import fs from 'fs/promises'
import path from 'path'
import { Image } from '../models/Image.js'
import { UploadLog } from '../models/UploadLog.js'
import { resolveStorageForImage } from './storage.js'
import { NotionSync } from '../models/NotionSync.js'

// 多副本镜像清理：best-effort，副本删除失败不阻断主记录删除
const deleteMirrors = async (imageInfo, storage) => {
  if (imageInfo.r2Key) {
    try {
      await deleteFromR2(imageInfo.r2Key, storage)
    } catch (error) {
      console.warn(`R2 镜像删除失败（${imageInfo.filename}）:`, error.message)
    }
  }
  if (imageInfo.telegramFileId && imageInfo.type !== 'telegram') {
    try {
      await deleteFromTelegram(imageInfo.telegramFileId, storage)
    } catch (error) {
      console.warn(`Telegram 镜像删除失败（${imageInfo.filename}）:`, error.message)
    }
  }
}

// 按存储类型删除单个存储文件（主图与原图副本共用）
export const deleteStorageFile = async (type, meta, storage) => {
  const { url = '', filename = '', filePath = '' } = meta
  switch (type) {
    case 'cloud':
      // 云端链接图片：文件字节在外部云端存储，本地无可删对象，直接放行走记录删除
      return

    case 'local':
      await fs.unlink(path.join(process.cwd(), url))
      break
    case 'oss':
      await deleteFromOSS(filename, storage)
      break
    case 'cos': {
      let key = filePath
      const slashCount = (key.match(/\//g) || []).length
      if (slashCount === 1) key = key.substring(1)
      await deleteFromCOS(key, storage)
      break
    }
    case 's3':
      await deleteFromS3(filePath, storage)
      break
    case 'r2':
      await deleteFromR2(filePath, storage)
      break
    case 'qiniu':
      await deleteFromQiNiu(filename, storage)
      break
    case 'upyun':
      await deleteFromUpyun(filePath, storage)
      break
    case 'sftp':
      await deleteFromSftp(filePath, storage)
      break
    case 'ftp':
      await deleteFromFtp(filePath, storage)
      break
    case 'webdav':
      await deleteFromWebdav(filePath, storage)
      break
    case 'telegram':
      await deleteFromTelegram(filePath, storage)
      break
    case 'github':
      await deleteFromGithub(filePath, storage)
      break
    case 'notion':
      // Notion 文件存储已下线：文件侧无对象可删
      break
    default:
      throw new Error(`未知的存储类型: ${type}`)
  }
}

// 原图副本清理：best-effort，删除失败不阻断主记录删除
const deleteOriginalCopy = async (imageInfo, storage) => {
  if (!imageInfo.originalUrl) return
  try {
    await deleteStorageFile(imageInfo.type, {
      url: imageInfo.originalUrl,
      filename: imageInfo.originalFilename || '',
      filePath: imageInfo.originalPath || ''
    }, storage)
  } catch ({ message }) {
    console.warn(`原图副本删除失败（${imageInfo.filename}）:`, message)
  }
}

export const deleteImage = async (imageInfo, id) => {
  const { _id, type, url, filename, filePath, thumb } = imageInfo
  const warn = (label, error) => {
    console.warn(`图片清理-${label}失败（${filename || _id}）:`, error && error.message ? error.message : error)
  }
  // 存储侧清理全部尽力而为：单步失败不阻断数据库记录删除，
  // 否则缩略图缺失 / thumb 为 URL / R2 键已删等场景会让删除接口 500 且记录残留
  let storage = null
  try {
    storage = await resolveStorageForImage(imageInfo)
  } catch (error) {
    warn('存储配置', error)
  }
  if (storage) {
    try {
      if (type === 'local') {
        await fs.unlink(path.join(process.cwd(), url))
      } else {
        await deleteStorageFile(type, { url, filename, filePath }, storage)
      }
    } catch (error) {
      warn('主文件', error)
    }
  }
  if (type === 'notion') {
    try {
      await NotionSync.deleteOne({ image: _id })
    } catch (error) {
      warn('Notion同步', error)
    }
  }
  // 缩略图：仅本地路径才清理；URL 形态的 thumb 直接跳过
  if (thumb && !/^https?:\/\//i.test(String(thumb))) {
    try {
      await fs.unlink(path.join(process.cwd(), thumb))
    } catch (error) {
      warn('缩略图', error)
    }
  }
  if (storage) {
    await deleteOriginalCopy(imageInfo, storage)
    await deleteMirrors(imageInfo, storage)
  }
  // 删除数据库记录
  await Image.deleteOne({ _id })
  // 删除相关的上传日志
  await UploadLog.deleteMany({ image: _id })
}