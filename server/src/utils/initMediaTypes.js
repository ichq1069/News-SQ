import path from 'path'
import { Image } from '../models/Image.js'
import { VIDEO_EXTENSIONS } from './videoMeta.js'

const VIDEO_EXT_PATTERN = `\\.(${[...VIDEO_EXTENSIONS].join('|')})(?:[?#]|$)`

const matchesVideoExt = (value = '') => VIDEO_EXTENSIONS.has(path.extname(String(value)).split(/[?#]/)[0].toLowerCase().slice(1))

// 幂等补齐/纠正 mediaType：
// 1) 缺字段的记录补 'image'（历史数据均为图片）
// 2) 扩展名为视频但被标成 image 的记录纠正为 'video'（链接解析入库的视频曾缺 mediaType）
export const initializeMediaTypes = async () => {
  await Image.updateMany(
    { mediaType: { $exists: false } },
    { $set: { mediaType: 'image' } }
  )
  await Image.updateMany(
    {
      mediaType: 'image',
      $or: [
        { url: { $regex: VIDEO_EXT_PATTERN, $options: 'i' } },
        { filename: { $regex: VIDEO_EXT_PATTERN, $options: 'i' } },
        { name: { $regex: VIDEO_EXT_PATTERN, $options: 'i' } }
      ]
    },
    { $set: { mediaType: 'video' } }
  )
}

// 供测试/脚本使用：判断 URL/文件名是否视频扩展名
export const isVideoFilename = (value = '') => matchesVideoExt(String(value).split(/[?#]/)[0])
