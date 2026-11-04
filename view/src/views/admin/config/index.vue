<template>
  <div class="config-container">
    <AdminPageHeader
      eyebrow="SETTINGS"
      title="系统配置"
      description="站点参数、上传策略与通知设置"
    />
    <NSpin :show="loading">
      <div class="cfg-layout">
        <nav class="cfg-nav" aria-label="配置分组">
          <button
            v-for="group in configGroups"
            :key="group.name"
            type="button"
            class="cfg-nav-item"
            :class="{ active: activeKeyRef === group.name }"
            @click="activeKeyRef = group.name"
          >
            {{ group.title }}
          </button>
        </nav>
        <NForm :model="formState" label-placement="top" class="cfg-main" @submit.prevent="handleSubmit">
          <div v-if="activeKeyRef === '1'" class="cfg-group">
            <h3 class="cfg-group-title">站点设置</h3>
            <NFormItem label="网站标题" required>
              <NInput v-model:value="formState.site.title" />
            </NFormItem>
            <NFormItem label="网站URL" required>
              <NInput v-model:value="formState.site.url" />
            </NFormItem>
            <NFormItem label="相册主域名">
              <NInput
                v-model:value="formState.site.albumDomain"
                placeholder="例如 mpic.dhso.top，留空不启用"
                clearable
              />
              <p class="cfg-hint">
                配置后，相册可用「该域名/后缀」直接打开分享页；只需为该域名配置一次 DNS 与 HTTPS。
              </p>
            </NFormItem>
            <NFormItem label="附加相册域名">
              <NInput
                :value="(formState.site.albumDomains || []).join(', ')"
                placeholder="多个域名用英文逗号分隔，例如 stb.wo58.cn, stb.dhso.top"
                clearable
                @update:value="(v: string) => { formState.site.albumDomains = v.split(',').map((item: string) => item.trim()).filter(Boolean); }"
              />
              <p class="cfg-hint">
                这些域名与主域名共用同一套相册后缀，适合国内外双线或备用域名。
              </p>
            </NFormItem>
            <NFormItem label="是否开启验证码">
              <NSwitch v-model:value="formState.site.captcha" checked-children="启用" unchecked-children="禁用" />
            </NFormItem>
            <NFormItem label="是否开启API接口文档页面">
              <NSwitch v-model:value="formState.site.api" checked-children="启用" unchecked-children="禁用" />
            </NFormItem>
            <NFormItem label="是否开启图片广场页面">
              <NSwitch v-model:value="formState.site.gallery" checked-children="启用" unchecked-children="禁用" />
            </NFormItem>
            <NFormItem label="是否游客上传">
              <NSwitch v-model:value="formState.site.anonymousUpload" checked-children="启用" unchecked-children="禁用" />
            </NFormItem>
          </div>

          <div v-if="activeKeyRef === '2'" class="cfg-group">
            <h3 class="cfg-group-title">SMTP设置</h3>
            <NFormItem label="是否开启邮箱验证">
              <NSwitch v-model:value="formState.smtp.enabled" checked-children="启用" unchecked-children="禁用" />
            </NFormItem>
            <template v-if="formState.smtp.enabled">
              <NFormItem label="发件人邮箱地址" required>
                <NInput v-model:value="formState.smtp.from" placeholder="输入发件人邮箱地址" />
              </NFormItem>
              <NFormItem label="发件人名称" required>
                <NInput v-model:value="formState.smtp.fromName" placeholder="输入发件人名称" />
              </NFormItem>
              <NFormItem label="SMTP 服务器地址" required>
                <NInput v-model:value="formState.smtp.host" placeholder="输入 SMTP 服务器地址，例如：smtp.qiye.aliyun.com" />
              </NFormItem>
              <NFormItem label="SMTP 服务器端口" required>
                <NInput v-model:value="formState.smtp.port" placeholder="输入 SMTP 服务器端口，例如：465" />
              </NFormItem>
              <NFormItem label="SMTP 加密方式" required>
                <NSelect v-model:value="formState.smtp.secure" :options="secureOptions" />
              </NFormItem>
              <NFormItem label="SMTP 用户名" required>
                <NInput v-model:value="formState.smtp.username" placeholder="输入 SMTP 用户名" />
              </NFormItem>
              <NFormItem label="SMTP 密码" required>
                <NInput v-model:value="formState.smtp.password" type="password" show-password-on="click" placeholder="输入 SMTP 密码" />
              </NFormItem>
              <NFormItem label="审核提醒收件人">
                <NInput v-model:value="formState.notify.reviewEmails" placeholder="逗号分隔多个邮箱；留空则发送给全部管理员" />
              </NFormItem>
              <NFormItem label="连通性测试">
                <NSpace>
                  <NButton :loading="smtpTesting" @click="openSmtpTest">发送测试邮件</NButton>
                </NSpace>
              </NFormItem>
            </template>

            <div class="cfg-subsection">
              <h4 class="cfg-subsection-title">邮件模板</h4>
              <p class="cfg-hint">
                主题与正文留空时使用内置默认内容；变量会在发送时替换，缺失变量原样保留并在保存时提示。
              </p>
              <NTabs v-model:value="templateTab" type="line" size="small">
                <NTabPane v-for="tab in templateTabs" :key="tab.key" :name="tab.key" :tab="tab.label">
                  <NFormItem label="邮件主题">
                    <NInput v-model:value="formState.smtp.templates[tab.key].subject" :placeholder="`留空使用默认主题（${tab.subject}）`" />
                  </NFormItem>
                  <NFormItem label="邮件正文（HTML）">
                    <NInput
                      v-model:value="formState.smtp.templates[tab.key].body"
                      type="textarea"
                      :rows="10"
                      placeholder="留空则使用内置默认正文"
                    />
                  </NFormItem>
                  <div class="cfg-var-row">
                    <span class="cfg-var-hint">可用变量：{{ tab.vars.join('  ') }}</span>
                    <NSpace>
                      <NButton size="small" @click="previewTemplate(tab.key)">预览</NButton>
                      <NButton size="small" @click="resetTemplate(tab.key)">恢复默认</NButton>
                    </NSpace>
                  </div>
                </NTabPane>
              </NTabs>
            </div>

            <div class="cfg-group-actions">
              <NButton type="primary" :loading="savingSmtp" @click="saveSmtp">保存 SMTP 设置</NButton>
            </div>
          </div>

          <div v-if="activeKeyRef === '13'" class="cfg-group">
            <h3 class="cfg-group-title">注册设置</h3>
            <p class="cfg-hint">
              注册开关与 SMTP 配置完全独立：关闭开关则拒绝全部注册请求；选择「邮箱验证码注册」但 SMTP 未启用时，注册按直接注册处理。
            </p>
            <NFormItem label="是否开启注册">
              <NSwitch v-model:value="formState.registration.enabled" checked-children="启用" unchecked-children="禁用" />
            </NFormItem>
            <NFormItem label="注册方式">
              <NSelect
                v-model:value="formState.registration.mode"
                :options="registrationModeOptions"
                :disabled="!formState.registration.enabled"
              />
            </NFormItem>
            <NFormItem v-if="formState.registration.mode === 'verify_code'" label="验证码依赖">
              <span class="cfg-hint">需在「SMTP 设置」中启用邮箱验证后才会发送验证码。</span>
            </NFormItem>
            <NFormItem v-if="formState.registration.mode === 'invite_code'" label="邀请码来源">
              <span class="cfg-hint">在「邀请码管理」中生成，注册时校验未使用的有效邀请码。</span>
            </NFormItem>
            <div class="cfg-group-actions">
              <NButton type="primary" :loading="savingRegistration" @click="saveRegistration">保存注册设置</NButton>
            </div>
          </div>

          <div v-if="activeKeyRef === '3'" class="cfg-group">
            <h3 class="cfg-group-title">水印设置</h3>
            <NFormItem>
              <NSwitch v-model:value="formState.watermark.enabled" checked-children="启用" unchecked-children="禁用" />
            </NFormItem>
            <template v-if="formState.watermark.enabled">
              <NFormItem label="水印类型">
                <NRadioGroup v-model:value="formState.watermark.type">
                  <NRadio value="text">文字水印</NRadio>
                  <NRadio value="image">图片水印</NRadio>
                </NRadioGroup>
              </NFormItem>
              <template v-if="formState.watermark.type === 'text'">
                <NFormItem label="水印文字">
                  <NInput v-model:value="formState.watermark.text.content" />
                </NFormItem>
                <NFormItem label="字体大小">
                  <NInputNumber v-model:value="formState.watermark.text.fontSize" :min="12" :max="72" />
                </NFormItem>
                <NFormItem label="字体颜色">
                  <NColorPicker v-model:value="formState.watermark.text.color" :show-alpha="false" />
                </NFormItem>
              </template>
              <template v-else>
                <NFormItem label="上传水印">
                  <NUpload :default-upload="false" :custom-request="handleWatermarkCustom">
                    <NButton>选择水印图片</NButton>
                  </NUpload>
                </NFormItem>
                <NFormItem label="水印管理">
                  <NButton>删除水印图片</NButton>
                </NFormItem>
                <NFormItem v-if="formState.watermark.image.path" label="水印图片">
                  <NImage
                    :src="resolveImageUrl(userStore.config?.site?.url as string, formState.watermark.image.path)"
                    :width="160"
                  />
                </NFormItem>
                <NFormItem v-if="formState.watermark.image.path" label="水印图片URL">
                  <NInput v-model:value="formState.watermark.image.path" type="textarea" :rows="2" disabled />
                </NFormItem>
                <NFormItem label="透明度">
                  <NSlider v-model:value="formState.watermark.image.opacity" :min="0" :max="1" :step="0.1" />
                </NFormItem>
              </template>
              <NFormItem label="水印位置">
                <NSelect v-model:value="formState.watermark[formState.watermark.type].position" :options="positionOptions" />
              </NFormItem>
            </template>
          </div>

          <div v-if="activeKeyRef === '4'" class="cfg-group">
            <h3 class="cfg-group-title">存储设置</h3>
            <NFormItem label="存储源">
              <NSpace wrap>
                <NSelect
                  v-model:value="activeSourceId"
                  :options="sourceOptions"
                  style="min-width: 240px"
                  @update:value="onSourceChange"
                />
                <NButton @click="addStorageSource">新增存储源</NButton>
                <NButton type="error" :disabled="formState.storage.sources.length <= 1" @click="removeStorageSource">
                  删除当前存储源
                </NButton>
              </NSpace>
              <p>存储源仅管理员配置，与权限设置相互独立。上传时按用户所属存储组选择存储源，游客与未分组用户使用默认存储源。</p>
            </NFormItem>
            <NFormItem v-if="activeSource" label="存储源名称" required>
              <NInput v-model:value="activeSource.name" placeholder="输入存储源名称" />
            </NFormItem>
            <NFormItem v-if="activeSource" label="存储类型">
              <NSelect v-model:value="activeSource.type" :options="imageStoreArray" @update:value="ensureActiveSourceCfg" />
            </NFormItem>
            <NFormItem v-if="activeSource" label="启用状态">
              <NSwitch v-model:value="activeSource.enabled" checked-children="启用" unchecked-children="停用" />
            </NFormItem>
            <NFormItem label="默认存储源">
              <NRadioGroup :value="formState.storage.defaultSourceId" @update:value="handleDefaultSourceChange">
                <NRadio
                  v-for="s in formState.storage.sources"
                  :key="s.id"
                  :value="s.id"
                  :disabled="!s.enabled || s.type === 'notion'"
                >
                  {{ s.name }}<template v-if="s.type === 'notion'">（已下线）</template>
                </NRadio>
              </NRadioGroup>
              <p>站点默认存储源，游客、未分组用户以及存储组源失效时使用。选中即切换生效，无需保存。</p>
            </NFormItem>
            <template v-if="activeSource">
              <template v-if="activeSource.type === 'local'">
                <NFormItem label="储存目录" required>
                  <NInput v-model:value="activeSource.local.path" placeholder="输入储存目录" />
                </NFormItem>
              </template>
              <template v-if="activeSource.type === 'oss'">
                <NFormItem label="AccessKey ID" required>
                  <NInput v-model:value="activeSource.oss.accessKeyId" placeholder="输入 AccessKeyId" />
                </NFormItem>
                <NFormItem label="AccessKey Secret" required>
                  <NInput v-model:value="activeSource.oss.accessKeySecret" type="password" show-password-on="click" placeholder="输入 AccessKeySecret" />
                </NFormItem>
                <NFormItem label="OSS Bucket" required>
                  <NInput v-model:value="activeSource.oss.bucket" />
                </NFormItem>
                <NFormItem label="储存目录">
                  <NInput v-model:value="activeSource.oss.path" placeholder="输入储存目录" />
                </NFormItem>
                <NFormItem label="OSS Region">
                  <NInput v-model:value="activeSource.oss.region" placeholder="输入 Region，例如：cn-shanghai" />
                </NFormItem>
                <NFormItem label="外网 Endpoint" required>
                  <NInput v-model:value="activeSource.oss.endpoint" placeholder="输入 Endpoint，例如：oss-cn-shanghai.aliyuncs.com" />
                </NFormItem>
                <NFormItem label="内网 Endpoint">
                  <NInput v-model:value="activeSource.oss.internal" placeholder="输入内网 Endpoint，内网上传地址，填写即启用，例如：oss-cn-shanghai-internal.aliyuncs.com" />
                </NFormItem>
                <NFormItem label="Is Cname">
                  <NSwitch v-model:value="activeSource.oss.isCname" checked-children="是" unchecked-children="否" />
                  <p>若 Endpoint 为自定义域名，请打开此项。</p>
                </NFormItem>
              </template>
              <template v-if="activeSource.type === 'cos'">
                <NFormItem label="Secret Id" required>
                  <NInput v-model:value="activeSource.cos.secretId" placeholder="输入 Secret Id" />
                </NFormItem>
                <NFormItem label="Secret Key" required>
                  <NInput v-model:value="activeSource.cos.secretKey" type="password" show-password-on="click" placeholder="输入 Secret Key" />
                </NFormItem>
                <NFormItem label="Bucket" required>
                  <NInput v-model:value="activeSource.cos.bucket" placeholder="输入 Bucket" />
                </NFormItem>
                <NFormItem label="Region" required>
                  <NInput v-model:value="activeSource.cos.region" placeholder="输入 Region，例如：ap-guangzhou" />
                </NFormItem>
                <NFormItem label="储存目录" required>
                  <NInput v-model:value="activeSource.cos.filePath" placeholder="输入储存目录" />
                </NFormItem>
              </template>
              <template v-if="activeSource.type === 's3'">
                <NFormItem label="储存目录" required>
                  <NInput v-model:value="activeSource.s3.directory" placeholder="输入储存目录" />
                </NFormItem>
                <NFormItem label="Endpoint" required>
                  <NInput v-model:value="activeSource.s3.endpoint" placeholder="输入 Endpoint，例如：https://s3.amazonaws.com" />
                </NFormItem>
                <NFormItem label="AccessKeyId" required>
                  <NInput v-model:value="activeSource.s3.accessKeyId" placeholder="输入 AccessKeyId" />
                </NFormItem>
                <NFormItem label="SecretAccessKey" required>
                  <NInput v-model:value="activeSource.s3.secretAccessKey" type="password" show-password-on="click" placeholder="输入 SecretAccessKey" />
                </NFormItem>
                <NFormItem label="Region">
                  <NInput v-model:value="activeSource.s3.region" placeholder="输入 Region，例如：us-east-1" />
                </NFormItem>
                <NFormItem label="Bucket">
                  <NInput v-model:value="activeSource.s3.bucket" placeholder="输入 Bucket" />
                </NFormItem>
              </template>
              <template v-if="activeSource.type === 'r2'">
                <NFormItem label="储存目录" required>
                  <NInput v-model:value="activeSource.r2.directory" placeholder="输入储存目录" />
                </NFormItem>
                <NFormItem label="AccountId" required>
                  <NInput v-model:value="activeSource.r2.accountId" placeholder="输入 AccountId" />
                </NFormItem>
                <NFormItem label="AccessKeyId" required>
                  <NInput v-model:value="activeSource.r2.accessKeyId" placeholder="输入 AccessKeyId" />
                </NFormItem>
                <NFormItem label="SecretAccessKey" required>
                  <NInput v-model:value="activeSource.r2.secretAccessKey" type="password" show-password-on="click" placeholder="输入 SecretAccessKey" />
                </NFormItem>
                <NFormItem label="公共URL" required>
                  <NInput v-model:value="activeSource.r2.publicUrl" placeholder="输入 公共URL" />
                </NFormItem>
                <NFormItem label="Bucket" required>
                  <NInput v-model:value="activeSource.r2.bucket" placeholder="输入 Bucket" />
                </NFormItem>
              </template>
              <template v-if="activeSource.type === 'qiniu'">
                <NFormItem label="Access Key" required>
                  <NInput v-model:value="activeSource.qiniu.accessKey" placeholder="输入 Access Key" />
                </NFormItem>
                <NFormItem label="Secret Key" required>
                  <NInput v-model:value="activeSource.qiniu.secretKey" type="password" show-password-on="click" placeholder="输入 Secret Key" />
                </NFormItem>
                <NFormItem label="Bucket" required>
                  <NInput v-model:value="activeSource.qiniu.bucket" placeholder="输入 Bucket" />
                </NFormItem>
                <NFormItem label="Bucket 域名" required>
                  <NInput v-model:value="activeSource.qiniu.domain" placeholder="输入 Bucket 域名" />
                </NFormItem>
              </template>
              <template v-if="activeSource.type === 'upyun'">
                <NFormItem label="又拍云服务名" required>
                  <NInput v-model:value="activeSource.upyun.service" placeholder="输入服务名" />
                </NFormItem>
                <NFormItem label="又拍云操作员" required>
                  <NInput v-model:value="activeSource.upyun.operator" placeholder="输入操作员" />
                </NFormItem>
                <NFormItem label="又拍云密码" required>
                  <NInput v-model:value="activeSource.upyun.password" type="password" show-password-on="click" placeholder="输入密码" />
                </NFormItem>
                <NFormItem label="存储目录" required>
                  <NInput v-model:value="activeSource.upyun.directory" placeholder="输入储存目录" />
                </NFormItem>
                <NFormItem label="访问域名" required>
                  <NInput v-model:value="activeSource.upyun.domain" placeholder="输入访问域名, 例如: https://domain.com" />
                </NFormItem>
              </template>
              <template v-if="activeSource.type === 'sftp'">
                <NFormItem label="主机地址" required>
                  <NInput v-model:value="activeSource.sftp.host" placeholder="输入主机地址" />
                </NFormItem>
                <NFormItem label="端口" required>
                  <NInput v-model:value="activeSource.sftp.port" placeholder="输入端口，默认为 22" />
                </NFormItem>
                <NFormItem label="用户名" required>
                  <NInput v-model:value="activeSource.sftp.username" placeholder="输入用户名" />
                </NFormItem>
                <NFormItem label="密码" required>
                  <NInput v-model:value="activeSource.sftp.password" type="password" show-password-on="click" placeholder="输入密码" />
                </NFormItem>
                <NFormItem label="储存目录" required>
                  <NInput v-model:value="activeSource.sftp.directory" placeholder="输入储存目录" />
                </NFormItem>
                <NFormItem label="连接超时时间" required>
                  <NInput v-model:value="activeSource.sftp.connectTimeout" placeholder="输入连接超时时间，默认为 10 秒" />
                </NFormItem>
                <NFormItem label="连接最大尝试次数" required>
                  <NInput v-model:value="activeSource.sftp.retries" placeholder="输入连接最大尝试次数，默认为 4 次" />
                </NFormItem>
                <NFormItem label="访问域名" required>
                  <NInput v-model:value="activeSource.sftp.domain" placeholder="输入访问域名, 例如: https://domain.com" />
                </NFormItem>
                <NFormItem label="主机指纹">
                  <NInput v-model:value="activeSource.sftp.hostFingerprint" type="password" show-password-on="click" placeholder="输入主机指纹" />
                </NFormItem>
                <NFormItem label="使用 SSH 代理">
                  <NSwitch v-model:value="activeSource.sftp.useSSH" />
                </NFormItem>
                <template v-if="activeSource.sftp.useSSH">
                  <NFormItem label="私钥">
                    <NInput v-model:value="activeSource.sftp.privateKey" type="textarea" :rows="2" :autosize="{ minRows: 2, maxRows: 5 }" placeholder="使用私钥连接请输入私钥" />
                  </NFormItem>
                  <NFormItem label="私钥口令">
                    <NInput v-model:value="activeSource.sftp.passphrase" type="password" show-password-on="click" placeholder="使用私钥连接请输入私钥口令" />
                  </NFormItem>
                </template>
              </template>
              <template v-if="activeSource.type === 'ftp'">
                <NFormItem label="储存目录" required>
                  <NInput v-model:value="activeSource.ftp.directory" placeholder="输入储存目录" />
                </NFormItem>
                <NFormItem label="主机地址" required>
                  <NInput v-model:value="activeSource.ftp.host" placeholder="输入主机地址" />
                </NFormItem>
                <NFormItem label="用户名" required>
                  <NInput v-model:value="activeSource.ftp.username" placeholder="输入用户名" />
                </NFormItem>
                <NFormItem label="密码" required>
                  <NInput v-model:value="activeSource.ftp.password" type="password" show-password-on="click" placeholder="输入密码" />
                </NFormItem>
                <NFormItem label="端口" required>
                  <NInput v-model:value="activeSource.ftp.port" placeholder="输入端口，默认为 21" />
                </NFormItem>
                <NFormItem label="传输模式" required>
                  <NSelect v-model:value="activeSource.ftp.transferMode" :options="ftpModeOptions" />
                  <p>请选择传输模式，默认为 FTP_BINARY</p>
                </NFormItem>
                <NFormItem label="连接超时时间" required>
                  <NInput v-model:value="activeSource.ftp.connectTimeout" placeholder="输入连接超时时间，默认为 90 秒" />
                </NFormItem>
                <NFormItem label="访问域名" required>
                  <NInput v-model:value="activeSource.ftp.domain" placeholder="输入访问域名, 例如: https://domain.com" />
                </NFormItem>
                <NFormItem label="是否使用被动模式">
                  <NSwitch v-model:value="activeSource.ftp.passive" />
                </NFormItem>
                <NFormItem label="是否使用 SSL 连接">
                  <NSwitch v-model:value="activeSource.ftp.secure" />
                </NFormItem>
                <NFormItem label="是否忽略被动模式下的远程 IP 地址">
                  <NSwitch v-model:value="activeSource.ftp.ignorePassiveIP" />
                </NFormItem>
                <NFormItem label="是否启用 Unix 时间戳">
                  <NSwitch v-model:value="activeSource.ftp.useUnixTimestamp" />
                </NFormItem>
                <NFormItem label="是否启用 UTF-8 编码">
                  <NSwitch v-model:value="activeSource.ftp.useUTF8" />
                </NFormItem>
                <NFormItem label="是否手动递归">
                  <NSwitch v-model:value="activeSource.ftp.recursive" />
                </NFormItem>
              </template>
              <template v-if="activeSource.type === 'webdav'">
                <NFormItem label="储存目录">
                  <NInput v-model:value="activeSource.webdav.directory" />
                </NFormItem>
                <NFormItem label="连接地址" required>
                  <NInput v-model:value="activeSource.webdav.url" placeholder="输入连接地址" />
                </NFormItem>
                <NFormItem label="认证方式" required>
                  <NSelect v-model:value="activeSource.webdav.authType" :options="webdavAuthOptions" />
                  <p>请选择认证方式，默认 Auto</p>
                </NFormItem>
                <NFormItem label="用户名" required>
                  <NInput v-model:value="activeSource.webdav.username" placeholder="输入用户名" />
                </NFormItem>
                <NFormItem label="密码" required>
                  <NInput v-model:value="activeSource.webdav.password" type="password" show-password-on="click" placeholder="输入密码" />
                </NFormItem>
                <NFormItem label="访问域名" required>
                  <NInput v-model:value="activeSource.webdav.domain" placeholder="输入访问域名, 例如: https://domain.com" />
                </NFormItem>
              </template>
              <template v-if="activeSource.type === 'telegram'">
                <NFormItem label="BotToken" required>
                  <NInput v-model:value="activeSource.telegram.botToken" type="password" show-password-on="click" placeholder="输入 BotToken" />
                </NFormItem>
                <NFormItem label="聊天ID" required>
                  <NInput v-model:value="activeSource.telegram.chatId" placeholder="输入聊天ID" />
                </NFormItem>
                <NFormItem label="禁用轮询">
                  <NSwitch v-model:value="activeSource.telegram.polling" />
                </NFormItem>
                <NFormItem label="连接超时时间">
                  <NInput v-model:value="activeSource.telegram.timeout" placeholder="输入连接超时时间，默认为 30 秒" />
                </NFormItem>
                <NFormItem label="API 地址（可选）">
                  <NInput v-model:value="activeSource.telegram.baseApiUrl" placeholder="默认官方 https://api.telegram.org，可填自建或反代地址" />
                </NFormItem>
                <NFormItem label="代理地址（可选）">
                  <NInput v-model:value="activeSource.telegram.proxy" placeholder="本地代理示例：http://127.0.0.1:7890（仅支持 http/https，留空直连）" />
                </NFormItem>
                <NFormItem label="文件直链代理（可选）">
                  <NInput v-model:value="activeSource.telegram.fileProxyUrl" placeholder="示例：https://tele-proxy.wo58.cn（自动拼 /zl/文件路径，留空用官方直链）" />
                  <p class="proxy-hint">上传仍走 Telegram 原生接口，仅把返回给用户的图片直链改写到该代理，避免暴露 Bot Token</p>
                </NFormItem>
              </template>
              <template v-if="activeSource.type === 'github'">
                <NFormItem label="GitHub 个人访问令牌" required>
                  <NInput v-model:value="activeSource.github.token" type="password" show-password-on="click" placeholder="输入 GitHub 个人访问令牌" />
                </NFormItem>
                <NFormItem label="仓库所有者" required>
                  <NInput v-model:value="activeSource.github.owner" placeholder="输入仓库所有者" />
                </NFormItem>
                <NFormItem label="仓库名称" required>
                  <NInput v-model:value="activeSource.github.repo" placeholder="输入仓库名称" />
                </NFormItem>
                <NFormItem label="分支名称" required>
                  <NInput v-model:value="activeSource.github.branch" placeholder="输入分支名称" />
                </NFormItem>
                <NFormItem label="存储目录" required>
                  <NInput v-model:value="activeSource.github.directory" placeholder="输入存储目录" />
                  <p>Github不允许文件路径以斜杠"/"开头</p>
                </NFormItem>
                <NFormItem label="连接超时时间" required>
                  <NInput v-model:value="activeSource.github.timeout" placeholder="输入连接超时时间，默认为 30 秒" />
                </NFormItem>
                <NFormItem label="重试次数" required>
                  <NInput v-model:value="activeSource.github.retries" placeholder="输入重试次数，默认为 3 次" />
                </NFormItem>
                <NFormItem label="重试间隔时间" required>
                  <NInput v-model:value="activeSource.github.retryAfter" placeholder="输入重试次数，默认为 5 秒" />
                </NFormItem>
                <NFormItem label="开启自定义域名">
                  <NSwitch v-model:value="activeSource.github.customDomain" />
                  <p>开启自定义域名后, 图片可访问状态以Github Pages build状态为准</p>
                </NFormItem>
                <NFormItem v-if="activeSource.github.customDomain" label="是否Github Pages">
                  <NSwitch v-model:value="activeSource.github.isGithubPages" />
                </NFormItem>
                <NFormItem
                  v-if="activeSource.github.customDomain && !activeSource.github.isGithubPages"
                  label="自定义域名"
                  required
                >
                  <NInput v-model:value="activeSource.github.domain" placeholder="输入自定义域名, 例如: https://domain.com" />
                </NFormItem>
                <NFormItem
                  v-if="activeSource.github.customDomain && activeSource.github.isGithubPages"
                  label="Github Pages"
                  required
                >
                  <NInput v-model:value="activeSource.github.githubPages" placeholder="输入Github Pages, 例如: https://user.github.io" />
                </NFormItem>
              </template>
              <NFormItem label="连接测试">
                <NSpace>
                  <NButton type="primary" ghost :loading="testingConnection" @click="handleTestSource">测试当前存储源</NButton>
                  <span class="test-hint">保存前测试凭证与连通性，测试不会保存配置</span>
                </NSpace>
              </NFormItem>
            </template>
          </div>

          <div v-if="activeKeyRef === '5'" class="cfg-group">
            <h3 class="cfg-group-title">鉴黄设置</h3>
            <NFormItem label="鉴黄开关">
              <NSwitch v-model:value="formState.ai.enabled" checked-children="启用" unchecked-children="禁用" />
              <p>设置上传是否需要应用第三方审查，违规的图片会被标记为不健康的图片，或直接被删除。</p>
            </NFormItem>
            <NFormItem label="自动拉黑">
              <NSwitch v-model:value="formState.ai.autoBlack" checked-children="启用" unchecked-children="禁用" />
              <p>该功能需要同步弃用IP设置里的黑名单开关。设置之后用户如果上传违规图片，会被自动列入IP黑名单</p>
            </NFormItem>
            <template v-if="formState.ai.enabled">
              <NFormItem label="图片处理">
                <NRadioGroup v-model:value="formState.ai.action">
                  <NRadio value="reject">标记为不健康</NRadio>
                  <NRadio value="mark">直接删除</NRadio>
                </NRadioGroup>
              </NFormItem>
              <NFormItem label="图片审核">
                <NSelect v-model:value="formState.ai.type" :options="aiTypeOptions" />
              </NFormItem>
              <template v-if="formState.ai.type === 'tencent'">
                <NFormItem label="Endpoint" required>
                  <NInput v-model:value="formState.ai.tencent.endpoint" placeholder="请输入 Endpoint" />
                </NFormItem>
                <NFormItem label="SecretId" required>
                  <NInput v-model:value="formState.ai.tencent.secretId" placeholder="请输入 SecretId" />
                </NFormItem>
                <NFormItem label="SecretKey" required>
                  <NInput v-model:value="formState.ai.tencent.secretKey" type="password" show-password-on="click" placeholder="请输入 SecretKey" />
                </NFormItem>
                <NFormItem label="地域" required>
                  <NInput v-model:value="formState.ai.tencent.region" placeholder="请输入地域节点，例如：ap-beijing" />
                </NFormItem>
                <NFormItem label="场景名称(Biztype名称)">
                  <NInput v-model:value="formState.ai.tencent.bizType" placeholder="业务场景名称，可为空" />
                </NFormItem>
              </template>
              <template v-if="formState.ai.type === 'aliyun'">
                <NFormItem label="AccessKeyId" required>
                  <NInput v-model:value="formState.ai.aliyun.accessKeyId" placeholder="请输入 AccessKeyId" />
                </NFormItem>
                <NFormItem label="AccessKeySecret" required>
                  <NInput v-model:value="formState.ai.aliyun.accessKeySecret" type="password" show-password-on="click" placeholder="请输入 AccessKeySecret" />
                </NFormItem>
                <NFormItem label="地域节点" required>
                  <NInput v-model:value="formState.ai.aliyun.region" placeholder="请输入地域节点，例如：cn-shanghai" />
                </NFormItem>
                <NFormItem label="检测 Service" required>
                  <NInput v-model:value="formState.ai.aliyun.service" placeholder="检测服务规则配置，示例：baselineCheck" />
                </NFormItem>
                <NFormItem label="阈值" required>
                  <NInputNumber v-model:value="formState.ai.aliyun.threshold" :min="1" :max="100" placeholder="取值 1-100" />
                  <p>阈值是指图片违规程度上限，取值 1-100 之间，数值越低审核越严格</p>
                </NFormItem>
              </template>
              <template v-if="formState.ai.type === 'nsfwjs'">
                <NFormItem label="接口地址" required>
                  <NInput v-model:value="formState.ai.nsfwjs.apiUrl" placeholder="请输入接口地址，http(s)://domain.com/classify" />
                </NFormItem>
                <NFormItem label="阈值" required>
                  <NInputNumber v-model:value="formState.ai.nsfwjs.threshold" :min="1" :max="100" placeholder="取值 1-100" />
                  <p>阈值是指图片违规程度上限，取值 1-100 之间，数值越低审核越严格</p>
                </NFormItem>
              </template>
            </template>
          </div>

          <div v-if="activeKeyRef === '6'" class="cfg-group">
            <h3 class="cfg-group-title">上传设置</h3>
            <NFormItem label="允许的上传格式">
              <NSelect v-model:value="formState.upload.allowedFormats" multiple :options="formatOptions" placeholder="选择允许的上传格式" />
            </NFormItem>
            <NFormItem label="拍摄时间回填">
              <NSpace align="center">
                <NButton :loading="capturedBackfilling" @click="handleBackfillCapturedAt">回填拍摄时间</NButton>
                <span v-if="capturedBackfillMsg" class="proxy-hint">{{ capturedBackfillMsg }}</span>
              </NSpace>
              <p>为缺少拍摄时间的存量图片解析 EXIF，本地文件缺失时回退上传时间</p>
            </NFormItem>
            <NFormItem label="感知去重">
              <NSwitch v-model:value="formState.upload.dedupEnabled" checked-children="启用" unchecked-children="禁用" />
              <p>上传新图片时按感知指纹与全库比对，距离不超过阈值则直接复用既有图片（MD5 精确去重始终生效）</p>
            </NFormItem>
            <NFormItem label="判重阈值(0-64)">
              <NInputNumber v-model:value="formState.upload.phashThreshold" :min="0" :max="64" />
              <p>值越小判定越严格，0 表示指纹完全一致才判重，建议 2-4</p>
            </NFormItem>
            <NFormItem label="感知指纹回填">
              <NSpace align="center">
                <NButton :loading="phashBackfilling" @click="handleBackfillPhash">回填历史指纹</NButton>
                <span v-if="phashBackfillMsg" class="proxy-hint">{{ phashBackfillMsg }}</span>
              </NSpace>
              <p>为缺少指纹的存量图片计算感知指纹，使其可参与新上传的判重比对</p>
            </NFormItem>
            <NFormItem label="最大文件大小(MB)">
              <NInputNumber v-model:value="formState.upload.maxSize" :min="1" :max="100" />
            </NFormItem>
            <NFormItem label="最多同时上传图片数量">
              <NInputNumber v-model:value="formState.upload.concurrentUploads" :min="1" />
            </NFormItem>
            <div class="two-col">
              <NFormItem label="最小宽度(px)">
                <NInputNumber v-model:value="formState.upload.minWidth" :min="0" />
              </NFormItem>
              <NFormItem label="最小高度(px)">
                <NInputNumber v-model:value="formState.upload.minHeight" :min="0" />
              </NFormItem>
            </div>
            <div class="two-col">
              <NFormItem label="最大宽度(px)">
                <NInputNumber v-model:value="formState.upload.maxWidth" :min="0" />
              </NFormItem>
              <NFormItem label="最大高度(px)">
                <NInputNumber v-model:value="formState.upload.maxHeight" :min="0" />
              </NFormItem>
            </div>
            <NFormItem label="转换格式">
              <NSelect v-model:value="formState.upload.convertFormat" clearable :options="convertFormatOptions" placeholder="选择转换格式" />
              <p>开启图片压缩时，输出格式跟随此处选择（默认 WEBP）</p>
            </NFormItem>
            <NFormItem label="保留原图">
              <NSwitch v-model:value="formState.upload.keepOriginal" checked-children="开" unchecked-children="关" />
              <p>转换格式时同时保留上传的原始文件，可在图片信息弹窗中打开</p>
            </NFormItem>
            <NFormItem label="图片压缩">
              <NSwitch v-model:value="formState.upload.qualityOpen" checked-children="启用" unchecked-children="禁用" />
            </NFormItem>
            <NFormItem v-if="formState.upload.qualityOpen" label="图片质量">
              <NSlider
                v-model:value="formState.upload.quality"
                :min="1"
                :max="100"
                :marks="{ 1: '1%', 25: '25%', 50: '50%', 75: '75%', 100: '100%' }"
              />
            </NFormItem>
            <NFormItem label="每日上传限制">
              <NInputNumber v-model:value="formState.upload.dailyLimit" :min="0" placeholder="0表示不限制" />
              <p>该功能仅限制已登录用户, 游客模式下无效</p>
            </NFormItem>
            <NFormItem label="文件命名规则">
              <NInput v-model:value="formState.upload.namingRule" placeholder="输入文件命名规则" />
              <NCollapse class="namingRule-collapse">
                <NCollapseItem title="支持的文件命名规则" name="naming">
                  <NDataTable :columns="namingRuleColumns" :data="namingRuleData" size="small" :bordered="false" />
                </NCollapseItem>
              </NCollapse>
            </NFormItem>
          </div>

          <div v-if="activeKeyRef === '7'" class="cfg-group">
            <h3 class="cfg-group-title">IP设置</h3>
            <NFormItem label="黑名单开关">
              <NSwitch v-model:value="formState.ip.enabled" checked-children="启用" unchecked-children="禁用" />
            </NFormItem>
            <NFormItem label="IP黑名单">
              <NInput
                v-model:value="ipBlacklistText"
                type="textarea"
                :rows="4"
                placeholder="每行一个IP地址"
                @update:value="handleIpBlacklistChange"
              />
            </NFormItem>
          </div>

          <div v-if="activeKeyRef === '8'" class="cfg-group">
            <h3 class="cfg-group-title">社会化登录</h3>
            <NFormItem label="启用社会化登录">
              <NSwitch v-model:value="formState.oauth.enabled" checked-children="启用" unchecked-children="禁用" />
            </NFormItem>
            <template v-if="formState.oauth.enabled">
              <NFormItem label="GitHub登录开关">
                <NSwitch v-model:value="formState.oauth.github.enabled" checked-children="启用" unchecked-children="禁用" />
              </NFormItem>
              <template v-if="formState.oauth.github.enabled">
                <NFormItem label="Client ID" required>
                  <NInput v-model:value="formState.oauth.github.clientId" placeholder="输入 GitHub Client ID" />
                </NFormItem>
                <NFormItem label="Client Secret" required>
                  <NInput v-model:value="formState.oauth.github.clientSecret" type="password" show-password-on="click" placeholder="输入 GitHub Client Secret" />
                </NFormItem>
                <NFormItem label="回调地址">
                  <NInput v-model:value="formState.oauth.github.callbackUrl" placeholder="输入回调地址" />
                </NFormItem>
              </template>
              <NFormItem label="Google登录开关">
                <NSwitch v-model:value="formState.oauth.google.enabled" checked-children="启用" unchecked-children="禁用" />
              </NFormItem>
              <template v-if="formState.oauth.google.enabled">
                <NFormItem label="Client ID" required>
                  <NInput v-model:value="formState.oauth.google.clientId" placeholder="输入 Google Client ID" />
                </NFormItem>
                <NFormItem label="Client Secret" required>
                  <NInput v-model:value="formState.oauth.google.clientSecret" type="password" show-password-on="click" placeholder="输入 Google Client Secret" />
                </NFormItem>
                <NFormItem label="回调地址">
                  <NInput v-model:value="formState.oauth.google.callbackUrl" placeholder="输入回调地址" />
                </NFormItem>
              </template>
              <NFormItem label="Linux DO登录开关">
                <NSwitch v-model:value="formState.oauth.linuxdo.enabled" checked-children="启用" unchecked-children="禁用" />
              </NFormItem>
              <template v-if="formState.oauth.linuxdo.enabled">
                <NFormItem label="Client ID" required>
                  <NInput v-model:value="formState.oauth.linuxdo.clientId" placeholder="输入 Linux DO Client ID" />
                </NFormItem>
                <NFormItem label="Client Secret" required>
                  <NInput v-model:value="formState.oauth.linuxdo.clientSecret" type="password" show-password-on="click" placeholder="输入 Linux DO Client Secret" />
                </NFormItem>
                <NFormItem label="回调地址">
                  <NInput v-model:value="formState.oauth.linuxdo.callbackUrl" placeholder="输入回调地址" />
                </NFormItem>
              </template>
            </template>
          </div>

          <div v-if="activeKeyRef === '9'" class="cfg-group">
            <h3 class="cfg-group-title">本地代理</h3>
            <NSpin :show="proxyLoading">
              <div v-if="proxyState">
                <NFormItem label="启用本地代理">
                  <NSwitch v-model:value="proxyState.enabled" checked-children="启用" unchecked-children="禁用" />
                  <span class="proxy-hint">启用后 Telegram 上传默认经本地代理出口；存储源单独填写的代理始终优先</span>
                </NFormItem>
                <NFormItem label="机场订阅地址">
                  <NInput v-model:value="proxyState.subscribeUrl" placeholder="https://example.com/subscribe?token=..." />
                </NFormItem>
                <NFormItem label="代理地址">
                  <NInput v-model:value="proxyState.localAddress" placeholder="http://proxy:7890" />
                </NFormItem>
                <NFormItem label="代理不可用时回退直连">
                  <NSwitch v-model:value="proxyState.fallbackDirect" checked-children="回退" unchecked-children="不回退" />
                </NFormItem>
                <div class="proxy-actions">
                  <NButton type="primary" @click="saveProxy">保存并生效</NButton>
                  <NButton @click="testProxy">出口连通测试</NButton>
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
            </NSpin>
          </div>

          <div v-if="activeKeyRef === '10'" class="cfg-group">
            <h3 class="cfg-group-title">解析设置</h3>
            <p class="parse-hint">
              按链接域名匹配解析服务，命中多条规则时按顺序逐条尝试，全部失败才报错。未命中规则时使用内置解析（小红书专用接口 + 通用解析服务）。
            </p>
            <div v-for="(rule, index) in parseRules" :key="rule.id" class="parse-rule">
              <NInput v-model:value="rule.name" placeholder="名称（如：小红书）" style="width: 140px" />
              <NInput v-model:value="rule.pattern" placeholder="匹配域名，逗号分隔（如 xiaohongshu.com,xhslink）" style="flex: 1" />
              <NSelect v-model:value="rule.type" :options="parseTypeOptions" style="width: 250px" />
              <NInput v-model:value="rule.endpoint" placeholder="解析地址（http/https）" style="flex: 1.2" />
              <NInput v-model:value="rule.username" placeholder="Basic 用户名（可空）" style="width: 130px" />
              <NInput v-model:value="rule.password" placeholder="Basic 密码（可空）" style="width: 130px" />
              <NSwitch v-model:value="rule.enabled" checked-children="启用" unchecked-children="禁用" />
              <NButton size="small" type="error" ghost @click="() => removeParseRule(index)">删除</NButton>
            </div>
            <NButton block dashed @click="addParseRule">新增解析规则</NButton>
          </div>

          <div v-if="activeKeyRef === '11'" class="cfg-group">
            <h3 class="cfg-group-title">Notion 同步</h3>
            <NSpin :show="notionLoading">
              <div v-if="notionState">
                <p class="parse-hint">
                  在 Notion 新建数据库 → 右上角 … → Connections 添加你的 Integration → 按下方清单创建属性列 → 复制数据库 ID 填入并测试连接。通过后新图片将自动同步，管理端图片列表也提供手动单条/批量推送。
                </p>
                <div class="notion-guide">
                  <div class="notion-guide-title">
                    <span>属性列清单</span>
                    <NButton size="small" @click="copyNotionGuide">复制清单</NButton>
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
                <NFormItem label="Integration Token">
                  <NInput
                    v-model:value="notionState.token"
                    type="password"
                    show-password-on="click"
                    placeholder="ntn_ 开头的 Token（已保存时留空保持不变）"
                  />
                </NFormItem>
                <NFormItem label="Database ID">
                  <NInput v-model:value="notionState.databaseId" placeholder="数据库 ID（分享链接 / 后的 32 位字符串）" />
                </NFormItem>
                <NFormItem label="上传成功后自动同步">
                  <NSwitch v-model:value="notionState.enabled" checked-children="启用" unchecked-children="禁用" />
                  <span class="proxy-hint">新图片入库后后台推送，失败可在图片列表批量重试</span>
                </NFormItem>
                <div class="proxy-actions">
                  <NButton type="primary" @click="saveNotion">保存</NButton>
                  <NButton :loading="notionTesting" @click="testNotion">测试连接</NButton>
                  <NButton :loading="notionColumnsCreating" @click="createNotionColumns">自动创建属性列</NButton>
                  <span class="proxy-hint">{{ notionMsg }}</span>
                </div>
                <div v-if="notionState.lastCheckAt" class="proxy-hint">
                  上次校验：{{ formatDate(notionState.lastCheckAt) }}
                  {{ notionState.lastCheckOk ? '（通过）' : notionState.lastCheckOk === false ? `（失败：${notionState.lastCheckError}）` : '（未校验）' }}
                </div>
                <div v-if="notionState.hasToken" class="proxy-hint">当前 Token：{{ notionState.tokenMasked }}</div>
              </div>
            </NSpin>
          </div>

          <div v-if="activeKeyRef === '12'" class="cfg-group">
            <h3 class="cfg-group-title">Google 相册登录态</h3>
            <NSpin :show="gpLoading">
              <div v-if="gpState">
                <p class="parse-hint">
                  抓取私有相册与原图下载需要登录态。推荐在自己的浏览器登录 Google 后导出 Cookie（cookies.txt 或 JSON）粘贴保存；账密登录为兜底，可能触发人机验证。
                </p>
                <NFormItem label="接入模式">
                  <NSelect :value="gpState.mode" :options="gpModeOptions" style="width: 240px" @update:value="(v: string) => (gpState.mode = v)" />
                </NFormItem>
                <NFormItem label="Google 账号">
                  <NInput v-model:value="gpState.email" placeholder="xxx@gmail.com" />
                </NFormItem>
                <NFormItem v-if="gpState.mode === 'password'" label="账号密码">
                  <NInput v-model:value="gpState.password" type="password" show-password-on="click" placeholder="已保存时留空保持不变" />
                </NFormItem>
                <NFormItem v-else label="Cookie">
                  <NInput
                    v-model:value="gpState.cookieText"
                    type="textarea"
                    :rows="5"
                    placeholder="粘贴浏览器导出的 cookies.txt 或 JSON 内容（已保存时留空保持不变）"
                  />
                </NFormItem>
                <NFormItem label="启用注入">
                  <NSwitch v-model:value="gpState.enabled" checked-children="启用" unchecked-children="禁用" />
                  <span class="proxy-hint">启用后抓取网页、下载 Google 图片时携带登录态</span>
                </NFormItem>
                <div class="proxy-actions">
                  <NButton type="primary" @click="saveGooglePhotos">保存</NButton>
                  <NButton :loading="gpTesting" @click="testGooglePhotos">测试登录态</NButton>
                  <NButton tag="a" href="https://accounts.google.com" target="_blank" rel="noopener noreferrer">打开 Google 登录页</NButton>
                  <span class="proxy-hint">{{ gpMsg }}</span>
                </div>
                <div class="proxy-hint">
                  状态：{{ gpStatusLabel }}
                  <template v-if="gpState.lastLoginAt">（{{ formatDate(gpState.lastLoginAt) }}）</template>
                </div>
                <div v-if="gpState.lastError" class="proxy-hint">{{ gpState.lastError }}</div>
                <div v-if="gpState.hasCookie" class="proxy-hint">
                  已保存 Cookie<template v-if="gpState.cookieAt">：{{ formatDate(gpState.cookieAt) }}</template>
                </div>
                <div v-if="gpState.mode === 'password' && gpState.hasPassword" class="proxy-hint">已保存密码</div>
              </div>
            </NSpin>
          </div>
          <div v-if="activeKeyRef === '14'" class="cfg-group">
            <h3 class="cfg-group-title">缩略图设置</h3>
            <p class="parse-hint">
              仅影响页面展示时生成的压缩图，图片文件、数据库记录与相册转存始终保留原图；GIF/SVG 不压缩。
            </p>
            <NFormItem label="启用展示缩略图">
              <NSwitch v-model:value="formState.thumbnail.enabled" checked-children="启用" unchecked-children="禁用" />
              <span class="proxy-hint">关闭后所有页面直接加载原图，流量与加载时间会明显增加</span>
            </NFormItem>
            <NFormItem label="后台小图宽度">
              <NInputNumber v-model:value="formState.thumbnail.smallWidth" :min="64" :max="640" />
              <span class="proxy-hint">像素，用于后台表格、审核弹窗</span>
            </NFormItem>
            <NFormItem label="选择器宽度">
              <NInputNumber v-model:value="formState.thumbnail.selectWidth" :min="96" :max="640" />
              <span class="proxy-hint">像素，用于相册选图、图片条</span>
            </NFormItem>
            <NFormItem label="列表宽度">
              <NInputNumber v-model:value="formState.thumbnail.listWidth" :min="96" :max="1280" />
              <span class="proxy-hint">像素，用于图片广场、网格列表</span>
            </NFormItem>
            <NFormItem label="相册封面宽度">
              <NInputNumber v-model:value="formState.thumbnail.coverWidth" :min="96" :max="1600" />
              <span class="proxy-hint">像素，用于相册封面、动态卡片</span>
            </NFormItem>
            <NFormItem label="详情宽度">
              <NInputNumber v-model:value="formState.thumbnail.detailWidth" :min="160" :max="1920" />
              <span class="proxy-hint">像素，用于相册详情主图</span>
            </NFormItem>
            <NFormItem label="大图宽度">
              <NInputNumber v-model:value="formState.thumbnail.largeWidth" :min="320" :max="1920" />
              <span class="proxy-hint">像素，用于灯箱预览</span>
            </NFormItem>
            <NFormItem label="输出质量">
              <NInputNumber v-model:value="formState.thumbnail.quality" :min="50" :max="85" />
              <span class="proxy-hint">WebP 质量，50-85；数值越低体积越小</span>
            </NFormItem>
          </div>
          <div class="submit-row">
            <NButton type="primary" :loading="submitting" @click="handleSubmit">保存设置</NButton>
          </div>
        </NForm>
      </div>
    </NSpin>

    <NModal v-model:show="smtpTestVisible" preset="card" title="发送测试邮件" style="width: 420px">
      <NForm label-placement="top">
        <NFormItem label="收件邮箱" required>
          <NInput v-model:value="smtpTestEmail" placeholder="输入接收测试邮件的邮箱地址" />
        </NFormItem>
      </NForm>
      <div class="smtp-test-hint">使用当前表单中的 SMTP 配置即时发送，无需先保存。</div>
      <template #footer>
        <NSpace justify="end">
          <NButton @click="smtpTestVisible = false">取消</NButton>
          <NButton type="primary" :loading="smtpTesting" @click="sendSmtpTest">发送</NButton>
        </NSpace>
      </template>
    </NModal>

    <NModal v-model:show="templatePreviewVisible" preset="card" :title="`模板预览 · ${templatePreviewTitle}`" style="width: 640px">
      <div class="tpl-preview-subject">主题：{{ templatePreviewSubject }}</div>
      <div v-if="templatePreviewHtml" class="tpl-preview-body" v-html="templatePreviewHtml"></div>
      <div v-else class="smtp-test-hint">该类型未自定义模板，发送时将使用内置默认内容。</div>
    </NModal>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, watch } from 'vue';
