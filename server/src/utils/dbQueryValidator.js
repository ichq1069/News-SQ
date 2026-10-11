// db_query 技能：查询计划校验器（纯函数，不触达数据库）
// 集合与字段双白名单 + 操作符白名单 + 值类型约束，凭据/配置类集合一律不开放

const ALLOWED_OPS = new Set([
  '$eq', '$ne', '$gt', '$gte', '$lt', '$lte', '$in', '$nin', '$and', '$or'
])

const DENIED_FIELD_RE = /(password|token|secret|apikey|api_key|credential|accesspassword|code|hash)/i

export const COLLECTION_FIELDS = {
  users: [
    'username', 'email', 'role', 'status', 'founder', 'avatar',
    'lastLogin', 'createdAt', 'updatedAt'
  ],
  images: [
    'name', 'filename', 'status', 'isPublic', 'album', 'user', 'uploaderEmail',
    'tags', 'type', 'mediaType', 'size', 'date', 'createdAt', 'width', 'height',
    'md5', 'remarks', 'ip'
  ],
  albums: [
    'name', 'permission', 'user', 'allowTouristUpload', 'followerCount',
    'createdAt', 'updatedAt'
  ],
  albumaccessrequests: [
    'album', 'user', 'status', 'message', 'createdAt', 'decidedAt'
  ],
  albumfollows: ['album', 'user', 'createdAt'],
  albumvisits: ['album', 'user', 'createdAt'],
  importtasks: ['name', 'type', 'status', 'createdAt', 'updatedAt'],
  uploadlogs: ['user', 'ip', 'image', 'originalName', 'format', 'size', 'createdAt'],
  linkentries: ['url', 'title', 'status', 'sourceListUrl', 'createdBy', 'importedAt', 'createdAt'],
  zipimportjobs: ['status', 'tourist', 'user', 'ip', 'email', 'createdAt'],
  agents: ['name', 'skills', 'enabled', 'createdAt'],
  notifications: ['type', 'title', 'readBy', 'createdAt'],
  touristsuploadaudits: ['image', 'album', 'reviewer', 'action', 'reason', 'createdAt']
}

const MAX_LIMIT = 50
const DEFAULT_LIMIT = 20
const MAX_FIELDS = 10
const MAX_IN_VALUES = 100

const isScalar = value =>
  value === null || ['string', 'number', 'boolean'].includes(typeof value)

function validateFilterNode(node, allowedFields, path) {
  if (!node || typeof node !== 'object' || Array.isArray(node)) {
    return `${path} 必须是对象`
  }
  for (const [key, value] of Object.entries(node)) {
    if (key === '$and' || key === '$or') {
      if (!Array.isArray(value) || value.length === 0) {
        return `${path}.${key} 必须是非空数组`
      }
      if (value.length > 10) {
        return `${path}.${key} 条件数量超出上限（10）`
      }
      for (let i = 0; i < value.length; i += 1) {
        const err = validateFilterNode(value[i], allowedFields, `${path}.${key}[${i}]`)
        if (err) return err
      }
      continue
    }
    if (key.startsWith('$')) {
      return `${path} 顶层不允许操作符 ${key}`
    }
    if (DENIED_FIELD_RE.test(key)) {
      return `${path} 字段 ${key} 属于敏感字段，禁止查询`
    }
    if (key !== '_id' && !allowedFields.includes(key)) {
      return `${path} 字段 ${key} 不在该集合白名单内`
    }
    if (value !== null && typeof value === 'object' && !Array.isArray(value)) {
      for (const [op, opValue] of Object.entries(value)) {
        if (!ALLOWED_OPS.has(op)) {
          return `${path}.${key} 不支持的操作符 ${op}`
        }
        if (op === '$in' || op === '$nin') {
          if (!Array.isArray(opValue) || !opValue.every(isScalar)) {
            return `${path}.${key}.${op} 必须是标量数组`
          }
          if (opValue.length > MAX_IN_VALUES) {
            return `${path}.${key}.${op} 数组长度超出上限（${MAX_IN_VALUES}）`
          }
        } else if (!isScalar(opValue)) {
          return `${path}.${key}.${op} 必须是标量值`
        }
      }
      continue
    }
    if (Array.isArray(value)) {
      if (!value.every(isScalar)) {
        return `${path}.${key} 数组值必须全为标量`
      }
      continue
    }
    if (!isScalar(value)) {
      return `${path}.${key} 值必须是标量或标量数组`
    }
  }
  return null
}

