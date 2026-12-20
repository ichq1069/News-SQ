// 解析小程序码自定义 scene：{bindingId}.{YYYYMMDD} / {ch}_{YYYYMMDD} / YYYYMMDD
function pad2(value) {
  return value < 10 ? `0${value}` : String(value)
}

function yyyymmddToIso(text) {
  const s = String(text || "")
  if (!/^\d{8}$/.test(s)) return ""
  return `${s.slice(0, 4)}-${s.slice(4, 6)}-${s.slice(6, 8)}`
}

function parseScene(raw) {
  const scene = String(raw || "").trim()
  if (!scene) return { bindingId: 0, day: "", scene: "" }
  const datedBinding = /^(\d{1,10})\.(\d{8})$/.exec(scene)
  if (datedBinding) {
    return { bindingId: Number(datedBinding[1]) || 0, day: yyyymmddToIso(datedBinding[2]), scene }
  }
  const datedBindingToken = /^(\d{1,10})\.(\d{8})\.([A-Za-z0-9]{1,12})$/.exec(scene)
  if (datedBindingToken) {
    return { bindingId: Number(datedBindingToken[1]) || 0, day: yyyymmddToIso(datedBindingToken[2]), scene }
  }
  const datedChannel = /^([A-Za-z0-9_-]{1,16})_(\d{8})$/.exec(scene)
  if (datedChannel) {
    return { bindingId: 0, day: yyyymmddToIso(datedChannel[2]), scene }
  }
  const datedChannelToken = /^([A-Za-z0-9_-]{1,16})_(\d{8})_([A-Za-z0-9]{1,12})$/.exec(scene)
  if (datedChannelToken) {
    return { bindingId: 0, day: yyyymmddToIso(datedChannelToken[2]), scene }
  }
  if (/^\d{8}$/.test(scene)) {
    return { bindingId: 0, day: yyyymmddToIso(scene), scene }
  }
  // 专属链接 token：{bindingId}.{nonce}，无业务日
  const link = /^(\d{1,10})\.([A-Za-z0-9_-]{16,})$/.exec(scene)
  if (link) {
    return { bindingId: Number(link[1]) || 0, day: "", scene: "link" }
  }
  return { bindingId: 0, day: "", scene }
}

module.exports = { parseScene, yyyymmddToIso }
