// 标签统一清洗：入库前调用，接受数组或逗号/JSON 字符串
export const TAGS_MAX_COUNT = 20
export const TAG_MAX_LENGTH = 30

export const sanitizeTags = (input) => {
  let list = []
  if (Array.isArray(input)) {
    list = input
  } else if (typeof input === 'string' && input.trim()) {
    const trimmed = input.trim()
    try {
      const parsed = JSON.parse(trimmed)
      list = Array.isArray(parsed) ? parsed : trimmed.split(',')
    } catch {
      list = trimmed.split(',')
    }
  } else {
    return []
  }
  const seen = new Set()
  const result = []
  for (const raw of list) {
    if (typeof raw !== 'string') continue
    const tag = raw.trim().replace(/\s+/g, ' ')
    if (!tag) continue
    const key = tag.toLowerCase()
    if (seen.has(key)) continue
    seen.add(key)
    result.push(tag.slice(0, TAG_MAX_LENGTH))
    if (result.length >= TAGS_MAX_COUNT) break
  }
  return result
}

// 标签数超限时抛出 400 语义错误（保留原始输入的完整条目计数）
export const assertTagsLimit = (input) => {
  const raw = Array.isArray(input) ? input.filter(t => typeof t === 'string' && t.trim()) : []
  if (raw.length > TAGS_MAX_COUNT) {
    const err = new Error(`标签数量不能超过 ${TAGS_MAX_COUNT} 个`)
    err.status = 400
    throw err
  }
  return sanitizeTags(input)
}
