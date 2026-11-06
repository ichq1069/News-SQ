const STORAGE_KEY = 'mine_hero_gradient'
const DEFAULT_ID = 'default'

const PRESETS = [
  {
    id: 'default',
    name: '默认',
    light: 'linear-gradient(165deg, #e9f1ff 0%, #f1ecff 46%, #ffeef7 100%)',
    dark: 'linear-gradient(165deg, #151a26 0%, #1d1b2f 52%, #261a29 100%)'
  },
  {
    id: 'sky',
    name: '晴空',
    light: 'linear-gradient(160deg, #e6f3ff 0%, #cfe8ff 52%, #eaf6ff 100%)',
    dark: 'linear-gradient(160deg, #0d1a2b 0%, #10243a 55%, #0b1626 100%)'
  },
  {
    id: 'dusk',
    name: '暮光',
    light: 'linear-gradient(160deg, #f3e8ff 0%, #e5d4ff 50%, #ffe8f3 100%)',
    dark: 'linear-gradient(160deg, #1d1430 0%, #261a3d 55%, #1a1026 100%)'
  },
  {
    id: 'sea',
    name: '海盐',
    light: 'linear-gradient(160deg, #e3fbff 0%, #cdeff7 55%, #e9f7ff 100%)',
    dark: 'linear-gradient(160deg, #0b2229 0%, #0f2a33 55%, #0a1b21 100%)'
  },
  {
    id: 'sunset',
    name: '晚霞',
    light: 'linear-gradient(160deg, #fff0e6 0%, #ffd9d2 50%, #ffe6f2 100%)',
    dark: 'linear-gradient(160deg, #2b1613 0%, #3a1d19 52%, #2a1320 100%)'
  },
  {
    id: 'forest',
    name: '森野',
    light: 'linear-gradient(160deg, #e9f9ee 0%, #d5f0df 55%, #eef9f0 100%)',
    dark: 'linear-gradient(160deg, #10241a 0%, #143024 55%, #0d1b14 100%)'
  },
  {
    id: 'taro',
    name: '香芋',
    light: 'linear-gradient(160deg, #f1e9ff 0%, #e6ddff 55%, #f7ecff 100%)',
    dark: 'linear-gradient(160deg, #1c1730 0%, #251d3f 55%, #191327 100%)'
  },
  {
    id: 'dawn',
    name: '晨曦',
    light: 'linear-gradient(160deg, #fff8e6 0%, #ffedd1 52%, #fff3e0 100%)',
    dark: 'linear-gradient(160deg, #2a2110 0%, #382c15 55%, #221a0d 100%)'
  },
  {
    id: 'graphite',
    name: '石墨',
    light: 'linear-gradient(160deg, #eef1f6 0%, #e2e7ef 55%, #f3f5f9 100%)',
    dark: 'linear-gradient(160deg, #1b1d22 0%, #22262d 55%, #16181c 100%)'
  }
]

function getSelectedId() {
  try {
    return wx.getStorageSync(STORAGE_KEY) || ''
  } catch (error) {
    return ''
  }
}

function setSelectedId(id) {
  try {
    if (id) {
      wx.setStorageSync(STORAGE_KEY, id)
    } else {
      wx.removeStorageSync(STORAGE_KEY)
    }
  } catch (error) {
    // 忽略本地存储异常
  }
}

function clearSelected() {
  setSelectedId('')
}

function findPreset(id) {
  for (let i = 0; i < PRESETS.length; i += 1) {
    if (PRESETS[i].id === id) return PRESETS[i]
  }
  return null
}

function list() {
  return PRESETS
}

function resolveGradient(id, dark) {
  const preset = findPreset(id)
  if (!preset) return ''
  return dark && preset.dark ? preset.dark : preset.light
}

function resolveSelected(dark) {
  const id = getSelectedId()
  if (!id) return ''
  return resolveGradient(id, dark)
}

function styleFor(dark) {
  const css = resolveSelected(dark)
  return css ? `--hero-gradient: ${css};` : ''
}

module.exports = {
  DEFAULT_ID,
  list,
  getSelectedId,
  setSelectedId,
  clearSelected,
  findPreset,
  resolveGradient,
  resolveSelected,
  styleFor
}
