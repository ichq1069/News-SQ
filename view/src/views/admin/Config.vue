<template>
  <div class="config-container">
    <a-spin :spinning="loading">
      <a-form :model="formState" layout="vertical" @finish="handleSubmit">
        <a-collapse v-model:activeKey="activeKey" accordion :bordered="false" style="background: #f0f2f5">
          <a-collapse-panel key="1" header="站点设置">
            <a-form-item required label="网站标题">
              <a-input v-model:value="formState.site.title" />
            </a-form-item>
            <a-form-item required label="网站URL">
              <a-input v-model:value="formState.site.url" />
            </a-form-item>
            <a-form-item label="是否开启验证码">
              <a-switch v-model:checked="formState.site.captcha" checked-children="启用" un-checked-children="禁用" />
            </a-form-item>
            <a-form-item label="是否开启API接口文档页面">
              <a-switch v-model:checked="formState.site.api" checked-children="启用" un-checked-children="禁用" />
            </a-form-item>
            <a-form-item label="是否开启图片广场页面">
              <a-switch v-model:checked="formState.site.gallery" checked-children="启用" un-checked-children="禁用" />
            </a-form-item>
            <a-form-item label="是否游客上传">
              <a-switch v-model:checked="formState.site.anonymousUpload" checked-children="启用" un-checked-children="禁用" />
            </a-form-item>
            <a-form-item label="是否开启注册">
              <a-switch v-model:checked="formState.site.register" checked-children="启用" un-checked-children="禁用" />
            </a-form-item>
            <a-form-item label="是否开启邀请码注册" v-if="formState.site.register">
              <a-switch v-model:checked="formState.site.inviteCodeRequired" checked-children="启用" un-checked-children="禁用" />
            </a-form-item>
          </a-collapse-panel>
          <a-collapse-panel key="2" header="SMTP设置">
            <template v-if="formState.site.register">
              <a-form-item label="是否开启邮箱验证">
                <a-switch v-model:checked="formState.smtp.enabled" checked-children="启用" un-checked-children="禁用" />
              </a-form-item>
              <template v-if="formState.smtp.enabled">
                <a-form-item required label="发件人邮箱地址">
                  <a-input v-model:value="formState.smtp.from" placeholder="输入发件人邮箱地址" />
                </a-form-item>
                <a-form-item required label="发件人名称">
                  <a-input v-model:value="formState.smtp.fromName" placeholder="输入发件人名称" />
                </a-form-item>
                <a-form-item required label="SMTP 服务器地址">
                  <a-input v-model:value="formState.smtp.host" placeholder="输入 SMTP 服务器地址，例如：smtp.qiye.aliyun.com" />
                </a-form-item>
                <a-form-item required label="SMTP 服务器端口">
                  <a-input v-model:value="formState.smtp.port" placeholder="输入 SMTP 服务器端口，例如：465" />
                </a-form-item>
                <a-form-item required label="SMTP 加密方式">
                  <a-select v-model:value="formState.smtp.secure">
                    <a-select-option value="none">无</a-select-option>
                    <a-select-option value="ssl">SSL</a-select-option>
                    <a-select-option value="tls">TLS</a-select-option>
                  </a-select>
                </a-form-item>
                <a-form-item required label="SMTP 用户名">
                  <a-input v-model:value="formState.smtp.username" placeholder="输入 SMTP 用户名" />
                </a-form-item>
                <a-form-item required label="SMTP 密码">
                  <a-input-password v-model:value="formState.smtp.password" placeholder="输入 SMTP 密码" />
                </a-form-item>
              </template>
            </template>
          </a-collapse-panel>
          <a-collapse-panel key="3" header="水印设置">
            <a-form-item>
              <a-switch v-model:checked="formState.watermark.enabled" checked-children="启用" un-checked-children="禁用" />
            </a-form-item>
            <template v-if="formState.watermark.enabled">
              <a-form-item label="水印类型">
                <a-radio-group v-model:value="formState.watermark.type">
                  <a-radio value="text">文字水印</a-radio>
                  <a-radio value="image">图片水印</a-radio>
                </a-radio-group>
              </a-form-item>
              <template v-if="formState.watermark.type === 'text'">
                <a-form-item label="水印文字">
                  <a-input v-model:value="formState.watermark.text.content" />
                </a-form-item>
                <a-form-item label="字体大小">
                  <a-input-number v-model:value="formState.watermark.text.fontSize" :min="12" :max="72" />
                </a-form-item>
                <a-form-item label="字体颜色">
                  <a-input v-model:value="formState.watermark.text.color" type="color" />
                </a-form-item>
              </template>
              <template v-else>
                <a-form-item label="上传水印">
                  <a-upload v-model:fileList="watermarkFileList" :beforeUpload="handleWatermarkUpload" :showUploadList="false">
                    <a-button>选择水印图片</a-button>
                  </a-upload>
                </a-form-item>
                <a-form-item label="水印管理">
                  <a-button>删除水印图片</a-button>
                </a-form-item>
                <a-form-item label="水印图片" v-if="formState.watermark.image.path">
                  <a-image :src="resolveImageUrl(userStore.config.site.url, formState.watermark.image.path)" />
                </a-form-item>
                <a-form-item label="水印图片URL" v-if="formState.watermark.image.path">
                  <a-textarea v-model:value="formState.watermark.image.path" auto-size disabled />
                </a-form-item>
                <a-form-item label="透明度">
                  <a-slider v-model:value="formState.watermark.image.opacity" :min="0" :max="1" :step="0.1" />
                </a-form-item>
              </template>
              <a-form-item label="水印位置">
                <a-select v-model:value="formState.watermark[formState.watermark.type].position">
                  <a-select-option value="top-left">左上</a-select-option>
                  <a-select-option value="top-right">右上</a-select-option>
                  <a-select-option value="bottom-left">左下</a-select-option>
                  <a-select-option value="bottom-right">右下</a-select-option>
                  <a-select-option value="center">居中</a-select-option>
                </a-select>
              </a-form-item>
            </template>
          </a-collapse-panel>
          <a-collapse-panel key="4" header="存储设置">
            <a-form-item label="存储源">
              <a-space wrap>
                <a-select v-model:value="activeSourceId" style="min-width: 240px">
                  <a-select-option v-for="s in formState.storage.sources" :key="s.id" :value="s.id">
                    {{ s.name }}（{{ storageTypeLabel(s.type) }}{{ s.enabled ? '' : '，已停用' }}）
                  </a-select-option>
                </a-select>
                <a-button @click="addStorageSource">新增存储源</a-button>
                <a-button danger :disabled="formState.storage.sources.length <= 1" @click="removeStorageSource">删除当前存储源</a-button>
              </a-space>
              <p>存储源仅管理员配置，与权限设置相互独立。上传时按用户所属存储组选择存储源，游客与未分组用户使用默认存储源。</p>
            </a-form-item>
            <a-form-item required label="存储源名称">
              <a-input v-if="activeSource" v-model:value="activeSource.name" placeholder="输入存储源名称" />
            </a-form-item>
            <a-form-item label="存储类型">
              <a-select v-if="activeSource" v-model:value="activeSource.type" @change="ensureActiveSourceCfg">
                <a-select-option v-for="(item, index) in imageStoreArray" :value="item.value" :key="index">{{ item.label
                }}</a-select-option>
              </a-select>
            </a-form-item>
            <a-form-item label="启用状态">
              <a-switch v-if="activeSource" v-model:checked="activeSource.enabled" checked-children="启用" un-checked-children="停用" />
            </a-form-item>
            <a-form-item label="默认存储源">
              <a-radio-group :value="formState.storage.defaultSourceId" @change="handleDefaultSourceChange">
                <a-radio v-for="s in formState.storage.sources" :key="s.id" :value="s.id" :disabled="!s.enabled">{{ s.name }}</a-radio>
              </a-radio-group>
              <p>站点默认存储源，游客、未分组用户以及存储组源失效时使用。选中即切换生效，无需保存。</p>
            </a-form-item>
            <template v-if="activeSource">
            <template v-if="activeSource.type === 'local'">
              <a-form-item required label="储存目录">
                <a-input v-model:value="activeSource.local.path" placeholder="输入储存目录" />
              </a-form-item>
            </template>
            <template v-if="activeSource.type === 'oss'">
              <a-form-item required label="AccessKey ID">
                <a-input v-model:value="activeSource.oss.accessKeyId" placeholder="输入 AccessKeyId" />
              </a-form-item>
              <a-form-item required label="AccessKey Secret">
                <a-input-password v-model:value="activeSource.oss.accessKeySecret" placeholder="输入 AccessKeySecret" />
              </a-form-item>
              <a-form-item required label="OSS Bucket">
                <a-input v-model:value="activeSource.oss.bucket" />
              </a-form-item>
              <a-form-item label="储存目录">
                <a-input v-model:value="activeSource.oss.path" placeholder="输入储存目录" />
              </a-form-item>
              <a-form-item label="OSS Region">
                <a-input v-model:value="activeSource.oss.region" placeholder="输入 Region，例如：cn-shanghai" />
              </a-form-item>
              <a-form-item required label="外网 Endpoint">
                <a-input v-model:value="activeSource.oss.endpoint" placeholder="输入 Endpoint，例如：oss-cn-shanghai.aliyuncs.com" />
              </a-form-item>
              <a-form-item label="内网 Endpoint">
                <a-input v-model:value="activeSource.oss.internal" placeholder="输入内网 Endpoint，内网上传地址，填写即启用，例如：oss-cn-shanghai-internal.aliyuncs.com" />
              </a-form-item>
              <a-form-item label="Is Cname">
                <a-switch v-model:checked="activeSource.oss.isCname" checked-children="是" un-checked-children="否" />
                <p>若 Endpoint 为自定义域名，请打开此项。</p>
              </a-form-item>
            </template>
            <template v-if="activeSource.type === 'cos'">
              <a-form-item required label="Secret Id">
                <a-input v-model:value="activeSource.cos.secretId" placeholder="输入 Secret Id" />
              </a-form-item>
              <a-form-item required label="Secret Key">
                <a-input-password v-model:value="activeSource.cos.secretKey" placeholder="输入 Secret Key" />
              </a-form-item>
              <a-form-item required label="Bucket">
                <a-input v-model:value="activeSource.cos.bucket" placeholder="输入 Bucket" />
              </a-form-item>
              <a-form-item required label="Region">
                <a-input v-model:value="activeSource.cos.region" placeholder="输入 Region，例如：ap-guangzhou" />
              </a-form-item>
              <a-form-item required label="储存目录">
                <a-input v-model:value="activeSource.cos.filePath" placeholder="输入储存目录" />
              </a-form-item>
            </template>
            <template v-if="activeSource.type === 's3'">
              <a-form-item required label="储存目录">
                <a-input v-model:value="activeSource.s3.directory" placeholder="输入储存目录" />
              </a-form-item>
              <a-form-item required label="Endpoint">
                <a-input v-model:value="activeSource.s3.endpoint" placeholder="输入 Endpoint，例如：https://s3.amazonaws.com" />
              </a-form-item>
              <a-form-item required label="AccessKeyId">
                <a-input v-model:value="activeSource.s3.accessKeyId" placeholder="输入 AccessKeyId" />
              </a-form-item>
              <a-form-item required label="SecretAccessKey">
                <a-input-password v-model:value="activeSource.s3.secretAccessKey" placeholder="输入 SecretAccessKey" />
              </a-form-item>
              <a-form-item label="Region">
                <a-input v-model:value="activeSource.s3.region" placeholder="输入 Region，例如：us-east-1" />
              </a-form-item>
              <a-form-item label="Bucket">
                <a-input v-model:value="activeSource.s3.bucket" placeholder="输入 Bucket" />
              </a-form-item>
            </template>
            <template v-if="activeSource.type === 'r2'">
              <a-form-item required label="储存目录">
                <a-input v-model:value="activeSource.r2.directory" placeholder="输入储存目录" />
              </a-form-item>
              <a-form-item required label="AccountId">
                <a-input v-model:value="activeSource.r2.accountId" placeholder="输入 AccountId" />
              </a-form-item>
              <a-form-item required label="AccessKeyId">
                <a-input v-model:value="activeSource.r2.accessKeyId" placeholder="输入 AccessKeyId" />
              </a-form-item>
              <a-form-item required label="SecretAccessKey">
                <a-input-password v-model:value="activeSource.r2.secretAccessKey" placeholder="输入 SecretAccessKey" />
              </a-form-item>
              <a-form-item required label="公共URL">
                <a-input v-model:value="activeSource.r2.publicUrl" placeholder="输入 公共URL" />
              </a-form-item>
              <a-form-item required label="Bucket">
                <a-input v-model:value="activeSource.r2.bucket" placeholder="输入 Bucket" />
              </a-form-item>
            </template>
            <template v-if="activeSource.type === 'qiniu'">
              <a-form-item required label="Access Key">
                <a-input v-model:value="activeSource.qiniu.accessKey" placeholder="输入 Access Key" />
              </a-form-item>
              <a-form-item required label="Secret Key">
                <a-input-password v-model:value="activeSource.qiniu.secretKey" placeholder="输入 Secret Key" />
              </a-form-item>
              <a-form-item required label="Bucket">
                <a-input v-model:value="activeSource.qiniu.bucket" placeholder="输入 Bucket" />
              </a-form-item>
              <a-form-item required label="Bucket 域名">
                <a-input v-model:value="activeSource.qiniu.domain" placeholder="输入 Bucket 域名" />
              </a-form-item>
            </template>
            <template v-if="activeSource.type === 'upyun'">
              <a-form-item required label="又拍云服务名">
                <a-input v-model:value="activeSource.upyun.service" placeholder="输入服务名" />
              </a-form-item>
              <a-form-item required label="又拍云操作员">
                <a-input v-model:value="activeSource.upyun.operator" placeholder="输入操作员" />
              </a-form-item>
              <a-form-item required label="又拍云密码">
                <a-input-password v-model:value="activeSource.upyun.password" placeholder="输入密码" />
              </a-form-item>
              <a-form-item required label="存储目录">
                <a-input v-model:value="activeSource.upyun.directory" placeholder="输入储存目录" />
              </a-form-item>
              <a-form-item required label="访问域名">
                <a-input v-model:value="activeSource.upyun.domain" placeholder="输入访问域名, 例如: https://domain.com" />
              </a-form-item>
            </template>
            <template v-if="activeSource.type === 'sftp'">
              <a-form-item required label="主机地址" placeholder="输入主机地址">
                <a-input v-model:value="activeSource.sftp.host" />
              </a-form-item>
              <a-form-item required label="端口">
                <a-input v-model:value="activeSource.sftp.port" placeholder="输入端口，默认为 22" />
              </a-form-item>
              <a-form-item required label="用户名">
                <a-input v-model:value="activeSource.sftp.username" placeholder="输入用户名" />
              </a-form-item>
              <a-form-item required label="密码">
                <a-input-password v-model:value="activeSource.sftp.password" placeholder="输入密码" />
              </a-form-item>
              <a-form-item required label="储存目录">
                <a-input v-model:value="activeSource.sftp.directory" placeholder="输入储存目录" />
              </a-form-item>
              <a-form-item required label="连接超时时间">
                <a-input v-model:value="activeSource.sftp.connectTimeout" placeholder="输入连接超时时间，默认为 10 秒" />
              </a-form-item>
              <a-form-item required label="连接最大尝试次数">
                <a-input v-model:value="activeSource.sftp.retries" placeholder="输入连接最大尝试次数，默认为 4 次" />
              </a-form-item>
              <a-form-item required label="访问域名">
                <a-input v-model:value="activeSource.sftp.domain" placeholder="输入访问域名, 例如: https://domain.com" />
              </a-form-item>
              <a-form-item label="主机指纹">
                <a-input-password v-model:value="activeSource.sftp.hostFingerprint" placeholder="输入主机指纹" />
              </a-form-item>
              <a-form-item label="使用 SSH 代理">
                <a-switch v-model:checked="activeSource.sftp.useSSH" />
              </a-form-item>
              <template v-if="activeSource.sftp.useSSH">
                <a-form-item label="私钥">
                  <a-textarea v-model:value="activeSource.sftp.privateKey" placeholder="使用私钥连接请输入私钥" :auto-size="{ minRows: 2, maxRows: 5 }" />
                </a-form-item>
                <a-form-item label="私钥口令">
                  <a-input-password v-model:value="activeSource.sftp.passphrase" placeholder="使用私钥连接请输入私钥口令" />
                </a-form-item>
              </template>
            </template>
            <template v-if="activeSource.type === 'ftp'">
              <a-form-item required label="储存目录">
                <a-input v-model:value="activeSource.ftp.directory" placeholder="输入储存目录" />
              </a-form-item>
              <a-form-item required label="主机地址">
                <a-input v-model:value="activeSource.ftp.host" placeholder="输入主机地址" />
              </a-form-item>
              <a-form-item required label="用户名">
                <a-input v-model:value="activeSource.ftp.username" placeholder="输入用户名" />
              </a-form-item>
              <a-form-item required label="密码">
                <a-input-password v-model:value="activeSource.ftp.password" placeholder="输入密码" />
              </a-form-item>
              <a-form-item required label="端口">
                <a-input v-model:value="activeSource.ftp.port" placeholder="输入端口，默认为 21" />
              </a-form-item>
              <a-form-item required label="传输模式">
                <a-select v-model:value="activeSource.ftp.transferMode">
                  <a-select-option value="binary">FTP_BINARY</a-select-option>
                  <a-select-option value="ascii">FTP_ASCII</a-select-option>
                </a-select>
                <p>请选择传输模式，默认为 FTP_BINARY</p>
              </a-form-item>
              <a-form-item required label="连接超时时间">
                <a-input v-model:value="activeSource.ftp.connectTimeout" placeholder="输入连接超时时间，默认为 90 秒" />
              </a-form-item>
              <a-form-item required label="访问域名">
                <a-input v-model:value="activeSource.ftp.domain" placeholder="输入访问域名, 例如: https://domain.com" />
              </a-form-item>
              <a-form-item label="是否使用被动模式">
                <a-switch v-model:checked="activeSource.ftp.passive" />
              </a-form-item>
              <a-form-item label="是否使用 SSL 连接">
                <a-switch v-model:checked="activeSource.ftp.secure" />
              </a-form-item>
              <a-form-item label="是否忽略被动模式下的远程 IP 地址">
                <a-switch v-model:checked="activeSource.ftp.ignorePassiveIP" />
              </a-form-item>
              <a-form-item label="是否启用 Unix 时间戳">
                <a-switch v-model:checked="activeSource.ftp.useUnixTimestamp" />
              </a-form-item>
              <a-form-item label="是否启用 UTF-8 编码">
                <a-switch v-model:checked="activeSource.ftp.useUTF8" />
              </a-form-item>
              <a-form-item label="是否手动递归">
                <a-switch v-model:checked="activeSource.ftp.recursive" />
              </a-form-item>
            </template>
            <template v-if="activeSource.type === 'webdav'">
              <a-form-item label="储存目录">
                <a-input v-model:value="activeSource.webdav.directory" />
              </a-form-item>
              <a-form-item required label="连接地址">
                <a-input v-model:value="activeSource.webdav.url" placeholder="输入连接地址" />
              </a-form-item>
              <a-form-item required label="认证方式">
                <a-select v-model:value="activeSource.webdav.authType">
                  <a-select-option value="auto">Auto</a-select-option>
                  <a-select-option value="basic">Basic</a-select-option>
                  <a-select-option value="digest">Digest</a-select-option>
                  <a-select-option value="ntlm">Ntlm</a-select-option>
                </a-select>
                <p>请选择认证方式，默认 Auto</p>
              </a-form-item>
              <a-form-item required label="用户名">
                <a-input v-model:value="activeSource.webdav.username" placeholder="输入用户名" />
              </a-form-item>
              <a-form-item required label="密码">
                <a-input-password v-model:value="activeSource.webdav.password" placeholder="输入密码" />
              </a-form-item>
              <a-form-item required label="访问域名">
                <a-input v-model:value="activeSource.webdav.domain" placeholder="输入访问域名, 例如: https://domain.com" />
              </a-form-item>
            </template>
            <template v-if="activeSource.type === 'telegram'">
              <a-form-item required label="BotToken">
                <a-input-password v-model:value="activeSource.telegram.botToken" placeholder="输入 BotToken" />
              </a-form-item>
              <a-form-item required label="聊天ID">
                <a-input v-model:value="activeSource.telegram.chatId" placeholder="输入聊天ID" />
              </a-form-item>
              <a-form-item label="禁用轮询">
                <a-switch v-model:checked="activeSource.telegram.polling" />
              </a-form-item>
              <a-form-item label="连接超时时间">
                <a-input v-model:value="activeSource.telegram.timeout" placeholder="输入连接超时时间，默认为 30 秒" />
              </a-form-item>
              <a-form-item label="API 地址（可选）">
                <a-input v-model:value="activeSource.telegram.baseApiUrl" placeholder="默认官方 https://api.telegram.org，可填自建或反代地址" />
              </a-form-item>
              <a-form-item label="代理地址（可选）">
                <a-input v-model:value="activeSource.telegram.proxy" placeholder="本地代理示例：http://127.0.0.1:7890（仅支持 http/https，留空直连）" />
              </a-form-item>
              <a-form-item label="文件直链代理（可选）">
                <a-input v-model:value="activeSource.telegram.fileProxyUrl" placeholder="示例：https://tele-proxy.wo58.cn（自动拼 /zl/文件路径，留空用官方直链）" />
                <p class="proxy-hint">上传仍走 Telegram 原生接口，仅把返回给用户的图片直链改写到该代理，避免暴露 Bot Token</p>
              </a-form-item>
            </template>
            <template v-if="activeSource.type === 'github'">
              <a-form-item required label="GitHub 个人访问令牌">
                <a-input-password v-model:value="activeSource.github.token" placeholder="输入 GitHub 个人访问令牌" />
              </a-form-item>
              <a-form-item required label="仓库所有者">
                <a-input v-model:value="activeSource.github.owner" placeholder="输入仓库所有者" />
              </a-form-item>
              <a-form-item required label="仓库名称">
                <a-input v-model:value="activeSource.github.repo" placeholder="输入仓库名称" />
              </a-form-item>
              <a-form-item required label="分支名称">
                <a-input v-model:value="activeSource.github.branch" placeholder="输入分支名称" />
              </a-form-item>
              <a-form-item required label="存储目录">
                <a-input v-model:value="activeSource.github.directory" placeholder="输入存储目录" />
                <p>Github不允许文件路径以斜杠"/"开头</p>
              </a-form-item>
              <a-form-item required label="连接超时时间">
                <a-input v-model:value="activeSource.github.timeout" placeholder="输入连接超时时间，默认为 30 秒" />
              </a-form-item>
              <a-form-item required label="重试次数">
                <a-input v-model:value="activeSource.github.retries" placeholder="输入重试次数，默认为 3 次" />
              </a-form-item>
              <a-form-item required label="重试间隔时间">
                <a-input v-model:value="activeSource.github.retryAfter" placeholder="输入重试次数，默认为 5 秒" />
              </a-form-item>
              <a-form-item label="开启自定义域名">
                <a-switch v-model:checked="activeSource.github.customDomain" />
                <p>开启自定义域名后, 图片可访问状态以Github Pages build状态为准</p>
              </a-form-item>
              <a-form-item label="是否Github Pages" v-if="activeSource.github.customDomain">
                <a-switch v-model:checked="activeSource.github.isGithubPages" />
              </a-form-item>
              <a-form-item required label="自定义域名" v-if="activeSource.github.customDomain && !activeSource.github.isGithubPages">
                <a-input v-model:value="activeSource.github.domain" placeholder="输入自定义域名, 例如: https://domain.com" />
              </a-form-item>
              <a-form-item required label="Github Pages" v-if="activeSource.github.customDomain && activeSource.github.isGithubPages">
                <a-input v-model:value="activeSource.github.githubPages" placeholder="输入Github Pages, 例如: https://user.github.io" />
              </a-form-item>
            </template>
            <template v-if="activeSource.type === 'notion'">
              <a-form-item label="凭据来源">
                <a-input value="使用「Notion 同步」面板的全局 Integration Token 与 Database ID" disabled />
                <span class="test-hint">文件经 Notion File Upload 写入，对外以 /api/notion-files/ 稳定链接提供 302 访问；数据库需含「文件」Files 属性</span>
              </a-form-item>
            </template>
            <a-form-item label="连接测试">
              <a-space>
                <a-button type="primary" ghost :loading="testingConnection" @click="handleTestSource">测试当前存储源</a-button>
                <span class="test-hint">保存前测试凭证与连通性，测试不会保存配置</span>
              </a-space>
            </a-form-item>
            </template>
          </a-collapse-panel>
          <a-collapse-panel key="5" header="鉴黄设置">
            <a-form-item label="鉴黄开关">
              <a-switch v-model:checked="formState.ai.enabled" checked-children="启用" un-checked-children="禁用" />
              <p>设置上传是否需要应用第三方审查，违规的图片会被标记为不健康的图片，或直接被删除。</p>
            </a-form-item>
            <a-form-item label="自动拉黑">
              <a-switch v-model:checked="formState.ai.autoBlack" checked-children="启用" un-checked-children="禁用" />
              <p>该功能需要同步弃用IP设置里的黑名单开关。设置之后用户如果上传违规图片，会被自动列入IP黑名单</p>
            </a-form-item>
            <template v-if="formState.ai.enabled">
              <a-form-item label="图片处理">
                <a-radio-group v-model:value="formState.ai.action">
                  <a-radio value="reject">标记为不健康</a-radio>
                  <a-radio value="mark">直接删除</a-radio>
                </a-radio-group>
              </a-form-item>
              <a-form-item label="图片审核">
                <a-select v-model:value="formState.ai.type">
                  <a-select-option value="tencent">腾讯云</a-select-option>
                  <a-select-option value="aliyun">阿里云</a-select-option>
                  <a-select-option value="nsfwjs">NsfwJs</a-select-option>
                </a-select>
              </a-form-item>
              <template v-if="formState.ai.type === 'tencent'">
                <a-form-item required label="Endpoint">
                  <a-input v-model:value="formState.ai.tencent.endpoint" placeholder="请输入 Endpoint" />
                </a-form-item>
                <a-form-item required label="SecretId">
                  <a-input v-model:value="formState.ai.tencent.secretId" placeholder="请输入 SecretId" />
                </a-form-item>
                <a-form-item required label="SecretKey">
                  <a-input-password v-model:value="formState.ai.tencent.secretKey" placeholder="请输入 SecretKey" />
                </a-form-item>
                <a-form-item required label="地域">
                  <a-input v-model:value="formState.ai.tencent.region" placeholder="请输入地域节点，例如：ap-beijing" />
                </a-form-item>
                <a-form-item label="场景名称(Biztype名称)">
                  <a-input v-model:value="formState.ai.tencent.bizType" placeholder="业务场景名称，可为空" />
                </a-form-item>
              </template>
              <template v-if="formState.ai.type === 'aliyun'">
                <a-form-item required label="AccessKeyId">
                  <a-input v-model:value="formState.ai.aliyun.accessKeyId" placeholder="请输入 AccessKeyId" />
                </a-form-item>
                <a-form-item required label="AccessKeySecret">
                  <a-input-password v-model:value="formState.ai.aliyun.accessKeySecret" placeholder="请输入 AccessKeySecret" />
                </a-form-item>
                <a-form-item required label="地域节点">
                  <a-input v-model:value="formState.ai.aliyun.region" placeholder="请输入地域节点，例如：cn-shanghai" />
                </a-form-item>
                <a-form-item required label="检测 Service">
                  <a-input v-model:value="formState.ai.aliyun.service" placeholder="检测服务规则配置，示例：baselineCheck" />
                </a-form-item>
                <a-form-item required label="阈值">
                  <a-input-number v-model:value="formState.ai.aliyun.threshold" :min="1" :max="100" placeholder="取值 1-100" />
                  <p>阈值是指图片违规程度上限，取值 1-100 之间，数值越低审核越严格</p>
                </a-form-item>
              </template>
              <template v-if="formState.ai.type === 'nsfwjs'">
                <a-form-item required label="接口地址">
                  <a-input v-model:value="formState.ai.nsfwjs.apiUrl" placeholder="请输入接口地址，http(s)://domain.com/classify" />
                </a-form-item>
                <a-form-item required label="阈值">
                  <a-input-number v-model:value="formState.ai.nsfwjs.threshold" :min="1" :max="100" placeholder="取值 1-100" />
                  <p>阈值是指图片违规程度上限，取值 1-100 之间，数值越低审核越严格</p>
                </a-form-item>
              </template>
            </template>
          </a-collapse-panel>
          <a-collapse-panel key="6" header="上传设置">
            <a-form-item label="允许的图片格式">
              <a-select v-model:value="formState.upload.allowedFormats" mode="multiple" placeholder="选择允许的图片格式">
                <a-select-option value="jpg">JPG</a-select-option>
                <a-select-option value="jpeg">JPEG</a-select-option>
                <a-select-option value="png">PNG</a-select-option>
                <a-select-option value="gif">GIF</a-select-option>
                <a-select-option value="webp">WEBP</a-select-option>
              </a-select>
            </a-form-item>
            <a-form-item label="最大文件大小(MB)">
              <a-input-number v-model:value="formState.upload.maxSize" :min="1" :max="100" />
            </a-form-item>
            <a-form-item label="最多同时上传图片数量">
              <a-input-number v-model:value="formState.upload.concurrentUploads" :min="1" />
            </a-form-item>
            <a-row :gutter="16">
              <a-col :span="12">
                <a-form-item label="最小宽度(px)">
                  <a-input-number v-model:value="formState.upload.minWidth" :min="0" />
                </a-form-item>
              </a-col>
              <a-col :span="12">
                <a-form-item label="最小高度(px)">
                  <a-input-number v-model:value="formState.upload.minHeight" :min="0" />
                </a-form-item>
              </a-col>
            </a-row>
            <a-row :gutter="16">
              <a-col :span="12">
                <a-form-item label="最大宽度(px)">
                  <a-input-number v-model:value="formState.upload.maxWidth" :min="0" />
                </a-form-item>
              </a-col>
              <a-col :span="12">
                <a-form-item label="最大高度(px)">
                  <a-input-number v-model:value="formState.upload.maxHeight" :min="0" />
                </a-form-item>
              </a-col>
            </a-row>
            <a-form-item label="转换格式">
              <a-select v-model:value="formState.upload.convertFormat" allowClear placeholder="选择转换格式">
                <a-select-option value="">不转换</a-select-option>
                <a-select-option value="jpeg">JPEG</a-select-option>
                <a-select-option value="png">PNG</a-select-option>
                <a-select-option value="webp">WEBP</a-select-option>
              </a-select>
            </a-form-item>
            <a-form-item label="图片压缩">
              <a-switch v-model:checked="formState.upload.qualityOpen" checked-children="启用" un-checked-children="禁用" />
            </a-form-item>
            <a-form-item label="图片质量" v-if="formState.upload.qualityOpen">
              <a-slider v-model:value="formState.upload.quality" :min="1" :max="100" :marks="{
                1: '1%',
                25: '25%',
                50: '50%',
                75: '75%',
                100: '100%'
              }" />
            </a-form-item>
            <a-form-item label="每日上传限制">
              <a-input-number v-model:value="formState.upload.dailyLimit" :min="0" placeholder="0表示不限制" />
              <p>该功能仅限制已登录用户, 游客模式下无效</p>
            </a-form-item>
            <a-form-item label="文件命名规则">
              <a-input v-model:value="formState.upload.namingRule" placeholder="输入文件命名规则" />
              <a-collapse class="namingRule-collapse">
                <a-collapse-panel header="支持的文件命名规则">
                  <el-table :data="namingRuleData">
                    <el-table-column :prop="item.prop" :label="item.label" v-for="(item, index) in namingRuleColumns" :key="index" />
                  </el-table>
                </a-collapse-panel>
              </a-collapse>
            </a-form-item>
          </a-collapse-panel>
          <a-collapse-panel key="7" header="IP设置">
            <a-form-item label="黑名单开关">
              <a-switch v-model:checked="formState.ip.enabled" checked-children="启用" un-checked-children="禁用" />
            </a-form-item>
            <a-form-item label="IP黑名单">
              <a-textarea v-model:value="ipBlacklistText" :rows="4" placeholder="每行一个IP地址" @change="handleIpBlacklistChange" />
            </a-form-item>
          </a-collapse-panel>
          <a-collapse-panel key="8" header="社会化登录">
            <a-form-item label="启用社会化登录">
              <a-switch v-model:checked="formState.oauth.enabled" checked-children="启用" un-checked-children="禁用" />
            </a-form-item>
            <template v-if="formState.oauth.enabled">
              <a-form-item label="GitHub登录开关">
                <a-switch v-model:checked="formState.oauth.github.enabled" checked-children="启用" un-checked-children="禁用" />
              </a-form-item>
              <template v-if="formState.oauth.github.enabled">
                <a-form-item required label="Client ID">
                  <a-input v-model:value="formState.oauth.github.clientId" placeholder="输入 GitHub Client ID" />
                </a-form-item>
                <a-form-item required label="Client Secret">
                  <a-input-password v-model:value="formState.oauth.github.clientSecret" placeholder="输入 GitHub Client Secret" />
                </a-form-item>
                <a-form-item label="回调地址">
                  <a-input v-model:value="formState.oauth.github.callbackUrl" placeholder="输入回调地址" />
                </a-form-item>
              </template>
              <a-form-item label="Google登录开关">
                <a-switch v-model:checked="formState.oauth.google.enabled" checked-children="启用" un-checked-children="禁用" />
              </a-form-item>
              <template v-if="formState.oauth.google.enabled">
                <a-form-item required label="Client ID">
                  <a-input v-model:value="formState.oauth.google.clientId" placeholder="输入 Google Client ID" />
                </a-form-item>
                <a-form-item required label="Client Secret">
                  <a-input-password v-model:value="formState.oauth.google.clientSecret" placeholder="输入 Google Client Secret" />
                </a-form-item>
                <a-form-item label="回调地址">
                  <a-input v-model:value="formState.oauth.google.callbackUrl" placeholder="输入回调地址" />
                </a-form-item>
              </template>
              <a-form-item label="Linux DO登录开关">
                <a-switch v-model:checked="formState.oauth.linuxdo.enabled" checked-children="启用" un-checked-children="禁用" />
              </a-form-item>
              <template v-if="formState.oauth.linuxdo.enabled">
                <a-form-item required label="Client ID">
                  <a-input v-model:value="formState.oauth.linuxdo.clientId" placeholder="输入 Linux DO Client ID" />
                </a-form-item>
                <a-form-item required label="Client Secret">
                  <a-input-password v-model:value="formState.oauth.linuxdo.clientSecret" placeholder="输入 Linux DO Client Secret" />
                </a-form-item>
                <a-form-item label="回调地址">
                  <a-input v-model:value="formState.oauth.linuxdo.callbackUrl" placeholder="输入回调地址" />
                </a-form-item>
              </template>
            </template>
          </a-collapse-panel>
          <a-collapse-panel key="9" header="本地代理">
            <a-spin :spinning="proxyLoading">
              <div v-if="proxyState">
                <a-form-item label="启用本地代理">
                  <a-switch v-model:checked="proxyState.enabled" checked-children="启用" un-checked-children="禁用" />
                  <span class="proxy-hint">启用后 Telegram 上传默认经本地代理出口；存储源单独填写的代理始终优先</span>
                </a-form-item>
                <a-form-item label="机场订阅地址">
                  <a-input v-model:value="proxyState.subscribeUrl" placeholder="https://example.com/subscribe?token=..." />
                </a-form-item>
                <a-form-item label="代理地址">
                  <a-input v-model:value="proxyState.localAddress" placeholder="http://proxy:7890" />
                </a-form-item>
                <a-form-item label="代理不可用时回退直连">
                  <a-switch v-model:checked="proxyState.fallbackDirect" checked-children="回退" un-checked-children="不回退" />
                </a-form-item>
                <div class="proxy-actions">
                  <a-button type="primary" @click="saveProxy">保存并生效</a-button>
                  <a-button @click="testProxy">出口连通测试</a-button>
                  <span v-if="proxyTestMsg" class="proxy-hint">{{ proxyTestMsg }}</span>
                </div>
                <div v-if="proxyState.lastReloadAt" class="proxy-hint">
                  上次热加载：{{ formatDate(proxyState.lastReloadAt) }}
                </div>
                <div v-if="proxyState.lastTestResult?.at" class="proxy-hint">
                  上次测试：{{ formatDate(proxyState.lastTestResult.at) }}
                  {{ proxyState.lastTestResult.ok ? `（延迟 ${proxyState.lastTestResult.delay}ms）` : `（失败：${proxyState.lastTestResult.error}）` }}
                </div>
              </div>
            </a-spin>
          </a-collapse-panel>
          <a-collapse-panel key="10" header="解析设置">
            <p class="parse-hint">
              按链接域名匹配解析服务，命中多条规则时按顺序逐条尝试，全部失败才报错。未命中规则时使用内置解析（小红书专用接口 + 通用解析服务）。
            </p>
            <div v-for="(rule, index) in parseRules" :key="rule.id" class="parse-rule">
              <a-input v-model:value="rule.name" placeholder="名称（如：小红书）" style="width: 140px" />
              <a-input v-model:value="rule.pattern" placeholder="匹配域名，逗号分隔（如 xiaohongshu.com,xhslink）" style="flex: 1" />
              <a-select v-model:value="rule.type" style="width: 190px">
                <a-select-option value="jxapi">专用接口（POST JSON + form 回退）</a-select-option>
                <a-select-option value="ichq">通用解析服务（GET ?url=）</a-select-option>
              </a-select>
              <a-input v-model:value="rule.endpoint" placeholder="解析地址（http/https）" style="flex: 1.2" />
              <a-input v-model:value="rule.username" placeholder="Basic 用户名（可空）" style="width: 130px" />
              <a-input v-model:value="rule.password" placeholder="Basic 密码（可空）" style="width: 130px" />
              <a-switch v-model:checked="rule.enabled" checked-children="启用" un-checked-children="禁用" />
              <a-button danger size="small" @click="removeParseRule(index)">删除</a-button>
            </div>
            <a-button block type="dashed" @click="addParseRule">新增解析规则</a-button>
          </a-collapse-panel>
          <a-collapse-panel key="11" header="Notion 同步">
            <a-spin :spinning="notionLoading">
              <div v-if="notionState">
                <p class="parse-hint">
                  在 Notion 新建数据库 → 右上角 … → Connections 添加你的 Integration → 按下方清单创建属性列 → 复制数据库 ID 填入并测试连接。通过后新图片将自动同步，管理端图片列表也提供手动单条/批量推送。
                </p>
                <div class="notion-guide">
                  <div class="notion-guide-title">
                    <span>属性列清单</span>
                    <a-button size="small" @click="copyNotionGuide">复制清单</a-button>
                  </div>
                  <table class="notion-table">
                    <thead>
                      <tr><th>属性名</th><th>Notion 类型</th><th>数据来源</th></tr>
                    </thead>
                    <tbody>
                      <tr v-for="col in NOTION_COLUMNS" :key="col.name">
                        <td>{{ col.name }}</td><td>{{ col.type }}</td><td>{{ col.source }}</td>
                      </tr>
                    </tbody>
                  </table>
                </div>
                <a-form-item label="Integration Token">
                  <a-input-password v-model:value="notionState.token" placeholder="ntn_ 开头的 Token（已保存时留空保持不变）" />
                </a-form-item>
                <a-form-item label="Database ID">
                  <a-input v-model:value="notionState.databaseId" placeholder="数据库 ID（分享链接 / 后的 32 位字符串）" />
                </a-form-item>
                <a-form-item label="上传成功后自动同步">
                  <a-switch v-model:checked="notionState.enabled" checked-children="启用" un-checked-children="禁用" />
                  <span class="proxy-hint">新图片入库后后台推送，失败可在图片列表批量重试</span>
                </a-form-item>
                <div class="proxy-actions">
                  <a-button type="primary" @click="saveNotion">保存</a-button>
                  <a-button @click="testNotion" :loading="notionTesting">测试连接</a-button>
                  <a-button @click="createNotionColumns" :loading="notionColumnsCreating">自动创建属性列</a-button>
                  <span class="proxy-hint">{{ notionMsg }}</span>
                </div>
                <div class="proxy-actions">
                  <a-button @click="backfillNotion" :loading="notionBackfilling">回填存量文件</a-button>
                  <span class="proxy-hint">把数据库中已有的文件分批导入为图片记录，可反复执行（按内容去重）</span>
                </div>
                <div v-if="notionBackfill" class="proxy-hint">
                  扫描 {{ notionBackfill.scanned }} 个，新建 {{ notionBackfill.created }} 张，跳过 {{ notionBackfill.skipped }} 个，失败 {{ notionBackfill.failures.length }} 个
                  <span v-for="(f, i) in notionBackfill.failures" :key="i">；{{ f.name }}：{{ f.error }}</span>
                </div>
                <div v-if="notionState.lastCheckAt" class="proxy-hint">
                  上次校验：{{ formatDate(notionState.lastCheckAt) }}
                  {{ notionState.lastCheckOk ? '（通过）' : notionState.lastCheckOk === false ? `（失败：${notionState.lastCheckError}）` : '（未校验）' }}
                </div>
                <div v-if="notionState.hasToken" class="proxy-hint">当前 Token：{{ notionState.tokenMasked }}</div>
              </div>
            </a-spin>
          </a-collapse-panel>
        </a-collapse>
        <a-form-item>
          <a-button type="primary" html-type="submit" :loading="submitting">
            保存设置
          </a-button>
        </a-form-item>
      </a-form>
    </a-spin>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, watch } from 'vue'
