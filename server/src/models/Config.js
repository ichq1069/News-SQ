import mongoose from 'mongoose'

const configSchema = new mongoose.Schema({
  // 网站配置
  site: {
    // 网站标题
    title: {
      type: String,
      default: 'Stb 图床'
    },
    // 网站url
    url: {
      type: String,
      default: ''
    },
    // 相册独立域名：配置后可用「该域名/相册后缀」直接打开相册分享页
    albumDomain: {
      type: String,
      default: '',
      trim: true,
      lowercase: true
    },
    // 附加相册域名：与 albumDomain 共用同一套「域名/相册后缀」路由
    albumDomains: {
      type: [String],
      default: []
    },
    // 验证码
    captcha: {
      type: Boolean,
      default: false
    },
    // 是否开启注册
    register: {
      type: Boolean,
      default: true
    },
    // 是否开启邀请码注册
    inviteCodeRequired: {
      type: Boolean,
      default: false
    },
    // 是否开启游客上传
    anonymousUpload: {
      type: Boolean,
      default: false
    },
    // 是否API文档页面
    api: {
      type: Boolean,
      default: false
    },
    // 是否开启图片广场
gallery: {
        type: Boolean,
        default: true
      }
  },
  // 注册设置（与 SMTP 解耦，独立控制）
  registration: {
    // 是否开启注册（原 site.register 开关，此处保留为唯一权威）
    enabled: {
      type: Boolean,
      default: true
    },
    // 注册方式：direct 直接注册 / verify_code 邮箱验证码 / invite_code 邀请码
    mode: {
      type: String,
      enum: ['direct', 'verify_code', 'invite_code'],
      default: 'verify_code'
    }
  },
  upload: {
    allowedFormats: {
      type: [String],
      default: ['jpg', 'jpeg', 'png', 'gif', 'webp', 'mp4', 'mov']
    },
    // 同时上传数量
    concurrentUploads: {
      type: Number,
      default: 10
    },
    maxSize: {
      type: Number,  // 单位：MB
      default: 5
    },
    minWidth: {
      type: Number,
      default: 0
    },
    minHeight: {
      type: Number,
      default: 0
    },
    maxWidth: {
      type: Number,
      default: 0
    },
    maxHeight: {
      type: Number,
      default: 0
    },
    convertFormat: {
      type: String,
      enum: ['', 'jpeg', 'jpg', 'png', 'webp', 'gif'],
      default: 'webp'
    },
    keepOriginal: {
      type: Boolean,
      default: true
    },
    qualityOpen: {
      type: Boolean,
      default: false
    },
    quality: {
      type: Number,
      min: 1,
      max: 100,
      default: 80
    },
    dailyLimit: {
      type: Number,
      default: 100
    },
    namingRule: {
      type: String,
      default: '{Ymd}/{uniqid}.{ext}'  // 默认规则：年月日/唯一ID.扩展名
    },
    // 上传目录
    path: {
      type: String,
      default: 'uploads'
    },
    // 感知指纹去重开关
    dedupEnabled: {
      type: Boolean,
      default: true
    },
    // 判重阈值：汉明距离 0-64，越小越严格
    phashThreshold: {
      type: Number,
      default: 4
    }
  },
  // 展示缩略图：仅影响展示层出图尺寸与质量，原图与数据库记录始终保留原图
  thumbnail: {
    enabled: {
      type: Boolean,
      default: true
    },
    // 小图（后台表格）
    smallWidth: {
      type: Number,
      min: 64,
      max: 640,
      default: 160
    },
    // 选择器/缩略条
    selectWidth: {
      type: Number,
      min: 96,
      max: 640,
      default: 240
    },
    // 列表/网格
    listWidth: {
      type: Number,
      min: 96,
      max: 1280,
      default: 480
    },
    // 相册封面
    coverWidth: {
      type: Number,
      min: 96,
      max: 1600,
      default: 640
    },
    // 详情预览
    detailWidth: {
      type: Number,
      min: 160,
      max: 1920,
      default: 960
    },
    // 灯箱大图
    largeWidth: {
      type: Number,
      min: 320,
      max: 1920,
      default: 1600
    },
    // WebP 质量
    quality: {
      type: Number,
      min: 50,
      max: 85,
      default: 72
    }
  },
  watermark: {
    enabled: {
      type: Boolean,
      default: false
    },
    type: {
      type: String,
      enum: ['text', 'image'],
      default: 'text'
    },
    text: {
      content: {
        type: String,
        default: ''
      },
      fontSize: {
        type: Number,
        default: 24
      },
      color: {
        type: String,
        default: '#000000'
      },
      position: {
        type: String,
        enum: ['top-left', 'top-right', 'bottom-left', 'bottom-right', 'center'],
        default: 'bottom-right'
      }
    },
    image: {
      path: {
        type: String,
        default: ''
      },
      opacity: {
        type: Number,
        default: 0.5
      },
      position: {
        type: String,
        enum: ['top-left', 'top-right', 'bottom-left', 'bottom-right', 'center'],
        default: 'bottom-right'
      }
    }
  },
  ip: {
    enabled: {
      type: Boolean,
      default: false
    },
    blacklist: {
      type: [String],
      default: []
    }
  },
  // 存储配置
  storage: {
    type: {
      type: String,
      enum: ['local', 'oss', 'cos', 'r2', 's3', 'qiniu', 'upyun', 'sftp', 'ftp', 'webdav', 'telegram', 'github'],
      default: 'local'
    },
    // 多存储源列表，每条含独立凭证；type 枚举保留 notion 仅为兼容遗留已下线源的存储与删除
    sources: {
      type: [{
        id: { type: String, required: true },
        name: { type: String, required: true, trim: true },
        type: {
          type: String,
          enum: ['local', 'oss', 'cos', 'r2', 's3', 'qiniu', 'upyun', 'sftp', 'ftp', 'webdav', 'telegram', 'github', 'notion'],
          default: 'local'
        },
        enabled: { type: Boolean, default: true },
        local: { type: mongoose.Schema.Types.Mixed },
        oss: { type: mongoose.Schema.Types.Mixed },
        cos: { type: mongoose.Schema.Types.Mixed },
        s3: { type: mongoose.Schema.Types.Mixed },
        r2: { type: mongoose.Schema.Types.Mixed },
        qiniu: { type: mongoose.Schema.Types.Mixed },
        upyun: { type: mongoose.Schema.Types.Mixed },
        sftp: { type: mongoose.Schema.Types.Mixed },
        ftp: { type: mongoose.Schema.Types.Mixed },
        webdav: { type: mongoose.Schema.Types.Mixed },
        telegram: { type: mongoose.Schema.Types.Mixed },
        github: { type: mongoose.Schema.Types.Mixed },
        notion: { type: mongoose.Schema.Types.Mixed }
      }],
      default: []
    },
    // 站点默认存储源 id，游客与未分组用户使用
    defaultSourceId: {
      type: String,
      default: ''
    },
    // 本地存储
    local: {
      path: {
        type: String,
        default: '/'
      }
    },
    // 阿里oss
    oss: {
      // 阿里云账号的AccessKey ID
      accessKeyId: {
        type: String,
        default: ''
      },
      // 阿里云账号的AccessKey Secret
      accessKeySecret: {
        type: String,
        default: ''
      },
      // Bucket名称
      bucket: {
        type: String,
        default: ''
      },
      // Bucket所在地域
      region: {
        type: String,
        default: ''
      },
      // 外网传输加速域名
      endpoint: {
        type: String,
        default: ''
      },
      // 内网传输加速域名
      internal: {
        type: String,
        default: ''
      },
      isCname: {
        type: Boolean,
        default: false
      },
      // 存储目录
      path: {
        type: String,
        default: '/'
      }
    },
    // 腾讯云cos
    cos: {
      // 腾讯云账号的SecretId
      secretId: {
        type: String,
        default: ''
      },
      // 腾讯云账号的SecretKey
      secretKey: {
        type: String,
        default: ''
      },
      // Bucket名称
      bucket: {
        type: String,
        default: ''
      },
      // Bucket所在地域
      region: {
        type: String,
        default: ''
      },
      // 存储目录
      filePath: {
        type: String,
        default: '/'
      },
    },
    // AWS S3 配置
    s3: {
      accessKeyId: {
        type: String,
        default: ''
      },
      secretAccessKey: {
        type: String,
        default: ''
      },
      bucket: {
        type: String,
        default: ''
      },
      region: {
        type: String,
        default: ''
      },
      endpoint: {
        type: String,
        default: ''
      },
      directory: {
        type: String,
        default: 'uploads'
      }
    },
    // Cloudflare R2 配置
    r2: {
      accountId: {
        type: String,
        default: ''
      },
      accessKeyId: {
        type: String,
        default: ''
      },
      secretAccessKey: {
        type: String,
        default: ''
      },
      bucket: {
        type: String,
        default: ''
      },
      publicUrl: {
        type: String,
        default: ''
      },
      directory: {
        type: String,
        default: 'uploads'
      }
    },
    // 七牛云
    qiniu: {
      accessKey: {
        type: String,
        default: ''
      },
      secretKey: {
        type: String,
        default: ''
      },
      bucket: {
        type: String,
        default: ''
      },
      domain: {
        type: String,
        default: ''
      }
    },
    // 又拍云
    upyun: {
      service: {  // 服务名称
        type: String,
        default: ''
      },
      operator: {  // 操作员
        type: String,
        default: ''
      },
      password: {  // 操作员密码
        type: String,
        default: ''
      },
      domain: {  // 访问域名
        type: String,
        default: ''
      },
      directory: {  // 存储目录
        type: String,
        default: 'uploads'
      }
    },
    // SFTP 配置
    sftp: {
      host: {  // 主机地址
        type: String,
        default: ''
      },
      port: {  // 端口
        type: Number,
        default: 22
      },
      username: {  // 用户名
        type: String,
        default: ''
      },
      password: {  // 密码
        type: String,
        default: ''
      },
      connectTimeout: {  // 连接超时时间(毫秒)
        type: Number,
        default: 10
      },
      retries: {  // 连接最大尝试次数
        type: Number,
        default: 4
      },
      useSSH: {  // 是否使用SSH密钥认证
        type: Boolean,
        default: false
      },
      privateKey: {  // 私钥
        type: String,
        default: ''
      },
      passphrase: {  // 私钥口令
        type: String,
        default: ''
      },
      hostFingerprint: {  // 主机指纹
        type: String,
        default: ''
      },
      domain: {  // 访问域名
        type: String,
        default: ''
      },
      directory: {  // 存储目录
        type: String,
        default: 'uploads'
      }
    },
    // FTP 配置
    ftp: {
      host: {  // 主机地址
        type: String,
        default: ''
      },
      port: {  // 端口
        type: Number,
        default: 21
      },
      username: {  // 用户名
        type: String,
        default: ''
      },
      password: {  // 密码
        type: String,
        default: ''
      },
      transferMode: {  // 传输模式 (binary/ascii)
        type: String,
        default: 'binary'
      },
      connectTimeout: {  // 连接超时时间
        type: Number,
        default: 90
      },
      passive: {  // 是否使用被动模式
        type: Boolean,
        default: false
      },
      secure: {  // 是否使用 SSL 连接
        type: Boolean,
        default: false
      },
      ignorePassiveIP: {  // 是否忽略被动模式下的远程 IP 地址
        type: Boolean,
        default: false
      },
      useUnixTimestamp: {  // 是否启用 Unix 时间戳
        type: Boolean,
        default: false
      },
      useUTF8: {  // 是否启用 UTF-8 编码
        type: Boolean,
        default: false
      },
      recursive: {  // 是否手动递归
        type: Boolean,
        default: false
      },
      domain: {  // 访问域名
        type: String,
        default: ''
      },
      directory: {  // 存储目录
        type: String,
        default: 'uploads'
      }
    },
    // WebDAV 配置
    webdav: {
      directory: {  // 存储目录
        type: String,
        default: 'uploads'
      },
      url: {  // 连接地址
        type: String,
        default: ''
      },
      authType: {  // 认证方式 (basic/digest)
        type: String,
        default: 'auto'
      },
      username: {  // 用户名
        type: String,
        default: ''
      },
      password: {  // 密码
        type: String,
        default: ''
      },
      domain: {  // 访问域名
        type: String,
        default: ''
      }
    },
    // Telegram 配置
    telegram: {
      botToken: {  // Bot Token
        type: String,
        default: ''
      },
      chatId: {  // 目标聊天ID
        type: String,
        default: ''
      },
      proxy: {  // 代理地址
        type: String,
        default: ''
      },
      polling: { // 是否轮询
        type: Boolean,
        default: false
      },
      timeout: { // 超时时间
        type: Number,
        default: 30
      }
    },
    // GitHub 配置
    github: {
      token: { // GitHub 个人访问令牌
        type: String,
        default: ''
      },
      owner: { // 仓库所有者
        type: String,
        default: ''
      },
      repo: { // 仓库名称
        type: String,
        default: ''
      },
      branch: { // 分支名称
        type: String,
        default: 'main'
      },
      directory: { // 存储目录
        type: String,
        default: 'uploads'
      },
      timeout: { // 超时时间
        type: Number,
        default: 30
      },
      retries: { // 重试次数
        type: Number,
        default: 3
      },
      retryAfter: { // 重试间隔时间
        type: Number,
        default: 5
      },
      customDomain: { // 是否自定义域名
        type: Boolean,
        default: false
      },
      isGithubPages: { // 是否Github Pages
        type: Boolean,
        default: false
      },
      githubPages: { // Github Pages
        type: String,
        default: ''
      },
      domain: { // 访问域名
        type: String,
        default: ''
      }
    }
  },
  // 本地代理服务（telegram 上传默认出口）
  proxy: {
    enabled: {
      type: Boolean,
      default: true
    },
    // 本地代理地址，compose 部署下为 http://proxy:7890
    localAddress: {
      type: String,
      default: 'http://proxy:7890'
    },
    // 上游订阅地址
    subscribeUrl: {
      type: String,
      default: ''
    },
    // 代理不可用时 telegram 直连回退
    fallbackDirect: {
      type: Boolean,
      default: false
    },
    lastReloadAt: {
      type: Date,
      default: null
    },
    lastTestResult: {
      type: mongoose.Schema.Types.Mixed,
      default: null
    }
  },
  // 短视频链接解析服务
  parse: {
    baseUrl: {
      type: String,
      default: ''
    },
    username: {
      type: String,
      default: ''
    },
    password: {
      type: String,
      default: ''
    },
    maxVideoSizeMb: {
      type: Number,
      default: 500
    },
    // 按链接域名匹配的解析规则（按顺序尝试，全部失败才报错）
    rules: {
      type: [{
        id: String,
        name: String,
        pattern: String,
        type: { type: String, enum: ['ichq', 'jxapi'], default: 'ichq' },
        endpoint: String,
        username: { type: String, default: '' },
        password: { type: String, default: '' },
        enabled: { type: Boolean, default: true }
      }],
      default: []
    }
  },
  // 鉴黄配置
  ai: {
    enabled: {
      type: Boolean,
      default: false
    },
    // 是否开启自动拉黑
    autoBlack: {
      type: Boolean,
      default: false
    },
    // 审核动作
    action: {
      type: String,
      // 标记为不健康或者直接删除
      enum: ['reject', 'mark'],
      default: 'reject'
    },
    // 审核类型
    type: {
      type: String,
      enum: ['tencent', 'aliyun', 'nsfwjs', 'moderatecontent'],
      default: 'tencent'
    },
    // 腾讯云
    tencent: {
      secretId: {
        type: String,
        default: ''
      },
      secretKey: {
        type: String,
        default: ''
      },
      region: {
        type: String,
        default: 'ap-guangzhou'
      },
      endpoint: {
        type: String,
        default: 'ims.tencentcloudapi.com'
      },
      bizType: {
        type: String,
        default: ''
      }
    },
    // 阿里云
    aliyun: {
      accessKeyId: {
        type: String,
        default: ''
      },
      accessKeySecret: {
        type: String,
        default: ''
      },
      region: {
        type: String,
        default: ''
      },
      // 检测 Service
      service: {
        type: String,
        default: 'baselineCheck'
      },
      // 阈值
      threshold: {
        type: Number,
        default: 50
      }
    },
    // NsfwJs
    nsfwjs: {
      // 接口地址
      apiUrl: {
        type: String,
        default: ''
      },
      // 阈值
      threshold: {
        type: Number,
        default: 60
      }
    }
  },
  smtp: {
    // 发件人邮箱地址
    from: {
      type: String,
      default: ''
    },
    // 发件人名称
    fromName: {
      type: String,
      default: ''
    },
    // SMTP 服务器地址
    host: {
      type: String,
      default: ''
    },
    // SMTP 服务器端口
    port: {
      type: Number,
      default: 465
    },
    // SMTP 加密方式 (none, ssl, tls)
    secure: {
      type: String,
      enum: ['none', 'ssl', 'tls'],
      default: 'ssl'
    },
    // SMTP 用户名
    username: {
      type: String,
      default: ''
    },
    // SMTP 密码
    password: {
      type: String,
      default: ''
    },
    // 是否启用
    enabled: {
      type: Boolean,
      default: false
    },
    // 邮件模板：按类型各一套 { subject, body }，支持变量 {code} {siteTitle} {link} {date}
    templates: {
      type: {
        register: {
          subject: { type: String, default: '' },
          body: { type: String, default: '' }
        },
        reset: {
          subject: { type: String, default: '' },
          body: { type: String, default: '' }
        },
        changeEmail: {
          subject: { type: String, default: '' },
          body: { type: String, default: '' }
        },
        albumNotify: {
          subject: { type: String, default: '' },
          body: { type: String, default: '' }
        },
        test: {
          subject: { type: String, default: '' },
          body: { type: String, default: '' }
        }
      },
      default: () => ({})
    }
  },
  // 通知配置
  notify: {
    // 审核提醒邮件收件人（逗号分隔）；为空时回退为所有管理员邮箱
    reviewEmails: {
      type: String,
      default: ''
    }
  },
  // 社会化配置
  oauth: {
    enabled: {
      type: Boolean,
      default: false
    },
    github: {
      enabled: {
        type: Boolean,
        default: false
      },
      clientId: {
        type: String,
        default: ''
      },
      clientSecret: {
        type: String,
        default: ''
      },
      callbackUrl: {
        type: String,
        default: '/oauth/github/callback'
      }
    },
    google: {
      enabled: {
        type: Boolean,
        default: false
      },
      clientId: {
        type: String,
        default: ''
      },
      clientSecret: {
        type: String,
        default: ''
      },
      callbackUrl: {
        type: String,
        default: '/oauth/google/callback'
      }
    },
    linuxdo: {
      enabled: {
        type: Boolean,
        default: false
      },
      clientId: {
        type: String,
        default: ''
      },
      clientSecret: {
        type: String,
        default: ''
      },
      callbackUrl: {
        type: String,
        default: '/oauth/linuxdo/callback'
      }
    }
  },
  notion: {
    enabled: { type: Boolean, default: false },
    token: { type: String, default: '' },
    databaseId: { type: String, default: '' },
    lastCheckAt: { type: Date, default: null },
    lastCheckOk: { type: Boolean, default: null },
    lastCheckError: { type: String, default: '' }
  },
  // Google 相册接入：网页抓取与图片下载的登录态
  googlePhotos: {
    enabled: { type: Boolean, default: false },
    // cookie：粘贴浏览器导出的 Cookie；password：无头浏览器账密登录（Cookie 不可用时的兜底）
    mode: { type: String, enum: ['cookie', 'password'], default: 'cookie' },
    email: { type: String, default: '' },
    // encryptSecret 加密存储
    password: { type: String, default: '' },
    // encryptSecret 加密存储，Netscape cookies.txt 或 JSON 数组
    cookieText: { type: String, default: '' },
    cookieAt: { type: Date, default: null },
    // ok / invalid / challenge / login_failed
    status: { type: String, default: '' },
    lastError: { type: String, default: '' },
    lastLoginAt: { type: Date, default: null }
  }
}, { timestamps: true })