import type { DataTableColumns } from 'naive-ui';
import { useMessage } from 'naive-ui';
import { useRoute } from 'vue-router';
import axios from '@/stores/axios';
import AdminPageHeader from '@/components/common/admin-page-header.vue';
import { useUserStore } from '@/stores/user';
import { imageStoreType, resolveImageUrl, formatDate } from '@/stores/formatDate';

const message = useMessage();
const userStore = useUserStore();

const loading = ref(false);
const submitting = ref(false);
const ipBlacklistText = ref('');
const activeKeyRef = ref<string | number>('1');

// 左侧分组导航（与模板中 cfg-group 的 name 一一对应）
const configGroups = [
  { name: '1', title: '站点设置' },
  { name: '2', title: 'SMTP 设置' },
  { name: '13', title: '注册设置' },
  { name: '3', title: '水印设置' },
  { name: '4', title: '存储设置' },
  { name: '5', title: '鉴黄设置' },
  { name: '6', title: '上传设置' },
  { name: '7', title: 'IP 设置' },
  { name: '8', title: '社会化登录' },
  { name: '9', title: '本地代理' },
  { name: '10', title: '解析设置' },
  { name: '11', title: 'Notion 同步' },
  { name: '12', title: 'Google 相册登录态' },
  { name: '14', title: '缩略图设置' }
];