import { message } from 'ant-design-vue'
import axios from '@/stores/axios'
import { useUserStore } from '@/stores/user'
import { imageStoreType, resolveImageUrl, formatDate } from '@/stores/formatDate'

const userStore = useUserStore()
const loading = ref(false)
const submitting = ref(false)
const watermarkFileList = ref([])
const ipBlacklistText = ref('')
const activeKey = ref('1')
const imageStoreArray = Object.entries(imageStoreType)
  .filter(([key]) => key !== 'get') // 排除get方法
  .map(([value, label]) => ({ value, label }))

const formState = ref({
  site: {},
  upload: {},
  storage: { sources: [], defaultSourceId: '' },
  watermark: {},
  ip: {},
  ai: {},
  oauth: {},
  parse: { rules: [] }
})

// 解析规则列表（按域名匹配解析服务）
const parseRules = computed(() => formState.value.parse?.rules || [])

const addParseRule = () => {
  if (!Array.isArray(formState.value.parse?.rules)) {
    formState.value.parse = { ...formState.value.parse, rules: [] }
  }
  formState.value.parse.rules.push({
    id: `rule_${Date.now().toString(36)}${Math.random().toString(36).slice(2, 8)}`,
    name: '',
    pattern: '',
    type: 'jxapi',
    endpoint: '',
    username: '',
    password: '',
    enabled: true
  })
}

