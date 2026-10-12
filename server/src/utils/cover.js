import { Image } from '../models/Image.js'

// 相册封面读时回退：coverImage 为空时按 date 倒序（缺省 createdAt）取首张图片填 coverFallback，跳过视频
export const attachCoverFallback = async (albums) => {
  if (!Array.isArray(albums) || albums.length === 0) return albums
  const pending = albums.filter((album) => album && !album.coverImage)
  if (pending.length === 0) return albums
  const ids = pending.map((album) => album._id)
  const rows = await Image.aggregate([
    { $match: { album: { $in: ids }, mediaType: { $ne: 'video' }, status: { $nin: ['pending', 'rejected'] } } },
    { $addFields: { _sortTime: { $ifNull: ['$date', '$createdAt'] } } },
    { $sort: { _sortTime: -1 } },
    {
      $group: {
        _id: '$album',
        imageId: { $first: '$_id' },
        thumb: { $first: '$thumb' },
        url: { $first: '$url' }
      }
    }
  ])
  const byAlbum = new Map(rows.map((row) => [String(row._id), row]))
  for (const album of pending) {
    const row = byAlbum.get(String(album._id))
    if (row) {
      album.coverFallback = { _id: row.imageId, thumb: row.thumb, url: row.url }
    }
  }
  return albums
}

// 单个相册的封面回退
export const attachCoverFallbackOne = async (album) => {
  if (album && !album.coverImage) await attachCoverFallback([album])
  return album
}