function validateFields(rawFields, allowedFields) {
  if (rawFields === undefined || rawFields === null) return { ok: true, value: undefined }
  if (!Array.isArray(rawFields)) return { ok: false, reason: 'fields 必须是数组' }
  const cleaned = []
  for (const field of rawFields) {
    if (typeof field !== 'string' || !field.trim()) {
      return { ok: false, reason: 'fields 必须是字符串数组' }
    }
    const name = field.trim()
    if (DENIED_FIELD_RE.test(name)) {
      return { ok: false, reason: `fields 字段 ${name} 属于敏感字段，禁止投影` }
    }
    if (name !== '_id' && !allowedFields.includes(name)) {
      return { ok: false, reason: `fields 字段 ${name} 不在该集合白名单内` }
    }
    if (!cleaned.includes(name)) cleaned.push(name)
  }
  if (cleaned.length > MAX_FIELDS) {
    return { ok: false, reason: `fields 数量超出上限（${MAX_FIELDS}）` }
  }
  return { ok: true, value: cleaned }
}

/**
 * 校验并归一化查询计划。
 * @param {unknown} raw 模型输出的 JSON 对象
 * @returns {{ok:false, reason:string} | {ok:true, plan:object}}
 */
export function validateQueryPlan(raw) {
  if (!raw || typeof raw !== 'object' || Array.isArray(raw)) {
    return { ok: false, reason: '查询计划必须是 JSON 对象' }
  }
  const collection = typeof raw.collection === 'string' ? raw.collection.trim().toLowerCase() : ''
  if (!collection || !Object.prototype.hasOwnProperty.call(COLLECTION_FIELDS, collection)) {
    return { ok: false, reason: `集合 ${collection || '(空)'} 不在白名单内` }
  }
  const action = raw.action === 'count' ? 'count' : raw.action === 'find' ? 'find' : null
  if (!action) {
    return { ok: false, reason: 'action 必须是 count 或 find' }
  }
  const allowedFields = COLLECTION_FIELDS[collection]

  const rawFilter = raw.filter === undefined || raw.filter === null ? {} : raw.filter
  const filterError = validateFilterNode(rawFilter, allowedFields, 'filter')
  if (filterError) return { ok: false, reason: filterError }

  let limit = DEFAULT_LIMIT
  if (raw.limit !== undefined && raw.limit !== null) {
    const parsed = Number(raw.limit)
    if (!Number.isFinite(parsed) || parsed < 1) {
      return { ok: false, reason: 'limit 必须是正整数' }
    }
    limit = Math.min(Math.floor(parsed), MAX_LIMIT)
  }

  const fieldsResult = validateFields(raw.fields, allowedFields)
  if (!fieldsResult.ok) return { ok: false, reason: fieldsResult.reason }

  return {
    ok: true,
    plan: {
      collection,
      action,
      filter: rawFilter,
      limit,
      ...(fieldsResult.value ? { fields: fieldsResult.value } : {})
    }
  }
}

export const DB_QUERY_RULES_HINT =
  `可用集合：${Object.keys(COLLECTION_FIELDS).join(', ')}。` +
  'filter 键必须是该集合白名单字段（_id 除外一律需在白名单），操作符仅支持 $eq $ne $gt $gte $lt $lte $in $nin $and $or。' +
  'limit 最大 50。fields 为可选的投影字段数组（_id 始终允许）。'
