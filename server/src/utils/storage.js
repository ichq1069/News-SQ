import { Config } from '../models/Config.js'
import { StorageGroup } from '../models/StorageGroup.js'

// 用存储源覆盖合并出与 Config.storage 同构的对象：
// 活跃类型使用该源的凭证，其余类型保留全局配置（本地目录、缩略图等仍可读取）
const mergeSource = (base, source) => {
  const merged = {
    ...base,
    type: source.type,
    [source.type]: {
      ...(base[source.type] && typeof base[source.type] === 'object' ? base[source.type].toObject?.() ?? { ...base[source.type] } : {}),
      ...(source[source.type] || {})
    }
  }
  merged.sourceId = source.id
  return merged
}

// 解析上传目标：用户所属启用存储组的源 > 站点默认源
// 返回 { storage, sourceId }，storage 与旧 Config.storage 同构
export const resolveStorage = async (user, config) => {
  const conf = config || await Config.findOne()
  const base = conf.storage
  const sources = base.sources || []
  let source = null
  const groupId = user && user.storageGroupId
  if (groupId) {
    try {
      const group = await StorageGroup.findById(groupId)
      if (group && group.enabled) {
        source = sources.find(s => s.id === group.storageSourceId && s.enabled) || null
      }
    } catch (error) {
      source = null
    }
  }
  if (!source) {
    source = sources.find(s => s.id === base.defaultSourceId && s.enabled)
      || sources.find(s => s.enabled)
      || null
  }
  if (!source) {
    // 未迁移的遗留配置：直接使用全局存储
    return { storage: base, sourceId: null }
  }
  // Notion 文件存储已下线：命中 notion 源时回退本地，随响应返回回退提示
  if (source.type === 'notion') {
    const localSource = sources.find(s => s.type === 'local' && s.enabled) || null
    if (localSource) {
      const storage = mergeSource(base, localSource)
      storage.storageFallback = 'local'
      return { storage, sourceId: localSource.id }
    }
    const storage = { ...base, type: 'local', sourceId: null, storageFallback: 'local' }
    return { storage, sourceId: null }
  }
  return { storage: mergeSource(base, source), sourceId: source.id }
}

// 描述当前生效的存储源（面向用户展示名称与类型）
export const describeActiveStorage = async (user, config) => {
  const conf = config || await Config.findOne()
  const { sourceId } = await resolveStorage(user, conf)
  const sources = (conf.storage && conf.storage.sources) || []
  const source = sourceId ? sources.find(s => s.id === sourceId) : null
  if (!source) {
    return { sourceId: null, name: '本地存储', type: 'local' }
  }
  return { sourceId: source.id, name: source.name || source.type, type: source.type }
}

// 解析图片记录对应的存储（按图片上的源 id），源已删除时回退全局配置
export const resolveStorageForImage = async (imageInfo) => {
  const conf = await Config.findOne()
  const base = conf.storage
  const sources = base.sources || []
  const source = imageInfo.storageSourceId
    ? sources.find(s => s.id === imageInfo.storageSourceId)
    : null
  if (!source) {
    return base
  }
  return mergeSource(base, source)
}

// 解析 Telegram 上传代理：显式配置优先，其次本地代理服务默认出口
export const resolveTelegramProxy = async (explicit) => {
  if (explicit) {
    return { proxy: explicit, usedDefault: false, fallbackDirect: false }
  }
  try {
    const config = await Config.findOne()
    const p = config?.proxy
    if (p?.enabled && p.localAddress) {
      return { proxy: p.localAddress, usedDefault: true, fallbackDirect: !!p.fallbackDirect }
    }
  } catch {
    // 配置读取失败时按无默认代理处理
  }
  return { proxy: undefined, usedDefault: false, fallbackDirect: false }
}
