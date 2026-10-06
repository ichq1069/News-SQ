import sharp from 'sharp'
import exifReader from 'exif-reader'

// 解析图片 EXIF 拍摄时间：优先 DateTimeOriginal，回退 DateTime；无 EXIF 或解析失败返回 null
export const getCaptureTime = async (filePath) => {
  try {
    const metadata = await sharp(filePath).metadata()
    if (!metadata.exif) return null
    const exif = exifReader(metadata.exif)
    const value = exif?.Photo?.DateTimeOriginal || exif?.Image?.DateTime || null
    if (!value) return null
    const date = value instanceof Date ? value : new Date(value)
    return Number.isNaN(date.getTime()) ? null : date
  } catch (error) {
    return null
  }
}