// 确保至少有一个配置文档，并迁移旧单存储配置（SOURCE_TYPES 不含已下线的 notion，遗留顶层类型一并迁移为 local）
// 可新建的存储源类型白名单（不含已下线的 notion）
export const SOURCE_TYPES = ['local', 'oss', 'cos', 'r2', 's3', 'qiniu', 'upyun', 'sftp', 'ftp', 'webdav', 'telegram', 'github']

configSchema.statics.initialize = async function () {
  let config = await this.findOne()
  if (!config) {
    config = await this.create({})
  }
  if (config.storage.type === 'notion') {
    config.storage.type = 'local'
  }
  const sources = config.storage.sources || []
  if (sources.length === 0) {
    // 旧单存储配置迁移为一条默认存储源
    const legacyType = SOURCE_TYPES.includes(config.storage.type) ? config.storage.type : 'local'
    const sourceId = `src_${Date.now().toString(36)}${Math.random().toString(36).slice(2, 8)}`
    const source = { id: sourceId, name: '默认存储', type: legacyType, enabled: true }
    const legacyConfig = config.storage[legacyType]
    if (legacyConfig && typeof legacyConfig === 'object') {
      source[legacyType] = typeof legacyConfig.toObject === 'function'
        ? legacyConfig.toObject()
        : { ...legacyConfig }
    }
    config.storage.sources.push(source)
    config.storage.defaultSourceId = sourceId
    await config.save()
  } else if (!config.storage.defaultSourceId) {
    const firstEnabled = sources.find(s => s.enabled) || sources[0]
    config.storage.defaultSourceId = firstEnabled.id
    await config.save()
  }
  // 存量配置：确保 registration 字段持久化（由旧 site.register / site.inviteCodeRequired 迁移而来）
  // 注意：mongoose hydration 会把 schema 默认值填充进内存文档，直接读 config.registration 恒为对象，
  // 因此必须查原始集合判断字段是否真实存在
  const rawRegistration = await this.collection.findOne({}, { projection: { registration: 1 } })
  if (!rawRegistration?.registration) {
    config.registration = {
      enabled: config.site?.register !== false,
      mode: config.site?.inviteCodeRequired ? 'invite_code' : 'verify_code'
    }
    config.markModified('registration')
    await config.save()
  }
  // 存量配置的允许格式去重追加视频格式
  const formats = config.upload?.allowedFormats || []
  let uploadChanged = false
  for (const fmt of ['mp4', 'mov', 'webm', 'avi', 'mkv', 'm4v']) {
    if (!formats.includes(fmt)) {
      formats.push(fmt)
      uploadChanged = true
    }
  }
  if (uploadChanged) {
    config.upload.allowedFormats = formats
  }
  // 视频格式已启用而上限仍是默认 5MB 时提升至 45MB（nginx 50m 内），管理员仍可自行调整
  if (formats.includes('mp4') && config.upload?.maxSize <= 5) {
    config.upload.maxSize = 45
    uploadChanged = true
  }
  if (uploadChanged) {
    await config.save()
  }
  return config
}

const Config = mongoose.model('Config', configSchema)

export { Config } 