const removeParseRule = (index) => {
  formState.value.parse?.rules?.splice(index, 1)
}

const activeSourceId = ref('')
const activeSource = computed(() =>
  formState.value.storage?.sources?.find((s) => s.id === activeSourceId.value) || null
)

const storageTypeLabel = (type) => imageStoreArray.find((item) => item.value === type)?.label || type

const ensureActiveSourceCfg = () => {
  const source = activeSource.value
  if (source && !source[source.type]) {
    source[source.type] = {}
  }
  if (source && source.type === 'telegram') {
    if (source.telegram.proxy === undefined) source.telegram.proxy = ''
    if (source.telegram.baseApiUrl === undefined) source.telegram.baseApiUrl = ''
    if (source.telegram.fileProxyUrl === undefined) source.telegram.fileProxyUrl = ''
  }
}

const addStorageSource = () => {
  const sources = formState.value.storage.sources
  const id = `src_${Date.now().toString(36)}${Math.random().toString(36).slice(2, 8)}`
  sources.push({
    id,
    name: `存储源${sources.length + 1}`,
    type: 'local',
    enabled: true,
    local: { path: '/' }
  })
  activeSourceId.value = id
}

const removeStorageSource = () => {
  const storage = formState.value.storage
  if (storage.sources.length <= 1) return
  const index = storage.sources.findIndex((s) => s.id === activeSourceId.value)
  if (index === -1) return
  const removedId = storage.sources[index].id
  storage.sources.splice(index, 1)
  if (storage.defaultSourceId === removedId) {
    storage.defaultSourceId = storage.sources[0].id
  }
  activeSourceId.value = (storage.sources[index] || storage.sources[index - 1]).id
}

