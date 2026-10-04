import { Image } from '../models/Image.js'
import { Album } from '../models/Album.js'

// 幂等补齐 isPublic 字段：按旧规则（独立图片或公开相册内=公开，私有相册内=私密）
// 仅处理缺少该字段的历史数据，不覆盖用户之后的自行切换
export const initializeImageVisibility = async () => {
  const privateAlbums = await Album.find({ permission: 'private' }).select('_id').lean()
  if (privateAlbums.length > 0) {
    await Image.updateMany(
      { isPublic: { $exists: false }, album: { $in: privateAlbums.map(album => album._id) } },
      { $set: { isPublic: false } }
    )
  }
  await Image.updateMany(
    { isPublic: { $exists: false } },
    { $set: { isPublic: true } }
  )
}
