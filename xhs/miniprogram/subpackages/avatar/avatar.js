const { THREE, GLTFLoader, WechatPlatform } = require('./vendor/three.js')
const theme = require('../../utils/theme')

const BASE_URL = 'subpackages/avatar/assets/base.glb'
const COATS = [
  { key: 'red', label: '红色外套', url: 'subpackages/avatar/assets/coat-red.glb' },
  { key: 'blue', label: '蓝色外套', url: 'subpackages/avatar/assets/coat-blue.glb' }
]

const MORPHS = [
  { key: 'face_shape', label: '脸型', value: 50 },
  { key: 'eye_spacing', label: '眼距', value: 50 },
  { key: 'nose', label: '鼻子', value: 50 },
  { key: 'mouth', label: '嘴巴', value: 50 },
  { key: 'skin_tone', label: '肤色', value: 50 }
]

function clamp(value, min, max) {
  return Math.min(max, Math.max(min, value))
}

function touchX(touch) {
  if (touch.clientX !== undefined) return touch.clientX
  if (touch.pageX !== undefined) return touch.pageX
  return touch.x || 0
}

function touchY(touch) {
  if (touch.clientY !== undefined) return touch.clientY
  if (touch.pageY !== undefined) return touch.pageY
  return touch.y || 0
}

