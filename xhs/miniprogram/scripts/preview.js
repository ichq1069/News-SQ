const path = require('path')
const ci = require('miniprogram-ci')

const appid = process.env.MINI_APPID
const privateKeyPath = process.env.MINI_PRIVATE_KEY_PATH
const version = process.env.MINI_VERSION || require('../package.json').version
const output = process.env.MINI_PREVIEW_PATH || path.join(__dirname, '..', 'preview.jpg')

if (!appid || !privateKeyPath) {
  console.error('缺少环境变量 MINI_APPID 或 MINI_PRIVATE_KEY_PATH')
  process.exit(1)
}

const project = new ci.Project({
  appid,
  type: 'miniProgram',
  projectPath: path.join(__dirname, '..'),
  privateKeyPath,
  ignores: [
    'node_modules/**/*',
    'scripts/**/*',
    'package.json',
    'package-lock.json',
    'README.md',
    'project.private.config.json',
    'preview*.jpg',
    'preview*.png'
  ]
})

ci.preview({
  project,
  desc: process.env.MINI_DESC || `cli ${version}`,
  setting: {
    es6: true,
    minify: true,
    autoPrefixWxss: true
  },
  qrcodeFormat: 'image',
  qrcodeOutputDest: output,
  robot: Number(process.env.MINI_ROBOT || 1),
  onProgressUpdate: () => {}
})
  .then(() => {
    console.log('二维码已生成', output)
  })
  .catch((error) => {
    console.error('生成失败', error)
    process.exit(1)
  })