const imageStoreArray = Object.entries(imageStoreType)
  .filter(([key]) => key !== 'get')
  .map(([value, label]) => ({ value, label: String(label) }));

const formState = ref<Record<string, any>>({
  site: {},
  registration: { enabled: true, mode: 'verify_code' },
  smtp: { templates: { register: { subject: '', body: '' }, reset: { subject: '', body: '' }, changeEmail: { subject: '', body: '' }, albumNotify: { subject: '', body: '' }, test: { subject: '', body: '' } } },
  notify: { reviewEmails: '' },
  upload: {},
  storage: { sources: [], defaultSourceId: '' },
  thumbnail: { enabled: true, smallWidth: 160, selectWidth: 240, listWidth: 480, coverWidth: 640, detailWidth: 960, largeWidth: 1600, quality: 72 },
  watermark: { image: {}, text: {} },
  ip: { blacklist: [] },
  ai: {},
  oauth: {},
  parse: { rules: [] }
});

const registrationModeOptions = [
  { label: '直接注册（无需验证码）', value: 'direct' },
  { label: '邮箱验证码注册', value: 'verify_code' },
  { label: '邀请码注册', value: 'invite_code' }
];

// 邮件模板类型：key 与后端 Config.smtp.templates 一一对应，vars 为该类型允许的变量
const templateTabs = [
  { key: 'register', label: '注册', subject: '注册账号 - {siteTitle}', vars: ['{code}', '{siteTitle}', '{siteUrl}', '{link}', '{date}', '{year}'] },
  { key: 'reset', label: '找回密码', subject: '找回密码 - {siteTitle}', vars: ['{code}', '{siteTitle}', '{siteUrl}', '{link}', '{date}', '{year}'] },
  { key: 'changeEmail', label: '修改邮箱', subject: '修改邮箱 - {siteTitle}', vars: ['{code}', '{siteTitle}', '{siteUrl}', '{link}', '{date}', '{year}'] },
  { key: 'albumNotify', label: '相册通知', subject: '{action} - {albumName}', vars: ['{action}', '{albumName}', '{body}', '{extra}', '{siteTitle}', '{siteUrl}', '{link}', '{date}', '{year}'] },
  { key: 'test', label: '测试邮件', subject: 'SMTP 测试邮件 - {siteTitle}', vars: ['{siteTitle}', '{siteUrl}', '{link}', '{date}', '{year}'] }
];

