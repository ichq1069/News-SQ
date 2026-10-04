import OSS from 'ali-oss'
import COS from 'cos-nodejs-sdk-v5'
import qiniu from 'qiniu'
import { S3Client, HeadBucketCommand } from '@aws-sdk/client-s3'
import upyun from 'upyun'
import SftpClient from 'ssh2-sftp-client'
import * as ftp from 'basic-ftp'
import { createClient } from 'webdav'
import TelegramBot from 'node-telegram-bot-api'
import { Octokit } from '@octokit/rest'
import fs from 'fs/promises'
import path from 'path'
import os from 'os'
import { Readable } from 'stream'
import { resolveTelegramProxy } from './storage.js'

const TEST_TIMEOUT = 15000

const withTimeout = async (promise, label) => {
  let timer
  const timeout = new Promise((_, reject) => {
    timer = setTimeout(() => reject(new Error(`${label} 连接测试超时（${TEST_TIMEOUT / 1000}秒）`)), TEST_TIMEOUT)
    timer.unref?.()
  })
  try {
    return await Promise.race([promise, timeout])
  } finally {
    clearTimeout(timer)
  }
}

const errMessage = (error, fallback) => {
  const msg = error?.message || String(error) || fallback
  return msg.length > 300 ? `${msg.slice(0, 300)}...` : msg
}

// 本地存储：在目标目录写入并读回测试文件后删除
const testLocal = async (cfg) => {
  const uploadPath = 'uploads' + (cfg.path ?? '/')
  const dir = path.join(process.cwd(), uploadPath)
  await fs.mkdir(dir, { recursive: true })
  const file = path.join(dir, `stb-test-${Date.now()}.txt`)
  const content = `stb-test-${Date.now()}`
  await fs.writeFile(file, content)
  const readBack = await fs.readFile(file, 'utf8')
  await fs.unlink(file)
  if (readBack !== content) {
    throw new Error('测试文件读回内容不一致')
  }
  return `本地目录可读写（${dir}）`
}

const testOss = async (cfg) => {
  const client = new OSS({
    accessKeyId: cfg.accessKeyId,
    accessKeySecret: cfg.accessKeySecret,
    bucket: cfg.bucket,
    region: cfg.region,
    endpoint: cfg.endpoint,
    internal: cfg.internal,
    isCname: cfg.isCname,
    authorizationV4: true
  })
  await client.getBucketInfo()
  return `Bucket「${cfg.bucket}」连通，凭证有效`
}

const testCos = async (cfg) => {
  const cos = new COS({ SecretId: cfg.secretId, SecretKey: cfg.secretKey })
  await new Promise((resolve, reject) => {
    cos.headBucket({ Bucket: cfg.bucket, Region: cfg.region }, (err, data) => {
      if (err) reject(new Error(err.message || err.code || 'COS 连接失败'))
      else resolve(data)
    })
  })
  return `Bucket「${cfg.bucket}」连通，凭证有效`
}

const testS3 = async (cfg) => {
  const client = new S3Client({
    region: cfg.region,
    credentials: { accessKeyId: cfg.accessKeyId, secretAccessKey: cfg.secretAccessKey },
    ...(cfg.endpoint && { endpoint: cfg.endpoint })
  })
  try {
    await client.send(new HeadBucketCommand({ Bucket: cfg.bucket }))
  } catch (error) {
    const status = error?.$metadata?.httpStatusCode
    throw new Error(`S3 检查失败：${error?.message || error?.name || '未知错误'}${status ? `（HTTP ${status}）` : ''}`)
  }
  return `Bucket「${cfg.bucket}」连通，凭证有效`
}

const testR2 = async (cfg) => {
  const client = new S3Client({
    region: 'auto',
    endpoint: `https://${cfg.accountId}.r2.cloudflarestorage.com`,
    credentials: { accessKeyId: cfg.accessKeyId, secretAccessKey: cfg.secretAccessKey }
  })
  try {
    await client.send(new HeadBucketCommand({ Bucket: cfg.bucket }))
  } catch (error) {
    throw new Error(`R2 检查失败：${error?.message || error?.name || '未知错误'}`)
  }
  return `Bucket「${cfg.bucket}」连通，凭证有效`
}

