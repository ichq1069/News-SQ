import fs from 'fs/promises'
import { createFile } from 'mp4box'

const FALLBACK = { width: 1920, height: 1080, duration: null }

// 解析 mp4/mov 元数据（宽高与时长）；解析失败回退 1920x1080 与空时长
export const getVideoMeta = async (filePath) => {
  try {
    const data = await fs.readFile(filePath)
    const ab = data.buffer.slice(data.byteOffset, data.byteOffset + data.byteLength)
    ab.fileStart = 0
    const file = createFile()
    let info = null
    file.onReady = (readyInfo) => { info = readyInfo }
    file.appendBuffer(ab)
    file.flush()
    if (!info) return { ...FALLBACK }
    const videoTrack = info.tracks?.find((track) => track.video)
    const width = videoTrack?.video?.width || FALLBACK.width
    const height = videoTrack?.video?.height || FALLBACK.height
    const duration = info.duration && info.timescale
      ? Math.round((info.duration / info.timescale) * 100) / 100
      : null
    return { width, height, duration }
  } catch (error) {
    return { ...FALLBACK }
  }
}

// 与 Config.upload.allowedFormats 迁移集合保持一致，避免白名单外的视频走进 sharp 图片管线
export const VIDEO_EXTENSIONS = new Set(['mp4', 'mov', 'webm', 'avi', 'mkv', 'm4v'])