const templateTab = ref('register');
// 后端带出的内置默认模板（主题/正文留空时的发送内容），用于预览回退
const smtpDefaults = ref<Record<string, { subject?: string; body?: string }>>({});
const savingSmtp = ref(false);
const savingRegistration = ref(false);
const templatePreviewVisible = ref(false);
const templatePreviewTitle = ref('');
const templatePreviewSubject = ref('');
const templatePreviewHtml = ref('');

// 预览用样例变量（与后端发送时注入的变量集保持一致）
const TEMPLATE_SAMPLE_VARS: Record<string, string> = {
  code: '123456',
  siteTitle: '演示站点',
  siteUrl: 'https://example.com',
  link: 'https://example.com/login',
  date: '2026/10/12 12:00:00',
  year: '2026',
  action: '新的访问申请',
  albumName: '示例相册',
  body: '用户 <strong>demo</strong> 申请加入你的相册 <strong>示例相册</strong>',
  extra: '<p>留言：这是一条留言</p>'
};

// 保存前校验模板变量：未知占位符仅提示不阻断（发送时后端保留字面量）
const validateTemplates = (): string[] => {
  const warnings: string[] = [];
  const templates = formState.value.smtp?.templates || {};
  for (const tab of templateTabs) {
    const tpl = templates[tab.key];
    if (!tpl) continue;
    const text = `${tpl.subject || ''}\n${tpl.body || ''}`;
    const allowed = new Set(tab.vars.map(v => v.slice(1, -1)));
    const found = text.match(/\{([a-zA-Z][a-zA-Z0-9_]*)\}/g) || [];
    for (const raw of new Set(found)) {
      if (!allowed.has(raw.slice(1, -1))) warnings.push(`「${tab.label}」含未知变量 ${raw}`);
    }
  }
  return warnings;
};