const withTempFile = async (fn) => {
  const file = path.join(os.tmpdir(), `stb-storage-test-${Date.now()}.txt`)
  await fs.writeFile(file, 'stb-storage-test')
  try {
    return await fn(file)
  } finally {
    await fs.unlink(file).catch(() => {})
  }
}

const sleep = (ms) => new Promise(resolve => setTimeout(resolve, ms))

const testQiniu = async (cfg) => {
  const mac = new qiniu.auth.digest.Mac(cfg.accessKey, cfg.secretKey)
  const conf = new qiniu.conf.Config()
  const key = `stb-test-${Date.now()}.txt`
  // qiniu SDK 内部 region 查询会产生游离的 rejection，临时挂监听兜底，避免打崩进程
  let testRunning = true
  let failTest = () => {}
  const strayRejection = new Promise((_, reject) => {
    failTest = (reason) => {
      if (testRunning) reject(new Error(`七牛云访问失败：${errMessage(reason, '未知错误')}`))
    }
  })
  process.on('unhandledRejection', failTest)
  try {
    await Promise.race([
      withTempFile(async (file) => {
        const putPolicy = new qiniu.rs.PutPolicy({ scope: cfg.bucket })
        const token = putPolicy.uploadToken(mac)
        const formUploader = new qiniu.form_up.FormUploader(conf)
        const putExtra = new qiniu.form_up.PutExtra()
        await new Promise((resolve, reject) => {
          formUploader.putFile(token, key, file, putExtra, (err, body, info) => {
            if (err) return reject(new Error(err.message || '七牛上传失败'))
            if (info.statusCode < 200 || info.statusCode >= 300) {
              return reject(new Error(body?.error || `七牛上传 HTTP ${info.statusCode}`))
            }
            resolve(info)
          })
        })
      }),
      strayRejection
    ])
    testRunning = false
    const bucketManager = new qiniu.rs.BucketManager(mac, conf)
    await new Promise((resolve, reject) => {
      bucketManager.delete(cfg.bucket, key, (err) => {
        if (err) reject(new Error(err.message || '七牛清理测试文件失败'))
        else resolve()
      })
    })
    return `Bucket「${cfg.bucket}」读写正常`
  } catch (error) {
    testRunning = false
    throw error
  } finally {
    // 宽限窗口内吞掉 SDK 迟到的游离 rejection
    await sleep(1500)
    process.removeListener('unhandledRejection', failTest)
  }
}

const testUpyun = async (cfg) => {
  const service = new upyun.Service(cfg.service, cfg.operator, cfg.password)
  const client = new upyun.Client(service)
  const key = `${cfg.directory || ''}/stb-test-${Date.now()}.txt`
  const ok = await client.putFile(key, Readable.from(Buffer.from('stb-storage-test')))
  if (!ok) throw new Error('又拍云写入失败，请检查服务名、操作员与密码')
  await client.deleteFile(key)
  return `服务「${cfg.service}」读写正常`
}

const testSftp = async (cfg) => {
  const sftp = new SftpClient()
  const connectConfig = {
    host: cfg.host,
    port: cfg.port || 22,
    username: cfg.username,
    connectTimeout: (cfg.connectTimeout || 10) * 1000,
    retries: cfg.retries || 4,
    hostFingerprint: cfg.hostFingerprint
  }
  if (cfg.useSSH) {
    connectConfig.privateKey = cfg.privateKey
    connectConfig.passphrase = cfg.passphrase
  } else {
    connectConfig.password = cfg.password
  }
  const key = `${cfg.directory || '.'}/stb-test-${Date.now()}.txt`
  try {
    await sftp.connect(connectConfig)
    try {
      await sftp.mkdir(cfg.directory || '.', true)
    } catch (err) {
      if (err.code !== 'EEXIST') throw err
    }
    await sftp.put(Readable.from(Buffer.from('stb-storage-test')), key)
    await sftp.delete(key)
  } finally {
    await sftp.end().catch(() => {})
  }
  return `主机 ${cfg.host} 登录成功，目录可读写`
}

