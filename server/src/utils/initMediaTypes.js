import { Image } from '../models/Image.js'

// 幂等补齐 mediaType：历史数据均为图片，仅处理缺少该字段的记录
export const initializeMediaTypes = async () => {
  await Image.updateMany(
    { mediaType: { $exists: false } },
    { $set: { mediaType: 'image' } }
  )
}