const previewTemplate = (key: string) => {
  const tab = templateTabs.find(t => t.key === key);
  if (!tab) return;
  const tpl = formState.value.smtp?.templates?.[key] || {};
  const defaults = smtpDefaults.value[key] || {};
  const replaceVars = (s: string) =>
    s.replace(/\{([a-zA-Z][a-zA-Z0-9_]*)\}/g, (m: string, name: string) => TEMPLATE_SAMPLE_VARS[name] ?? m);
  const subject = tpl.subject || defaults.subject || '';
  const body = tpl.body || defaults.body || '';
  templatePreviewTitle.value = tab.label;
  templatePreviewSubject.value = replaceVars(subject);
  templatePreviewHtml.value = replaceVars(body);
  templatePreviewVisible.value = true;
};

const resetTemplate = (key: string) => {
  const templates = formState.value.smtp.templates;
  templates[key] = { subject: '', body: '' };
  message.info('已清空，发送时将使用内置默认模板');
};

const saveSmtp = async () => {
  savingSmtp.value = true;
  try {
    const { data } = await axios.put('/api/admin/config', {
      smtp: formState.value.smtp,
      notify: formState.value.notify
    });
    const warnings = validateTemplates();
    if (warnings.length) message.warning(warnings.join('；'));
    message.success(data.message);
    if (userStore.config) {
      userStore.config = { ...userStore.config, smtp: { enabled: !!formState.value.smtp?.enabled } };
    }
  } catch (error: any) {
    message.error(error.response?.data?.error || '保存 SMTP 设置失败');
  } finally {
    savingSmtp.value = false;
  }
};