const handleDefaultSourceChange = async (e) => {
  const sourceId = e.target.value
  try {
    const { data } = await axios.patch('/api/admin/config/default-source', { sourceId })
    formState.value.storage.defaultSourceId = data.source.id
    message.success(`默认存储源已切换为「${data.source.name}」，即时生效`)
  } catch (error) {
    message.error(error.response?.data?.error || '切换默认存储源失败')
  }
}

const testingConnection = ref(false)

const handleTestSource = async () => {
  const source = activeSource.value
  if (!source) return
  testingConnection.value = true
  try {
    const { data } = await axios.post('/api/admin/storage/test', { source })
    if (data.success) {
      message.success(`连接成功：${data.message}`)
    } else {
      message.error(`连接失败：${data.error}`)
    }
  } catch (error) {
    message.error(error.response?.data?.error || '连接测试请求失败')
  } finally {
    testingConnection.value = false
  }
}

const namingRuleColumns = [
  { label: '变量', prop: 'variable' },
  { label: '说明', prop: 'description' },
  { label: '示例', prop: 'example' }
]

const namingRuleData = [
  { variable: '{Y}', description: '年份（4位）', example: '2024' },
  { variable: '{y}', description: '年份（2位）', example: '24' },
  { variable: '{m}', description: '月份', example: '03' },
  { variable: '{d}', description: '日期', example: '15' },
  { variable: '{Ymd}', description: '年月日', example: '20240315' },
  { variable: '{filename}', description: '原始文件名', example: 'image' },
  { variable: '{ext}', description: '文件扩展名', example: 'jpg' },
  { variable: '{time}', description: '时间戳', example: '1748695143942' },
  { variable: '{uniqid}', description: '唯一ID', example: 'a1b2c3d4' },
  { variable: '{md5}', description: '文件MD5值', example: 'd41d8cd98f00b204e9800998ecf8427e' },
  { variable: '{sha1}', description: '文件SHA1值', example: 'da39a3ee5e6b4b0d3255bfef95601890afd80709' },
  { variable: '{uuid}', description: 'UUID', example: '550e8400-e29b-41d4-a716-446655440000' },
  { variable: '{uid}', description: '用户ID（仅登录用户）', example: '123456' }
]

