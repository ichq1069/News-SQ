const fs = require('fs')
const path = require('path')

const root = path.join(__dirname, '..')
const src = path.join(root, 'node_modules', '@vant', 'weapp', 'dist')
const dest = path.join(root, 'miniprogram_npm', '@vant', 'weapp')

const components = [
  'button',
  'cell',
  'cell-group',
  'dialog',
  'empty',
  'field',
  'goods-action',
  'goods-action-button',
  'grid',
  'grid-item',
  'icon',
  'info',
  'loading',
  'overlay',
  'popup',
  'search',
  'tag',
  'transition'
]
const shared = ['common', 'definitions', 'mixins', 'wxs']

const copyDir = (from, to) => {
  fs.mkdirSync(to, { recursive: true })
  for (const entry of fs.readdirSync(from, { withFileTypes: true })) {
    const source = path.join(from, entry.name)
    const target = path.join(to, entry.name)
    if (entry.isDirectory()) {
      copyDir(source, target)
    } else if (/\.(js|json|wxml|wxss|wxs)$/.test(entry.name)) {
      fs.copyFileSync(source, target)
    }
  }
}

fs.rmSync(dest, { recursive: true, force: true })
for (const name of shared.concat(components)) {
  copyDir(path.join(src, name), path.join(dest, name))
}
fs.writeFileSync(
  path.join(dest, 'package.json'),
  JSON.stringify({ name: '@vant/weapp', version: require('@vant/weapp/package.json').version }, null, 2)
)
console.log('vant components ready at', path.relative(root, dest))