const saveRegistration = async () => {
  savingRegistration.value = true;
  try {
    const { data } = await axios.put('/api/admin/config', {
      registration: formState.value.registration
    });
    message.success(data.message);
    if (userStore.config) {
      userStore.config = { ...userStore.config, registration: { ...formState.value.registration } };
    }
  } catch (error: any) {
    message.error(error.response?.data?.error || '保存注册设置失败');
  } finally {
    savingRegistration.value = false;
  }
};

const secureOptions = [
  { label: '无', value: 'none' },
  { label: 'SSL', value: 'ssl' },
  { label: 'TLS', value: 'tls' }
];

const positionOptions = [
  { label: '左上', value: 'top-left' },
  { label: '右上', value: 'top-right' },
  { label: '左下', value: 'bottom-left' },
  { label: '右下', value: 'bottom-right' },
  { label: '居中', value: 'center' }
];

const aiTypeOptions = [
  { label: '腾讯云', value: 'tencent' },
  { label: '阿里云', value: 'aliyun' },
  { label: 'NsfwJs', value: 'nsfwjs' }
];

const formatOptions = [
  { label: 'JPG', value: 'jpg' },
  { label: 'JPEG', value: 'jpeg' },
  { label: 'PNG', value: 'png' },
  { label: 'GIF', value: 'gif' },
  { label: 'WEBP', value: 'webp' },
  { label: 'MP4', value: 'mp4' },
  { label: 'MOV', value: 'mov' }
];

const convertFormatOptions = [
  { label: '不转换', value: '' },
  { label: 'JPEG', value: 'jpeg' },
  { label: 'PNG', value: 'png' },
  { label: 'WEBP', value: 'webp' }
];

const ftpModeOptions = [
  { label: 'FTP_BINARY', value: 'binary' },
  { label: 'FTP_ASCII', value: 'ascii' }
];

const webdavAuthOptions = [
  { label: 'Auto', value: 'auto' },
  { label: 'Basic', value: 'basic' },
  { label: 'Digest', value: 'digest' },
  { label: 'Ntlm', value: 'ntlm' }
];