// 获取配置
const fetchConfig = async () => {
  loading.value = true
  try {
    const { data } = await axios.post('/api/admin/config')
    const { ip } = data
    if (!Array.isArray(data.parse?.rules)) {
      data.parse = { ...data.parse, rules: [] }
    }
    if (!Array.isArray(data.storage?.sources) || data.storage.sources.length === 0) {
      const type = data.storage?.type || 'local'
      data.storage = {
        ...data.storage,
        sources: [{ id: 'src_default', name: '默认存储', type, enabled: true, [type]: data.storage?.[type] || {} }],
        defaultSourceId: 'src_default'
      }
    }
    formState.value = data
    activeSourceId.value = data.storage.defaultSourceId || data.storage.sources[0].id
    ipBlacklistText.value = ip.blacklist.join('\n')
  } catch (error) {
    message.error('获取配置失败')
  } finally {
    loading.value = false
  }
}

// 处理水印图片上传
const handleWatermarkUpload = async (file) => {
  try {
    const formData = new FormData()
    formData.append('image', file)
    const { data } = await axios.post('/api/admin/upload-watermark', formData)
    formState.value.watermark.image.path = data.path
    message.success('水印图片上传成功')
    return false
  } catch (error) {
    message.error('水印图片上传失败')
    return false
  }
}

