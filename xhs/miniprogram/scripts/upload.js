const path = require('path')
const ci = require('miniprogram-ci')

const appid = process.env.MINI_APPID
const privateKeyPath = process.env.MINI_PRIVATE_KEY_PATH
const version = process.env.MINI_VERSION || require('../package.json').version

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
    'miniprogram_npm/**/*',
    'scripts/**/*',
    'package.json',
    'package-lock.json',
    'README.md',
    'project.private.config.json',
    'preview*.jpg',
    'preview*.png'
  ]
})

ci.upload({
  project,
  version,
  desc: process.env.MINI_DESC || `cli ${version}`,
  setting: {
    es6: true,
    minify: true,
    autoPrefixWxss: true
  },
  robot: Number(process.env.MINI_ROBOT || 1),
  onProgressUpdate: (task) => console.log(task)
})
  .then((result) => {
    console.log('上传完成', JSON.stringify(result.subPackageInfo || []))
  })
  .catch((error) => {
    console.error('上传失败', error)
    process.exit(1)
  })
