import sharp from 'sharp'
import { Image } from '../models/Image.js'

// dHash64：72×64 灰度经 8×8 盒式平均得到 9×8 网格，按行做水平差分，输出 16 位十六进制指纹
// 盒式平均 + 死区比较（左值需超出右值 2 才置位）：抑制重压缩噪声翻转，平坦图形区域保持稳定
export const computePhash = async (filePath) => {
  const { data } = await sharp(filePath)
    .resize(72, 64, { fit: 'fill', kernel: 'cubic' })
    .greyscale()
    .raw()
    .toBuffer({ resolveWithObject: true })
  const grid = new Array(72)
  for (let row = 0; row < 8; row++) {
    for (let col = 0; col < 9; col++) {
      let sum = 0
      for (let y = 0; y < 8; y++) {
        for (let x = 0; x < 8; x++) {
          sum += data[(row * 8 + y) * 72 + col * 8 + x]
        }
      }
      grid[row * 9 + col] = sum / 64
    }
  }
  const bytes = Buffer.alloc(8)
  const DEAD_ZONE = 2
  let bit = 0
  for (let row = 0; row < 8; row++) {
    for (let col = 0; col < 8; col++) {
      if (grid[row * 9 + col] > grid[row * 9 + col + 1] + DEAD_ZONE) {
        bytes[Math.floor(bit / 8)] |= 1 << (7 - (bit % 8))
      }
      bit++
    }
  }
  return bytes.toString('hex')
}

// 64 位指纹汉明距离
export const hammingDistance = (hexA, hexB) => {
  if (!hexA || !hexB || hexA.length !== hexB.length) {
    return Infinity
  }
  const bufA = Buffer.from(hexA, 'hex')
  const bufB = Buffer.from(hexB, 'hex')
  if (bufA.length !== bufB.length) {
    return Infinity
  }
  let distance = 0
  for (let i = 0; i < bufA.length; i++) {
    let xor = bufA[i] ^ bufB[i]
    while (xor) {
      distance += xor & 1
      xor >>= 1
    }
  }
  return distance
}

// 在全库指纹中查找汉明距离不超过阈值的最近邻，命中返回完整文档
export const findPhashDuplicate = async (phash, threshold, excludeId = null) => {
  if (!phash || !Number.isInteger(threshold) || threshold < 0) {
    return null
  }
  const query = { phash: { $ne: null } }
  if (excludeId) {
    query._id = { $ne: excludeId }
  }
  const candidates = await Image.find(query).select('phash').lean()
  let best = null
  for (const candidate of candidates) {
    if (!candidate.phash) {
      continue
    }
    const distance = hammingDistance(phash, candidate.phash)
    if (distance <= threshold && (!best || distance < best.distance)) {
      best = { id: candidate._id, distance }
    }
  }
  if (!best) {
    return null
  }
  return Image.findById(best.id)
}