// 处理IP黑名单变化
const handleIpBlacklistChange = (e) => {
  const { ip } = formState.value
  ip.blacklist = e.target.value.split('\n').map(ip => ip.trim()).filter(ip => ip)
}

// 本地代理配置（独立接口，随改随存）
const proxyState = ref(null)
const proxyLoading = ref(false)
const proxyTestMsg = ref('')

const loadProxy = async () => {
  proxyLoading.value = true
  try {
    const { data } = await axios.get('/api/admin/proxy-config')
    proxyState.value = data.proxy
  } catch {
    message.error('获取代理配置失败')
  } finally {
    proxyLoading.value = false
  }
}

const saveProxy = async () => {
  proxyLoading.value = true
  try {
    const { data } = await axios.put('/api/admin/proxy-config', proxyState.value)
    message.success(data.warning ? `${data.message}（${data.warning}）` : data.message)
    await loadProxy()
  } catch (error) {
    message.error(error.response?.data?.error || '代理配置保存失败')
  } finally {
    proxyLoading.value = false
  }
}

const testProxy = async () => {
  proxyLoading.value = true
  proxyTestMsg.value = ''
  try {
    const { data } = await axios.post('/api/admin/proxy/test')
    proxyTestMsg.value = data.message
    message.success(data.message)
    if (proxyState.value) proxyState.value.lastTestResult = data.result
  } catch (error) {
    proxyTestMsg.value = error.response?.data?.error || '代理探测失败'
    message.error(proxyTestMsg.value)
  } finally {
    proxyLoading.value = false
  }
}