const testFtp = async (cfg) => {
  const client = new ftp.Client()
  try {
    await client.access({
      host: cfg.host,
      port: cfg.port,
      user: cfg.username,
      password: cfg.password,
      secure: cfg.secure,
      timeout: (cfg.connectTimeout || 10) * 1000,
      passvTimeout: (cfg.connectTimeout || 10) * 1000,
      keepalive: (cfg.connectTimeout || 10) * 1000
    })
    await client.ensureDir(cfg.directory || '.')
    const key = `stb-test-${Date.now()}.txt`
    await client.uploadFrom(Readable.from(Buffer.from('stb-storage-test')), key)
    await client.remove(key)
  } finally {
    client.close()
  }
  return `主机 ${cfg.host} 登录成功，目录可读写`
}

const testWebdav = async (cfg) => {
  const client = createClient(cfg.url, { username: cfg.username, password: cfg.password, authType: cfg.authType })
  const key = `${cfg.directory || ''}/stb-test-${Date.now()}.txt`
  if (cfg.directory) {
    try {
      await client.createDirectory(cfg.directory)
    } catch {
      // 目录已存在时忽略
    }
  }
  await client.putFileContents(key, 'stb-storage-test')
  const exists = await client.exists(key)
  if (!exists) throw new Error('WebDAV 写入后校验失败')
  await client.deleteFile(key)
  return `WebDAV ${cfg.url} 读写正常`
}

const testTelegram = async (cfg) => {
  const { proxy } = await resolveTelegramProxy(cfg.proxy)
  if (proxy && !/^https?:\/\//i.test(proxy)) {
    const err = new Error('代理仅支持 http:// 或 https:// 格式，本地代理示例：http://127.0.0.1:7890')
    err.statusCode = 400
    throw err
  }
  const bot = new TelegramBot(cfg.botToken, {
    baseApiUrl: cfg.baseApiUrl || undefined,
    request: {
      timeout: (cfg.timeout || 30) * 1000,
      proxy,
      agentOptions: { keepAlive: true }
    }
  })
  const me = await bot.getMe()
  if (cfg.chatId) {
    await bot.getChat(cfg.chatId)
  }
  const viaProxy = proxy ? `，经代理 ${proxy}` : ''
  return `Bot @${me.username} 有效${cfg.chatId ? '，chatId 可访问' : ''}${viaProxy}`
}

const testGithub = async (cfg) => {
  const octokit = new Octokit({
    auth: cfg.token,
    request: { timeout: (cfg.timeout || 30) * 1000 }
  })
  const { data: repo } = await octokit.repos.get({ owner: cfg.owner, repo: cfg.repo })
  const branch = cfg.branch || repo.default_branch
  await octokit.repos.getBranch({ owner: cfg.owner, repo: cfg.repo, branch })
  return `仓库 ${cfg.owner}/${cfg.repo} 可访问，分支 ${branch} 存在`
}

const TESTERS = {
  local: testLocal,
  oss: testOss,
  cos: testCos,
  s3: testS3,
  r2: testR2,
  qiniu: testQiniu,
  upyun: testUpyun,
  sftp: testSftp,
  ftp: testFtp,
  webdav: testWebdav,
  telegram: testTelegram,
  github: testGithub
}

// 连接测试：对未保存的存储源配置执行轻量读写/探测，返回可读结果
export const testStorageSource = async (source) => {
  const tester = TESTERS[source?.type]
  if (!tester) {
    throw new Error(`暂不支持测试存储类型：${source?.type}`)
  }
  const cfg = source[source.type]
  if (!cfg || typeof cfg !== 'object') {
    throw new Error(`缺少 ${source.type} 的配置信息`)
  }
  try {
    return await withTimeout(tester(cfg), source.type)
  } catch (error) {
    const err = new Error(errMessage(error, `${source.type} 连接测试失败`))
    if (error.statusCode) err.statusCode = error.statusCode
    throw err
  }
}