const parseTypeOptions = [
  { label: '专用接口（POST JSON + form 回退）', value: 'jxapi' },
  { label: '通用解析服务（GET ?url=）', value: 'ichq' }
];

const parseRules = computed(() => formState.value.parse?.rules || []);

const addParseRule = () => {
  if (!Array.isArray(formState.value.parse?.rules)) {
    formState.value.parse = { ...formState.value.parse, rules: [] };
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
  });
};

const removeParseRule = (index: number | string) => {
  formState.value.parse?.rules?.splice(Number(index), 1);
};

const activeSourceId = ref('');
const activeSource = computed(() =>
  formState.value.storage?.sources?.find((s: any) => s.id === activeSourceId.value) || null
);

const sourceOptions = computed(() =>
  (formState.value.storage?.sources || []).map((s: any) => ({
    label: `${s.name}（${storageTypeLabel(s.type)}${s.enabled ? '' : '，已停用'}）`,
    value: s.id
  }))
);

const storageTypeLabel = (type: string) => imageStoreArray.find(item => item.value === type)?.label || type;

const onSourceChange = () => {
  ensureActiveSourceCfg();
};

const ensureActiveSourceCfg = () => {
  const source = activeSource.value as any;
  if (source && !source[source.type]) {
    source[source.type] = {};
  }
  if (source && source.type === 'telegram') {
    if (source.telegram.proxy === undefined) source.telegram.proxy = '';
    if (source.telegram.baseApiUrl === undefined) source.telegram.baseApiUrl = '';
    if (source.telegram.fileProxyUrl === undefined) source.telegram.fileProxyUrl = '';
  }
};

const addStorageSource = () => {
  const sources = formState.value.storage.sources;
  const id = `src_${Date.now().toString(36)}${Math.random().toString(36).slice(2, 8)}`;
  sources.push({
    id,
    name: `存储源${sources.length + 1}`,
    type: 'local',
    enabled: true,
    local: { path: '/' }
  });
  activeSourceId.value = id;
};

const removeStorageSource = () => {
  const storage = formState.value.storage;
  if (storage.sources.length <= 1) return;
  const index = storage.sources.findIndex((s: any) => s.id === activeSourceId.value);
  if (index === -1) return;
  const removedId = storage.sources[index].id;
  storage.sources.splice(index, 1);
  if (storage.defaultSourceId === removedId) {
    storage.defaultSourceId = storage.sources[0].id;
  }
  activeSourceId.value = (storage.sources[index] || storage.sources[index - 1]).id;
};

const handleDefaultSourceChange = async (sourceId: string) => {
  try {
    const { data } = await axios.patch('/api/admin/config/default-source', { sourceId });
    formState.value.storage.defaultSourceId = data.source.id;
    message.success(`默认存储源已切换为「${data.source.name}」，即时生效`);
  } catch (error: any) {
    message.error(error.response?.data?.error || '切换默认存储源失败');
  }
};

const testingConnection = ref(false);

const handleTestSource = async () => {
  const source = activeSource.value;
  if (!source) return;
  testingConnection.value = true;
  try {
    const { data } = await axios.post('/api/admin/storage/test', { source });
    if (data.success) {
      message.success(`连接成功：${data.message}`);
    } else {
      message.error(`连接失败：${data.error}`);
    }
  } catch (error: any) {
    message.error(error.response?.data?.error || '连接测试请求失败');
  } finally {
    testingConnection.value = false;
  }
};

interface NamingRuleRow {
  variable: string;
  description: string;
  example: string;
}

const namingRuleColumns: DataTableColumns<NamingRuleRow> = [
  { title: '变量', key: 'variable', width: 120 },
  { title: '说明', key: 'description', width: 200 },
  { title: '示例', key: 'example', minWidth: 220 }
];

const namingRuleData: NamingRuleRow[] = [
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
];

const fetchConfig = async () => {
  loading.value = true;
  try {
    const { data } = await axios.post('/api/admin/config');
    const { ip } = data;
    smtpDefaults.value = data.smtpDefaults || {};
    delete data.smtpDefaults;
    if (!Array.isArray(data.parse?.rules)) {
      data.parse = { ...data.parse, rules: [] };
    }
    if (!data.notify) {
      data.notify = { reviewEmails: '' };
    }
    // 注册设置：后端未返回时按旧 site 字段回退
    if (!data.registration || typeof data.registration !== 'object') {
      data.registration = {
        enabled: data.site?.register !== false,
        mode: data.site?.inviteCodeRequired ? 'invite_code' : 'verify_code'
      };
    }
    // 邮件模板：保证 5 类模板结构完整，供 v-model 直接绑定
    if (!data.smtp || typeof data.smtp !== 'object') data.smtp = {};
    if (!data.smtp.templates || typeof data.smtp.templates !== 'object') data.smtp.templates = {};
    for (const tab of templateTabs) {
      const tpl = data.smtp.templates[tab.key];
      if (!tpl || typeof tpl !== 'object') {
        data.smtp.templates[tab.key] = { subject: '', body: '' };
      } else {
        tpl.subject = typeof tpl.subject === 'string' ? tpl.subject : '';
        tpl.body = typeof tpl.body === 'string' ? tpl.body : '';
      }
    }
    if (!data.thumbnail || typeof data.thumbnail !== 'object') {
      data.thumbnail = { enabled: true, smallWidth: 160, selectWidth: 240, listWidth: 480, coverWidth: 640, detailWidth: 960, largeWidth: 1600, quality: 72 };
    }
    if (!Array.isArray(data.storage?.sources) || data.storage.sources.length === 0) {
      const type = data.storage?.type || 'local';
      data.storage = {
        ...data.storage,
        sources: [{ id: 'src_default', name: '默认存储', type, enabled: true, [type]: data.storage?.[type] || {} }],
        defaultSourceId: 'src_default'
      };
    }
    formState.value = data;
    activeSourceId.value = data.storage.defaultSourceId || data.storage.sources[0].id;
    ipBlacklistText.value = (ip.blacklist || []).join('\n');
  } catch {
    message.error('获取配置失败');
  } finally {
    loading.value = false;
  }
};

const handleWatermarkCustom = async ({ file, onFinish, onError }: any) => {
  try {
    const formData = new FormData();
    formData.append('image', file.file);
    const { data } = await axios.post('/api/admin/upload-watermark', formData);
    formState.value.watermark.image.path = data.path;
    message.success('水印图片上传成功');
    onFinish();
  } catch {
    message.error('水印图片上传失败');
    onError();
  }
};

const handleIpBlacklistChange = (value: string) => {
  formState.value.ip.blacklist = value
    .split('\n')
    .map((line: string) => line.trim())
    .filter((line: string) => line);
};

const proxyState = ref<any>(null);
const proxyLoading = ref(false);
const proxyTestMsg = ref('');

const loadProxy = async () => {
  proxyLoading.value = true;
  try {
    const { data } = await axios.get('/api/admin/proxy-config');
    proxyState.value = data.proxy;
  } catch {
    message.error('获取代理配置失败');
  } finally {
    proxyLoading.value = false;
  }
};

const saveProxy = async () => {
  proxyLoading.value = true;
  try {
    const { data } = await axios.put('/api/admin/proxy-config', proxyState.value);
    message.success(data.warning ? `${data.message}（${data.warning}）` : data.message);
    await loadProxy();
  } catch (error: any) {
    message.error(error.response?.data?.error || '代理配置保存失败');
  } finally {
    proxyLoading.value = false;
  }
};

const testProxy = async () => {
  proxyLoading.value = true;
  proxyTestMsg.value = '';
  try {
    const { data } = await axios.post('/api/admin/proxy/test');
    proxyTestMsg.value = data.message;
    message.success(data.message);
    if (proxyState.value) proxyState.value.lastTestResult = data.result;
  } catch (error: any) {
    proxyTestMsg.value = error.response?.data?.error || '代理探测失败';
    message.error(proxyTestMsg.value);
  } finally {
    proxyLoading.value = false;
  }
};

const capturedBackfilling = ref(false);
const capturedBackfillMsg = ref('');
const handleBackfillCapturedAt = async () => {
  capturedBackfilling.value = true;
  capturedBackfillMsg.value = '';
  try {
    const { data } = await axios.post('/api/admin/images/backfill-captured-at');
    capturedBackfillMsg.value = `完成：共 ${data.processed} 张，EXIF ${data.fromExif} 张，回退上传时间 ${data.fromUpload} 张`;
    message.success(capturedBackfillMsg.value);
  } catch (error: any) {
    capturedBackfillMsg.value = error.response?.data?.error || '回填失败';
    message.error(capturedBackfillMsg.value);
  } finally {
    capturedBackfilling.value = false;
  }
};

const phashBackfilling = ref(false);
const phashBackfillMsg = ref('');
const handleBackfillPhash = async () => {
  phashBackfilling.value = true;
  phashBackfillMsg.value = '';
  try {
    const { data } = await axios.post('/api/admin/images/backfill-phash', {}, { timeout: 600000 });
    phashBackfillMsg.value = `完成：回填 ${data.processed} 张（本地 ${data.fromLocal}，远端 ${data.fromRemote}），跳过无源文件 ${data.skipped} 张，失败 ${data.failed} 张`;
    message.success(phashBackfillMsg.value);
  } catch (error: any) {
    phashBackfillMsg.value = error.response?.data?.error || '回填失败';
    message.error(phashBackfillMsg.value);
  } finally {
    phashBackfilling.value = false;
  }
};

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
];

const notionState = ref<any>(null);
const notionLoading = ref(false);
const notionTesting = ref(false);
const notionMsg = ref('');
const notionColumnsCreating = ref(false);

const createNotionColumns = async () => {
  notionColumnsCreating.value = true;
  notionMsg.value = '';
  try {
    const { data } = await axios.post('/api/admin/notion/create-columns', {}, { timeout: 60000 });
    notionMsg.value = data.message || '属性列已齐全';
    message.success(notionMsg.value);
    await loadNotion();
  } catch (error: any) {
    notionMsg.value = error.response?.data?.error || '创建属性列失败';
    message.error(notionMsg.value);
  } finally {
    notionColumnsCreating.value = false;
  }
};