// ===== Notion 同步（独立接口，随改随存）=====
const NOTION_COLUMNS = [
  { name: '文件名', type: 'Title（标题）', source: '图片文件名' },
  { name: '文件', type: 'Files（文件）', source: 'Notion 源图片文件，存储源必需' },
  { name: '链接', type: 'URL', source: '图片访问链接' },
  { name: '标签', type: 'Multi-select（多选）', source: '图片标签' },
  { name: '相册', type: 'Select（单选）', source: '所属相册名' },
  { name: '存储类型', type: 'Select（单选）', source: '存储源类型' },
  { name: '大小(MB)', type: 'Number（数字）', source: '文件大小' },
  { name: '上传时间', type: 'Date（日期）', source: '北京时间' },
  { name: '上传者', type: 'Select（单选）', source: '用户名' },
  { name: '备注', type: 'Text（文本）', source: '图片备注' },
  { name: 'MD5', type: 'Text（文本）', source: '文件 MD5' }
]

const notionState = ref(null)
const notionLoading = ref(false)
const notionTesting = ref(false)
const notionMsg = ref('')
const notionBackfill = ref(null)
const notionBackfilling = ref(false)
const notionColumnsCreating = ref(false)

// 自动创建缺失属性列：title 列重命名为「文件名」，其余按指引补齐
const createNotionColumns = async () => {
  notionColumnsCreating.value = true
  notionMsg.value = ''
  try {
    const { data } = await axios.post('/api/admin/notion/create-columns', {}, { timeout: 60000 })
    notionMsg.value = data.message || '属性列已齐全'
    message.success(notionMsg.value)
    await loadNotion()
  } catch (error) {
    notionMsg.value = error.response?.data?.error || '创建属性列失败'
    message.error(notionMsg.value)
  } finally {
    notionColumnsCreating.value = false
  }
}

