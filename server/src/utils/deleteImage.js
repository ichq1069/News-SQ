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

export const deleteImage = async (imageInfo, id) => {
  try {
    const { _id, type, url, filename, filePath, thumb } = imageInfo
    // 按图片记录上的存储源删除，源已删除时回退全局配置
    const storage = await resolveStorageForImage(imageInfo)
    // 根据存储类型删除文件
    switch (type) {
      case 'local':
        await Image.findByIdAndDelete(id)
        const localFilePath = path.join(process.cwd(), url)
        await fs.unlink(localFilePath)
        break
      case 'oss':
        await deleteFromOSS(filename, storage)
        break
      case 'cos':
        const slashCount = (filePath.match(/\//g) || []).length
        if (slashCount === 1) {
          imageInfo.filePath = filePath.substring(1)
        }
        await deleteFromCOS(imageInfo.filePath, storage)
        break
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
      case 'notion': {
        // Notion 文件存储已下线：仅清理元数据同步记录
        await NotionSync.deleteOne({ image: _id })
        break
      }
      default:
        throw new Error(`未知的存储类型: ${type}`)
    }
    if (thumb) {
      // 删除本地缩略图
      const thumbFilePath = path.join(process.cwd(), thumb)
      await fs.unlink(thumbFilePath)
    }
    // 清理多副本镜像（R2 / Telegram）
    await deleteMirrors(imageInfo, storage)
    // 删除数据库记录
    await Image.deleteOne({ _id })
    // 删除相关的上传日志
    await UploadLog.deleteMany({ image: _id })
  } catch (error) {
    throw new Error(error)
  }
}