const loadNotion = async () => {
  notionLoading.value = true;
  try {
    const { data } = await axios.get('/api/admin/notion-config');
    notionState.value = { token: '', ...data };
  } catch {
    message.error('获取 Notion 配置失败');
  } finally {
    notionLoading.value = false;
  }
};

const saveNotion = async () => {
  notionLoading.value = true;
  notionMsg.value = '';
  try {
    const payload: Record<string, unknown> = { enabled: !!notionState.value.enabled };
    if (notionState.value.token) payload.token = notionState.value.token;
    if (notionState.value.databaseId) payload.databaseId = notionState.value.databaseId;
    const { data } = await axios.put('/api/admin/notion-config', payload);
    notionMsg.value = data.message;
    message.success(data.message);
    await loadNotion();
  } catch (error: any) {
    notionMsg.value = error.response?.data?.error || '保存失败';
    message.error(notionMsg.value);
  } finally {
    notionLoading.value = false;
  }
};

const testNotion = async () => {
  notionTesting.value = true;
  notionMsg.value = '';
  try {
    const payload: Record<string, unknown> = {};
    if (notionState.value.token) payload.token = notionState.value.token;
    if (notionState.value.databaseId) payload.databaseId = notionState.value.databaseId;
    const { data } = await axios.post('/api/admin/notion/test', payload);
    notionMsg.value = data.message;
    message.success(data.message);
    await loadNotion();
  } catch (error: any) {
    notionMsg.value = error.response?.data?.error || '测试失败';
    message.error(notionMsg.value);
  } finally {
    notionTesting.value = false;
  }
};

const copyNotionGuide = async () => {
  const text = NOTION_COLUMNS.map(col => `${col.name}\t${col.type}`).join('\n');
  try {
    await navigator.clipboard.writeText(text);
    message.success('属性列清单已复制');
  } catch {
    message.error('复制失败，请手动选择表格文本');
  }
};

const gpState = ref<any>(null);
const gpLoading = ref(false);
const gpTesting = ref(false);
const gpMsg = ref('');

const gpModeOptions = [
  { label: 'Cookie 导入（推荐）', value: 'cookie' },
  { label: '账密自动登录（兜底）', value: 'password' }
];

const gpStatusLabel = computed(() => {
  const status = gpState.value?.status || '';
  const map: Record<string, string> = {
    ok: '有效',
    invalid: 'Cookie 失效',
    challenge: '需要人机验证',
    login_failed: '登录失败'
  };
  return map[status] || '未测试';
});

const loadGooglePhotos = async () => {
  gpLoading.value = true;
  try {
    const { data } = await axios.get('/api/admin/google-photos-config');
    gpState.value = { password: '', cookieText: '', ...data };
  } catch {
    message.error('获取 Google 相册配置失败');
  } finally {
    gpLoading.value = false;
  }
};

const gpPayload = () => {
  const state = gpState.value;
  const payload: Record<string, unknown> = { mode: state.mode, email: state.email || '' };
  if (state.mode === 'password') {
    if (state.password) payload.password = state.password;
  } else if (String(state.cookieText || '').trim()) {
    payload.cookieText = state.cookieText;
  }
  return payload;
};

const saveGooglePhotos = async () => {
  gpLoading.value = true;
  gpMsg.value = '';
  try {
    const payload = { enabled: !!gpState.value.enabled, ...gpPayload() };
    const { data } = await axios.put('/api/admin/google-photos-config', payload);
    gpMsg.value = data.message;
    message.success(data.message);
    await loadGooglePhotos();
  } catch (error: any) {
    gpMsg.value = error.response?.data?.error || '保存失败';
    message.error(gpMsg.value);
  } finally {
    gpLoading.value = false;
  }
};

const testGooglePhotos = async () => {
  gpTesting.value = true;
  gpMsg.value = '';
  try {
    const { data } = await axios.post('/api/admin/google-photos/test', gpPayload(), { timeout: 70000 });
    gpMsg.value = data.message || '登录态有效';
    message.success(gpMsg.value);
    await loadGooglePhotos();
  } catch (error: any) {
    gpMsg.value = error.response?.data?.error || '测试失败';
    message.error(gpMsg.value);
  } finally {
    gpTesting.value = false;
  }
};

// SMTP 测试发送：使用当前表单值即时校验连通性（无需先保存）
const smtpTestVisible = ref(false);
const smtpTesting = ref(false);
const smtpTestEmail = ref('');

const openSmtpTest = () => {
  smtpTestEmail.value = '';
  smtpTestVisible.value = true;
};

const sendSmtpTest = async () => {
  const email = smtpTestEmail.value.trim();
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
    message.error('请输入正确的收件邮箱');
    return;
  }
  smtpTesting.value = true;
  try {
    await axios.post('/api/admin/smtp/test', { smtp: formState.value.smtp, email });
    smtpTestVisible.value = false;
    message.success('测试邮件已发送，请到收件箱查收');
  } catch (error: any) {
    message.error(error?.response?.data?.error || '测试邮件发送失败');
  } finally {
    smtpTesting.value = false;
  }
};

const handleSubmit = async () => {
  submitting.value = true;
  try {
    const { data } = await axios.put('/api/admin/config', formState.value);
    const { site, upload, ai, oauth } = formState.value;
    userStore.config = JSON.parse(JSON.stringify({
      site,
      upload,
      registration: formState.value.registration,
      ai: { enabled: ai.enabled },
      oauth: {
        enabled: oauth.enabled,
        github: { enabled: oauth.github.enabled },
        google: { enabled: oauth.google.enabled },
        linuxdo: { enabled: oauth.linuxdo.enabled }
      }
    }));
    const warnings = validateTemplates();
    if (warnings.length) message.warning(warnings.join('；'));
    message.success(data.message);
  } catch (error: any) {
    message.error(error.response?.data?.error || '保存配置失败');
  } finally {
    submitting.value = false;
  }
};

watch(activeKeyRef, newValue => {
  userStore.activeKey = String(newValue || '1');
});

onMounted(() => {
  activeKeyRef.value = userStore.activeKey || '1';
  const group = String(useRoute().query.group || '').trim();
  if (group) {
    // 归一化：忽略大小写与空格（如 "SMTP设置" 匹配 "SMTP 设置"）
    const norm = (s: string) => s.replace(/\s+/g, '').toLowerCase();
    const target = norm(group);
    const matched = configGroups.find(
      g =>
        g.name === group ||
        norm(g.title) === target ||
        norm(g.title).includes(target) ||
        target.includes(norm(g.title))
    );
    if (matched) activeKeyRef.value = matched.name;
  }
  fetchConfig();
  loadProxy();
  loadNotion();
  loadGooglePhotos();
});
</script>

<style scoped>
.config-container {
  padding: 24px;
}

.cfg-layout {
  display: flex;
  gap: 20px;
  align-items: flex-start;
}

.cfg-nav {
  position: sticky;
  top: 12px;
  display: flex;
  flex-direction: column;
  flex: none;
  width: 180px;
  gap: 4px;
  padding: 8px;
  background: rgba(128, 128, 128, 0.12);
  border-radius: 8px;
}

.cfg-nav-item {
  display: block;
  width: 100%;
  padding: 8px 12px;
  font-size: 14px;
  text-align: left;
  color: inherit;
  background: transparent;
  border: none;
  border-radius: 6px;
  cursor: pointer;
  transition: background-color 0.2s;
}

.cfg-nav-item:hover {
  background: rgba(128, 128, 128, 0.18);
}

.cfg-nav-item.active {
  color: rgb(var(--primary-color, 22 113 255));
  font-weight: 600;
  background: rgba(22, 119, 255, 0.12);
}

.cfg-main {
  flex: 1;
  min-width: 0;
}

.cfg-group {
  padding: 4px 0 8px;
}

.cfg-group-title {
  margin: 0 0 16px;
  font-size: 16px;
  font-weight: 600;
}

.cfg-hint {
  display: block;
  color: var(--stb-text-3);
  font-size: 12px;
  line-height: 1.7;
  margin: 0 0 14px;
}

.cfg-subsection {
  margin-top: 18px;
  padding-top: 16px;
  border-top: 1px solid rgba(128, 128, 128, 0.25);
}

.cfg-subsection-title {
  margin: 0 0 6px;
  font-size: 14px;
  font-weight: 600;
}

.cfg-var-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}

.cfg-var-hint {
  color: var(--stb-text-3);
  font-size: 12px;
  word-break: break-all;
}

.cfg-group-actions {
  display: flex;
  justify-content: flex-end;
  margin-top: 16px;
  padding-top: 14px;
  border-top: 1px dashed rgba(128, 128, 128, 0.3);
}

.tpl-preview-subject {
  margin-bottom: 10px;
  font-weight: 600;
  word-break: break-all;
}

.tpl-preview-body {
  max-height: 360px;
  overflow: auto;
  padding: 12px;
  border: 1px solid rgba(128, 128, 128, 0.3);
  border-radius: 6px;
  font-size: 13px;
  line-height: 1.7;
}

@media (max-width: 768px) {
  .cfg-layout {
    flex-direction: column;
  }

  .cfg-nav {
    position: static;
    width: 100%;
    flex-direction: row;
    overflow-x: auto;
  }

  .cfg-nav-item {
    flex: none;
    width: auto;
    white-space: nowrap;
  }
}

.proxy-actions {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 8px;
}

.proxy-hint {
  color: var(--stb-text-3);
  font-size: 12px;
  margin-left: 8px;
}

.parse-hint {
  color: var(--stb-text-3);
  font-size: 13px;
}

.notion-guide {
  margin-bottom: 14px;
  border: 1px solid var(--stb-border-soft);
  border-radius: 6px;
  padding: 10px 12px;
  background: var(--stb-surface-soft);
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
  border: 1px solid var(--stb-border-soft);
  padding: 4px 8px;
  text-align: left;
}

.notion-table th {
  background: var(--stb-surface-soft);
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
  color: var(--stb-text-3);
  font-size: 13px;
}

.namingRule-collapse {
  margin-top: 10px;
}

.two-col {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 0 16px;
}

.submit-row {
  margin-top: 16px;
}

.smtp-test-hint {
  font-size: 12px;
  color: var(--stb-text-3);
  margin-top: 4px;
}
</style>