const loadNotion = async () => {
  notionLoading.value = true
  try {
    const { data } = await axios.get('/api/admin/notion-config')
    notionState.value = { token: '', ...data }
  } catch {
    message.error('获取 Notion 配置失败')
  } finally {
    notionLoading.value = false
  }
}

const saveNotion = async () => {
  notionLoading.value = true
  notionMsg.value = ''
  try {
    const payload = { enabled: !!notionState.value.enabled }
    if (notionState.value.token) payload.token = notionState.value.token
    if (notionState.value.databaseId) payload.databaseId = notionState.value.databaseId
    const { data } = await axios.put('/api/admin/notion-config', payload)
    notionMsg.value = data.message
    message.success(data.message)
    await loadNotion()
  } catch (error) {
    notionMsg.value = error.response?.data?.error || '保存失败'
    message.error(notionMsg.value)
  } finally {
    notionLoading.value = false
  }
}

const testNotion = async () => {
  notionTesting.value = true
  notionMsg.value = ''
  try {
    const payload = {}
    if (notionState.value.token) payload.token = notionState.value.token
    if (notionState.value.databaseId) payload.databaseId = notionState.value.databaseId
    const { data } = await axios.post('/api/admin/notion/test', payload)
    notionMsg.value = data.message
    message.success(data.message)
    await loadNotion()
  } catch (error) {
    notionMsg.value = error.response?.data?.error || '测试失败'
    message.error(notionMsg.value)
  } finally {
    notionTesting.value = false
  }
}

const copyNotionGuide = async () => {
  const text = NOTION_COLUMNS.map(col => `${col.name}\t${col.type}`).join('\n')
  try {
    await navigator.clipboard.writeText(text)
    message.success('属性列清单已复制')
  } catch {
    message.error('复制失败，请手动选择表格文本')
  }
}

// 分批回填 Notion 存量文件：单批 50 个，携带 cursor 连续执行直至 done
const backfillNotion = async () => {
  notionBackfilling.value = true
  notionMsg.value = ''
  notionBackfill.value = null
  try {
    let cursor = null
    let done = false
    let rounds = 0
    const summary = { scanned: 0, created: 0, skipped: 0, failures: [] }
    while (!done && rounds < 200) {
      rounds += 1
      const { data } = await axios.post('/api/admin/notion/backfill',
        { limit: 50, cursor },
        { timeout: 300000 }
      )
      summary.scanned += data.scanned || 0
      summary.created += data.created || 0
      summary.skipped += data.skipped || 0
      summary.failures.push(...(data.failures || []))
      done = !!data.done
      cursor = data.cursor || null
    }
    summary.failures = summary.failures.slice(0, 20)
    notionBackfill.value = summary
    notionMsg.value = done
      ? `回填完成：新建 ${summary.created} 张`
      : `已达批次上限，已新建 ${summary.created} 张，可再次执行继续`
    if (summary.created > 0) message.success(notionMsg.value)
    else message.info(notionMsg.value)
  } catch (error) {
    notionMsg.value = error.response?.data?.error || error.message || '回填失败'
    message.error(notionMsg.value)
  } finally {
    notionBackfilling.value = false
  }
}

// 提交表单
const handleSubmit = async () => {
  submitting.value = true
  try {
    const { data } = await axios.put('/api/admin/config', formState.value)
    const { site, upload, ai, oauth } = formState.value
    userStore.config = JSON.parse(JSON.stringify({
      site,
      upload,
      ai: {
        enabled: ai.enabled
      },
      oauth: {
        enabled: oauth.enabled,
        github: {
          enabled: oauth.github.enabled
        },
        google: {
          enabled: oauth.google.enabled
        },
        linuxdo: {
          enabled: oauth.linuxdo.enabled
        }
      }
    }))
    message.success(data.message)
  } catch (error) {
    message.error(error.response?.data?.error)
  } finally {
    submitting.value = false
  }
}

watch(() => activeKey.value, (newValue) => {
  userStore.activeKey = newValue || '1'
})

onMounted(() => {
  activeKey.value = userStore.activeKey || '1'
  fetchConfig()
  loadProxy()
  loadNotion()
})
</script>

<style scoped>
.config-container {
  padding: 24px;
}

.proxy-actions {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 8px;
}

.proxy-hint {
  color: #888;
  font-size: 12px;
  margin-left: 8px;
}

.parse-hint {
  color: rgba(0, 0, 0, 0.45);
  font-size: 13px;
}

.notion-guide {
  margin-bottom: 14px;
  border: 1px solid #f0f0f0;
  border-radius: 6px;
  padding: 10px 12px;
  background: #fafafa;
}

.notion-guide-title {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 8px;
  font-weight: 500;
}

.notion-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 12px;
}

.notion-table th,
.notion-table td {
  border: 1px solid #eee;
  padding: 4px 8px;
  text-align: left;
}

.notion-table th {
  background: #f5f5f5;
}

.parse-rule {
  display: flex;
  gap: 8px;
  align-items: center;
  margin-bottom: 10px;
  flex-wrap: wrap;
}

p {
  margin-top: 8px;
}

.test-hint {
  color: rgba(0, 0, 0, 0.45);
  font-size: 13px;
}

.mb-4 {
  margin-bottom: 24px;
}

.namingRule-collapse {
  margin-top: 10px;
}

.ant-collapse-item {
  background: #f0f2f5;
  border-radius: 4px;
  margin-bottom: 24px;
  border: 0px;
  overflow: hidden;
}

:deep(.ant-collapse-header),
:deep(.ant-collapse-content-box) {
  background: rgb(255, 255, 255);
}
</style>