Page({
  data: {
    themeClass: 'theme-light',
    loading: true,
    error: '',
    fpsText: '',
    coats: COATS.map((item) => ({ key: item.key, label: item.label })),
    activeCoat: '',
    activeCoatLabel: '无',
    morphs: MORPHS.map((item) => ({ key: item.key, label: item.label, value: item.value })),
    boneSummary: '-',
    morphSummary: '-',
    triangleText: '-'
  },

  onLoad() {
    this._loop = this.loop.bind(this)
    this._frames = 0
    this._fpsTs = 0
    this.morphValues = {}
    MORPHS.forEach((item) => {
      this.morphValues[item.key] = item.value
    })
  },

  onReady() {
    this.setData({
      themeClass: theme.apply(theme.readMode()) === 'dark' ? 'theme-dark' : 'theme-light'
    })
    this.initScene()
      .then(() => this.loadBase())
      .catch((err) => {
        console.error('[avatar] init failed', err)
        this.setData({
          loading: false,
          error: (err && err.message) || '3D 场景初始化失败，请使用真机预览'
        })
      })
  },

  onShow() {
    if (this.renderer && !this._raf) this.startLoop()
  },

  onHide() {
    this.stopLoop()
  },

  onUnload() {
    this.stopLoop()
    this.disposeAll()
  },

  initScene() {
    return new Promise((resolve, reject) => {
      const query = wx.createSelectorQuery().in(this)
      query
        .select('#avatar-canvas')
        .fields({ node: true, size: true })
        .exec((res) => {
          const info = res && res[0]
          if (!info || !info.node) {
            reject(new Error('当前环境不支持 WebGL 画布，请使用真机预览'))
            return
          }
          const canvas = info.node
          const width = Math.max(1, info.width)
          const height = Math.max(1, info.height)
          const dpr = Math.min(2, wx.getSystemInfoSync().pixelRatio || 1)

          const platform = new WechatPlatform(canvas, width, height)
          THREE.PLATFORM.set(platform)

          const renderer = new THREE.WebGLRenderer({
            canvas,
            antialias: true,
            alpha: true
          })
          renderer.setPixelRatio(dpr)
          renderer.setSize(width, height, false)
          renderer.outputEncoding = THREE.sRGBEncoding
          renderer.setClearColor(0x000000, 0)

          const scene = new THREE.Scene()
          const camera = new THREE.PerspectiveCamera(38, width / height, 0.1, 100)
          camera.position.set(0, 1.05, 3.1)
          camera.lookAt(0, 0.85, 0)

          const hemi = new THREE.HemisphereLight(0xffffff, 0x8899aa, 1.6)
          scene.add(hemi)
          const key = new THREE.DirectionalLight(0xffffff, 1.8)
          key.position.set(2.2, 3.4, 2.6)
          scene.add(key)
          const fill = new THREE.DirectionalLight(0xffffff, 0.7)
          fill.position.set(-2.4, 1.6, -2.2)
          scene.add(fill)

          const root = new THREE.Group()
          scene.add(root)

          this.canvas = canvas
          this.platform = platform
          this.renderer = renderer
          this.scene = scene
          this.camera = camera
          this.root = root
          this.skinLight = new THREE.Color(0xf3d3bd)
          this.skinDark = new THREE.Color(0x9a6244)
          this.tmpColor = new THREE.Color()
          this._raf = null

          this.startLoop()
          resolve()
        })
    })
  },

  loadGlb(url) {
    return new Promise((resolve, reject) => {
      new GLTFLoader().load(url, resolve, undefined, (err) => {
        reject(new Error('模型加载失败：' + url + ' ' + ((err && err.message) || '')))
      })
    })
  },

  loadBase() {
    return this.loadGlb(BASE_URL).then((gltf) => {
      this.baseScene = gltf.scene
      this.baseScene.traverse((obj) => {
        if (obj.isSkinnedMesh) {
          obj.frustumCulled = false
          this.baseMesh = obj
          this.baseSkeleton = obj.skeleton
        }
      })
      if (!this.baseMesh || !this.baseSkeleton) throw new Error('基底模型缺少骨骼网格')
      this.root.add(this.baseScene)

      const dict = this.baseMesh.morphTargetDictionary || {}
      const tris = this.triangleCount(this.baseMesh)
      this.setData({
        loading: false,
        boneSummary: this.baseSkeleton.bones.map((bone) => bone.name).join(', '),
        morphSummary: Object.keys(dict).join(', ') || '无',
        triangleText: String(tris)
      })
      this.applyMorphs()
    })
  },

  triangleCount(mesh) {
    const geometry = mesh.geometry
    if (!geometry) return 0
    if (geometry.index) return Math.floor(geometry.index.count / 3)
    const position = geometry.attributes.position
    return position ? Math.floor(position.count / 3) : 0
  },

  findCoat(key) {
    for (let i = 0; i < COATS.length; i += 1) {
      if (COATS[i].key === key) return COATS[i]
    }
    return null
  },

  pickCoat(event) {
    const key = String(event.currentTarget.dataset.key || '')
    if (key === this.data.activeCoat) return
    if (!key) {
      this.removeCoat()
      this.setData({ activeCoat: '', activeCoatLabel: '无' })
      return
    }
    const coat = this.findCoat(key)
    if (!coat) return
    if (this._coatLoading) return
    this._coatLoading = true
    this.loadGlb(coat.url)
      .then((gltf) => {
        this.removeCoat()
        let mesh = null
        gltf.scene.traverse((obj) => {
          if (obj.isSkinnedMesh && !mesh) mesh = obj
        })
        if (!mesh) throw new Error('服饰模型缺少蒙皮网格')
        mesh.frustumCulled = false
        mesh.bind(this.baseSkeleton, new THREE.Matrix4())
        this.coatMesh = mesh
        this.root.add(mesh)
        this.setData({ activeCoat: key, activeCoatLabel: coat.label })
      })
      .catch((err) => {
        wx.showToast({ title: (err && err.message) || '换装失败', icon: 'none' })
      })
      .then(() => {
        this._coatLoading = false
      })
  },

  removeCoat() {
    if (!this.coatMesh) return
    this.root.remove(this.coatMesh)
    this.disposeObject(this.coatMesh)
    this.coatMesh = null
  },

  onMorphChanging(event) {
    this.applyMorphValue(event.currentTarget.dataset.key, Number(event.detail.value))
  },

  onMorphChange(event) {
    this.applyMorphValue(event.currentTarget.dataset.key, Number(event.detail.value))
  },

  applyMorphValue(key, value) {
    this.morphValues[key] = value
    const morphs = this.data.morphs
    for (let i = 0; i < morphs.length; i += 1) {
      if (morphs[i].key === key) {
        const patch = {}
        patch['morphs[' + i + '].value'] = value
        this.setData(patch)
        break
      }
    }
    if (key === 'skin_tone') {
      this.applySkinTone(value)
    } else {
      this.applyMorphs()
    }
  },

  applyMorphs() {
    if (!this.baseMesh) return
    const dict = this.baseMesh.morphTargetDictionary || {}
    const influences = this.baseMesh.morphTargetInfluences || []
    const morphs = this.data.morphs
    for (let i = 0; i < morphs.length; i += 1) {
      const item = morphs[i]
      const index = dict[item.key]
      if (index === undefined || index < 0) continue
      const value = this.morphValues[item.key]
      influences[index] = (value - 50) / 50
    }
  },

  applySkinTone(value) {
    if (!this.baseMesh) return
    const t = clamp(Number(value) / 100, 0, 1)
    this.tmpColor.copy(this.skinLight).lerp(this.skinDark, t)
    const materials = Array.isArray(this.baseMesh.material)
      ? this.baseMesh.material
      : [this.baseMesh.material]
    materials.forEach((material) => {
      if (material && material.color) material.color.copy(this.tmpColor)
    })
  },

  resetFace() {
    MORPHS.forEach((item) => {
      this.morphValues[item.key] = 50
    })
    const morphs = MORPHS.map((item) => ({ key: item.key, label: item.label, value: 50 }))
    this.setData({ morphs })
    this.baseMesh.morphTargetInfluences.forEach((_, index) => {
      this.baseMesh.morphTargetInfluences[index] = 0
    })
    this.applySkinTone(50)
  },

  onTouchStart(event) {
    const touches = event.touches || []
    if (touches.length >= 2) {
      this._mode = 'zoom'
      this._startDist = this.touchDistance(touches)
      this._startCamZ = this.camera ? this.camera.position.z : 3.1
      return
    }
    if (touches.length === 1) {
      this._mode = 'rotate'
      this._lastX = touchX(touches[0])
      this._lastY = touchY(touches[0])
    }
  },

  onTouchMove(event) {
    if (!this.root) return
    const touches = event.touches || []
    if (this._mode === 'zoom' && touches.length >= 2) {
      const dist = this.touchDistance(touches)
      if (dist > 0 && this._startDist > 0) {
        const next = this._startCamZ * (this._startDist / dist)
        this.camera.position.z = clamp(next, 1.6, 5.2)
      }
      return
    }
    if (this._mode === 'rotate' && touches.length === 1) {
      const x = touchX(touches[0])
      const y = touchY(touches[0])
      this.root.rotation.y += (x - this._lastX) * 0.01
      this.root.rotation.x = clamp(this.root.rotation.x + (y - this._lastY) * 0.008, -0.6, 0.6)
      this._lastX = x
      this._lastY = y
    }
  },

  onTouchEnd() {
    this._mode = ''
  },

  touchDistance(touches) {
    if (!touches || touches.length < 2) return 0
    const dx = touchX(touches[0]) - touchX(touches[1])
    const dy = touchY(touches[0]) - touchY(touches[1])
    return Math.sqrt(dx * dx + dy * dy)
  },

  startLoop() {
    if (!this.canvas || this._raf) return
    this._fpsTs = Date.now()
    this._frames = 0
    this._raf = this.canvas.requestAnimationFrame(this._loop)
  },

  stopLoop() {
    if (this.canvas && this._raf) this.canvas.cancelAnimationFrame(this._raf)
    this._raf = null
  },

  loop() {
    if (!this.renderer) return
    this.renderer.render(this.scene, this.camera)
    this._frames += 1
    const now = Date.now()
    if (now - this._fpsTs >= 1000) {
      this.setData({ fpsText: this._frames + ' FPS' })
      this._frames = 0
      this._fpsTs = now
    }
    this._raf = this.canvas.requestAnimationFrame(this._loop)
  },

  disposeObject(object) {
    object.traverse((obj) => {
      if (obj.geometry) obj.geometry.dispose()
      if (!obj.material) return
      const materials = Array.isArray(obj.material) ? obj.material : [obj.material]
      materials.forEach((material) => {
        Object.keys(material).forEach((key) => {
          const value = material[key]
          if (value && value.isTexture) value.dispose()
        })
        material.dispose()
      })
    })
  },

  disposeAll() {
    if (this.baseScene) this.disposeObject(this.baseScene)
    if (this.coatMesh) this.disposeObject(this.coatMesh)
    this.coatMesh = null
    this.baseMesh = null
    this.baseSkeleton = null
    if (this.renderer) {
      this.renderer.dispose()
      this.renderer = null
    }
    if (this.scene) this.scene.clear()
    this.scene = null
    this.camera = null
    this.root = null
    if (THREE.PLATFORM) THREE.PLATFORM.dispose()
    this.platform = null
    this.canvas = null
  }
})
