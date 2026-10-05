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
import { NotionStoredFile } from '../models/NotionStoredFile.js'
import { NotionSync } from '../models/NotionSync.js'
import { deleteNotionPage, invalidateNotionFileCache } from '../services/notion.js'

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
        const stored = await NotionStoredFile.findOne({ image: _id })
          || (filePath ? await NotionStoredFile.findOne({ filePath }) : null)
        if (stored) {
          try {
            await deleteNotionPage(stored.pageId)
          } catch (error) {
            if (error.status !== 404) throw error
          }
          await NotionStoredFile.deleteOne({ _id: stored._id })
          invalidateNotionFileCache(stored.filePath)
        }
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
    // 删除数据库记录
    await Image.deleteOne({ _id })
    // 删除相关的上传日志
    await UploadLog.deleteMany({ image: _id })
  } catch (error) {
    throw new Error(error)
  }
}