<template>
  <div class="albums">
    <AdminPageHeader
      eyebrow="ALBUMS"
      title="相册管理"
      description="管理用户相册、可见权限与分享链接"
    />
    <NTabs v-model:value="activeTab" type="line" class="album-tabs">
      <NTabPane name="list" tab="相册列表">
        <div class="search-area">
          <NInput
            v-model:value="userName"
            clearable
            placeholder="输入用户名搜索"
            class="search-input"
            @update:value="onSearchChange"
            @keyup.enter="fetchAlbums"
          />
          <div class="name-group">
            <NSelect
              v-model:value="permission"
              :options="searchPermissionOptions"
              class="permission-select"
              @update:value="fetchAlbums"
            />
            <NInput
              v-model:value="name"
              clearable
              placeholder="输入相册名称"
              @update:value="onSearchChange"
              @keyup.enter="fetchAlbums"
            />
          </div>
          <NButton type="primary" @click="showCreateModal">新建相册</NButton>
          <NButton @click="showWebCreateModal">网页创建相册</NButton>
          <NButton @click="showDomainHelp">域名说明</NButton>
          <NButton @click="openZipImport(null)">导入压缩包</NButton>
        </div>

        <NDataTable
          :columns="columns"
          :data="albums"
          :loading="loading"
          :row-key="(row: AlbumRow) => row._id"
          :scroll-x="1500"
          size="small"
        />
        <div class="pagination">
          <NPagination
            v-model:page="current"
            v-model:page-size="limit"
            :item-count="total"
            show-size-picker
            :page-sizes="[10, 20, 50]"
            @update:page="fetchAlbums"
            @update:page-size="onPageSizeChange"
          />
        </div>
      </NTabPane>

      <NTabPane name="users" tab="相册用户">
        <div class="users-toolbar">
          <NInput
            v-model:value="memberSearch"
            clearable
            placeholder="搜索用户名"
            style="width: 200px"
          />
          <NSelect
            v-model:value="selectedAlbumId"
            filterable
            clearable
            class="album-select"
            placeholder="选择相册，管理其私域白名单成员"
            :options="albumOptions"
            @update:value="loadWhitelist"
          />
        </div>
        <template v-if="selectedAlbumId">
          <div class="whitelist-add">
            <NInput
              v-model:value="whitelistUsername"
              clearable
              placeholder="输入用户名，加入该相册白名单"
              @keyup.enter="addWhitelist"
            />
            <NButton type="primary" :loading="whitelistSaving" @click="addWhitelist">加入白名单</NButton>
          </div>
          <NDataTable
            :columns="whitelistColumns"
            :data="whitelistRows"
            :loading="whitelistLoading"
            :row-key="(row: WhitelistRow) => row._id"
            size="small"
          />
          <p class="form-hint">白名单仅对私域相册生效；用户加入白名单后，其待审批的访问申请会自动通过。</p>
        </template>
        <template v-else>
          <NDataTable
            :columns="memberColumns"
            :data="filteredMembers"
            :loading="membersLoading"
            :row-key="(row: MemberRow) => row._id"
            :scroll-x="760"
            size="small"
          />
          <p class="form-hint">
            默认展示全部相册的白名单成员；点击所属相册标签上的移除图标可将该用户移出对应相册。
            清空上方相册选择可回到全量视图，选择某个相册可单独管理其白名单。
          </p>
        </template>
      </NTabPane>

      <NTabPane name="images" tab="相册图片">
        <div class="users-toolbar">
          <NSelect
            v-model:value="selectedAlbumId"
            filterable
            clearable
            class="album-select"
            placeholder="选择相册以管理其图片"
            :options="albumOptions"
            @update:value="onImageAlbumChange"
          />
          <NButton size="small" :disabled="!selectedAlbumId" @click="fetchAlbumImages()">刷新</NButton>
          <NButton size="small" @click="openZipImport(selectedAlbumId)">导入压缩包</NButton>
          <template v-if="selectedAlbumId && selectedImageIds.length">
            <NButton size="small" type="primary" @click="openBatchMove">移动到相册</NButton>
            <NDropdown trigger="click" :options="batchActionOptions" @select="handleBatchAction">
              <NButton size="small">批量操作（{{ selectedImageIds.length }}）</NButton>
            </NDropdown>
          </template>
        </div>

        <template v-if="selectedAlbumId">
          <NSpin :show="imagesLoading">
            <NDataTable
              v-model:checked-row-keys="selectedImageIds"
              :columns="albumImageColumns"
              :data="albumImages"
              :loading="imagesLoading"
              :row-key="(row: AlbumImageRow) => row._id"
              :scroll-x="960"
              size="small"
            />
            <div class="pagination">
              <NPagination
                v-model:page="imagePage"
                :page-size="imagePageSize"
                :item-count="imageTotal"
                show-size-picker
                :page-sizes="[10, 20, 50]"
                @update:page="fetchAlbumImages"
              />
            </div>
            <NEmpty
              v-if="!imagesLoading && !albumImages.length"
              description="该相册暂无图片"
              style="margin-top: 24px"
            />
          </NSpin>
        </template>
        <NEmpty v-else description="请先选择一个相册" style="margin-top: 24px" />

        <NModal
          v-model:show="imageEdit.open"
          preset="card"
          title="编辑图片"
          style="width: 520px"
        >
          <NForm label-placement="left" label-width="80">
            <NFormItem label="备注">
              <NInput
                v-model:value="imageEdit.remarks"
                type="textarea"
                :rows="3"
                placeholder="输入图片备注"
              />
            </NFormItem>
            <NFormItem label="标签">
              <NSelect
                v-model:value="imageEdit.tags"
                multiple
                filterable
                tag
                placeholder="输入标签后回车"
                :options="imageEdit.tags.map(t => ({ label: t, value: t }))"
              />
            </NFormItem>
          </NForm>
          <template #footer>
            <NSpace justify="end">
              <NButton @click="imageEdit.open = false">取消</NButton>
              <NButton type="primary" :loading="imageEdit.saving" @click="saveImageEdit">保存</NButton>
            </NSpace>
          </template>
        </NModal>

        <NModal
          v-model:show="batchMove.open"
          preset="card"
          title="移动到相册"
          style="width: 460px"
        >
          <NSelect
            v-model:value="batchMove.target"
            filterable
            placeholder="选择目标相册"
            :options="moveTargetOptions"
          />
          <template #footer>
            <NSpace justify="end">
              <NButton @click="batchMove.open = false">取消</NButton>
              <NButton
                type="primary"
                :disabled="!batchMove.target"
                :loading="batchMove.saving"
                @click="confirmBatchMove"
              >
                确定移动（{{ selectedImageIds.length }} 张）
              </NButton>
            </NSpace>
          </template>
        </NModal>
      </NTabPane>

      <NTabPane name="review" tab="审核">
        <div class="review-section">
          <div class="review-head">
            <span class="section-subtitle">游客上传审核</span>
            <NSelect
              v-model:value="uploadStatus"
              class="status-select"
              :options="reviewStatusOptions"
              @update:value="onUploadStatusChange"
            />
          </div>
          <NDataTable
            :columns="uploadColumns"
            :data="uploadRows"
            :loading="uploadLoading"
            :row-key="(row: TouristImageRow) => row._id"
            :scroll-x="920"
            size="small"
          />
          <div class="pagination">
            <NPagination
              v-model:page="uploadPage"
              v-model:page-size="uploadLimit"
              :item-count="uploadTotal"
              show-size-picker
              :page-sizes="[10, 20, 50]"
              @update:page="fetchUploads"
              @update:page-size="onUploadPageSizeChange"
            />
          </div>
        </div>

        <div class="review-section">
          <div class="review-head">
            <span class="section-subtitle">访问申请审批</span>
            <NSelect
              v-model:value="requestStatus"
              class="status-select"
              :options="reviewStatusOptions"
              @update:value="onRequestStatusChange"
            />
          </div>
          <NDataTable
            :columns="requestColumns"
            :data="requestRows"
            :loading="requestLoading"
            :row-key="(row: AccessRequestRow) => row._id"
            :scroll-x="860"
            size="small"
          />
          <div class="pagination">
            <NPagination
              v-model:page="requestPage"
              v-model:page-size="requestLimit"
              :item-count="requestTotal"
              show-size-picker
              :page-sizes="[10, 20, 50]"
              @update:page="fetchRequests"
              @update:page-size="onRequestPageSizeChange"
            />
          </div>
        </div>
      </NTabPane>

      <NTabPane name="duplicates" tab="重复上传">
        <div class="review-section">
          <div class="review-head">
            <span class="section-subtitle">重复图片归属决策</span>
            <NSelect
              v-model:value="duplicateStatus"
              class="status-select"
              :options="duplicateStatusOptions"
              @update:value="onDuplicateStatusChange"
            />
          </div>
          <NDataTable
            :columns="duplicateColumns"
            :data="duplicateRows"
            :loading="duplicateLoading"
            :row-key="(row: DuplicateRow) => row._id"
            :scroll-x="1100"
            size="small"
          />
          <div class="pagination">
            <NPagination
              v-model:page="duplicatePage"
              v-model:page-size="duplicateLimit"
              :item-count="duplicateTotal"
              show-size-picker
              :page-sizes="[10, 20, 50]"
              @update:page="fetchDuplicates"
              @update:page-size="onDuplicatePageSizeChange"
            />
          </div>
        </div>
      </NTabPane>
    </NTabs>

    <NModal
      v-model:show="modalVisible"
      preset="card"
      :title="modalType === 'create' ? '新建相册' : '编辑相册'"
      class="album-modal"
    >
      <NForm ref="formRef" :model="albumForm" :rules="formRules" label-placement="top">
        <NFormItem v-if="modalType === 'create'" label="用户" path="userId">
          <NSelect
            v-model:value="albumForm.userId"
            filterable
            remote
            clearable
            placeholder="可直接下拉选择，或输入搜索"
            :options="userOptions"
            :loading="userSearchLoading"
            @search="searchUser"
          />
        </NFormItem>
        <NFormItem label="相册名称" path="name">
          <NInput v-model:value="albumForm.name" placeholder="请输入相册名称" />
        </NFormItem>
        <NFormItem label="域名后缀">
          <div class="web-create-row">
            <NInput
              v-model:value="albumForm.domainSlug"
              placeholder="例如 xc001，留空不启用"
              clearable
            >
              <template v-if="albumBaseDomain" #prefix>{{ albumBaseDomain }}/</template>
            </NInput>
            <NButton @click="generateSlug">随机生成</NButton>
            <NButton v-if="albumBaseDomain && albumForm.domainSlug" @click="openDomainPreview">预览</NButton>
          </div>
          <div class="form-hint">
            <template v-if="albumBaseDomain">
              完整地址：https://{{ albumBaseDomain }}/{{ albumForm.domainSlug || '后缀' }}，仅支持 3-32 位小写字母、数字、连字符。
            </template>
            <template v-else>
              尚未配置相册主域名，请先到「站点设置」填写相册主域名。
            </template>
          </div>
        </NFormItem>
        <NFormItem v-if="modalType === 'create' && webCreate" label="从网页获取名称">
          <div class="web-create-row">
            <NInput v-model:value="webCreateUrl" placeholder="输入网页地址，抓取标题作为相册名称" clearable />
            <NButton :loading="webTitleLoading" @click="fetchWebTitle">抓取标题</NButton>
          </div>
        </NFormItem>
        <NFormItem label="权限" path="permission">
          <NSelect v-model:value="albumForm.permission" :options="permissionOptions" />
        </NFormItem>
        <NFormItem
          v-if="albumForm.permission === 'restricted'"
          :label="modalType === 'edit' ? '访问密码（留空保持不变）' : '访问密码'"
        >
          <div class="web-create-row">
            <NInput
              v-model:value="albumForm.accessPassword"
              type="password"
              show-password-on="click"
              :placeholder="
                clearPassword
                  ? '密码已清除，保存后生效'
                  : modalType === 'edit'
                    ? '设置或修改访问密码，留空保持不变'
                    : '私域访问密码（可选）'
              "
            />
            <NButton v-if="modalType === 'edit' && !clearPassword" @click="onClearPassword">清除密码</NButton>
          </div>
          <div class="form-hint">访客可凭密码解锁，也可由相册主审批或加入白名单</div>
        </NFormItem>
        <NFormItem v-if="modalType === 'edit'" label="游客上传">
          <div class="web-create-row" style="align-items: center">
            <NSwitch v-model:value="albumForm.allowTouristUpload" />
            <span class="form-hint" style="margin-top: 0">开启后游客可向该相册上传图片，进入审核队列</span>
          </div>
        </NFormItem>
        <NFormItem v-if="modalType === 'edit' && editCover?.thumb" label="当前封面">
          <div class="web-create-row" style="align-items: center">
            <img
              :src="displayImageUrl(userStore.config?.site?.url as string, editCover.thumb || editCover.url, thumbWidth('cover'))"
              class="cover-preview"
              alt="cover"
            />
            <NButton size="small" type="error" quaternary @click="removeAlbumCover">移除封面</NButton>
          </div>
        </NFormItem>
      </NForm>
      <template #footer>
        <NSpace justify="end">
          <NButton @click="modalVisible = false">取消</NButton>
          <NButton type="primary" :loading="saving" @click="handleModalOk">确定</NButton>
        </NSpace>
      </template>
    </NModal>

    <NModal v-model:show="rejectVisible" preset="card" title="拒绝游客上传" class="album-modal">
      <NForm label-placement="top">
        <NFormItem label="拒绝原因（可选，将邮件通知上传者）">
          <NInput
            v-model:value="rejectReason"
            type="textarea"
            :rows="3"
            placeholder="填写拒绝原因，例如：内容不符合相册主题"
          />
        </NFormItem>
      </NForm>
      <template #footer>
        <NSpace justify="end">
          <NButton @click="rejectVisible = false">取消</NButton>
          <NButton
            type="primary"
            :loading="rejectTarget !== null && actingId === rejectTarget._id"
            @click="confirmReject"
          >
            确认拒绝
          </NButton>
        </NSpace>
      </template>
    </NModal>

    <NModal
      v-model:show="zipModalVisible"
      preset="card"
      title="导入压缩包"
      class="album-modal"
      style="width: 540px"
    >
      <div class="zip-form">
        <NSelect
          v-model:value="zipTargetAlbum"
          filterable
          clearable
          :disabled="zipAsIndependent"
          :options="albumOptions"
          placeholder="选择目标相册（留空将按压缩包名自动创建相册）"
        />
        <NCheckbox v-model:checked="zipAsIndependent">
          作为独立图片导入（不关联相册）
        </NCheckbox>
        <NButton
          type="primary"
          :disabled="zipImportVisible && (zipImportStatus === 'pending' || zipImportStatus === 'processing')"
          @click="openZipPicker"
        >
          选择 .zip 文件
        </NButton>
        <input ref="zipFileRef" type="file" hidden accept=".zip" @change="onZipChange" />
      </div>
      <p class="form-hint">压缩包内的图片将导入所选相册；留空时按压缩包文件名自动创建相册（重名会提示选择去向）；已有任务进行中时会自动恢复其进度。</p>

      <div v-if="zipImportVisible" class="zip-progress-card">
        <div class="zip-progress-head">
          <NTag :type="zipTagType" size="small">{{ zipImportStatusText }}</NTag>
          <span class="zip-counts">
            <span v-if="zipImportCounts.imported">成功 {{ zipImportCounts.imported }}</span>
            <span v-if="zipImportCounts.md5Hits">
              秒传 {{ zipImportCounts.md5Hits }}
              <template v-if="zipImportCounts.md5Linked || zipImportCounts.md5Unlinked">
                （已关联 {{ zipImportCounts.md5Linked || 0 }} / 未关联 {{ zipImportCounts.md5Unlinked || 0 }}）
              </template>
            </span>
            <span v-if="zipImportCounts.phashHits">去重 {{ zipImportCounts.phashHits }}</span>
            <span v-if="zipImportCounts.skippedNonImage">非图片 {{ zipImportCounts.skippedNonImage }}</span>
            <span v-if="zipImportCounts.skippedTooLarge">超限 {{ zipImportCounts.skippedTooLarge }}</span>
            <span v-if="zipImportCounts.skippedUnsafe">不安全 {{ zipImportCounts.skippedUnsafe }}</span>
            <span v-if="zipImportCounts.failed">失败 {{ zipImportCounts.failed }}</span>
          </span>
        </div>
        <NProgress :percentage="zipImportPercent" :status="zipProgressStatus" />
        <div v-if="zipImportStatus === 'failed'" class="zip-error-line">{{ zipImportFailureReason }}</div>
        <div v-if="zipImportErrors.length" class="zip-error-list">
          <div v-for="(err, idx) in zipImportErrors" :key="idx" class="zip-error-line">{{ err }}</div>
        </div>
        <div v-if="zipImportLogs.length" class="zip-log-list">
          <div class="zip-log-head">
            <span>处理日志</span>
            <span class="zip-log-count">{{ zipImportLogs.length }} 条</span>
          </div>
          <div class="zip-log-scroll">
            <div v-for="(log, idx) in zipImportLogs" :key="idx" class="zip-log-line">
              <NTag :type="zipLogTagType(log.action)" size="tiny">{{ zipLogActionText(log.action) }}</NTag>
              <span class="zip-log-name">{{ log.name || '-' }}</span>
              <span class="zip-log-reason">{{ log.reason }}</span>
            </div>
          </div>
        </div>
      </div>

      <template #footer>
        <NSpace justify="end">
          <NButton @click="zipModalVisible = false">关闭</NButton>
        </NSpace>
      </template>
    </NModal>

    <NModal v-model:show="zipDupVisible" preset="card" title="同名相册" class="album-modal" style="width: 440px">
      <div class="zip-dup-hint">已存在同名相册「{{ zipDupName }}」，请选择本次导入方式：</div>
      <NRadioGroup v-model:value="zipDupChoice" class="zip-dup-options">
        <NRadio value="existing">导入到已有同名相册</NRadio>
        <NRadio value="rename">以新名称创建相册（{{ zipDupNewName }}）</NRadio>
        <NRadio value="independent">导入为独立图片</NRadio>
      </NRadioGroup>
      <template #footer>
        <NSpace justify="end">
          <NButton @click="zipDupCancel">取消</NButton>
          <NButton type="primary" :loading="zipDupConfirming" @click="zipDupConfirm">确认导入</NButton>
        </NSpace>
      </template>
    </NModal>

    <AlbumWebImport
      v-model:open="webImport.open"
      :album-id="webImport.id"
      :album-name="webImport.name"
      :initial-url="webImport.initialUrl"
      :initial-data="webImport.initialData"
      @imported="fetchAlbums"
    />
  </div>
</template>

<script setup lang="tsx">
import { computed, h, onMounted, onUnmounted, ref, reactive, watch } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { NButton, NTag, NSpace, NDropdown } from 'naive-ui';
import type { FormInst, FormRules, DataTableColumns, SelectOption } from 'naive-ui';
import { useMessage, useDialog } from 'naive-ui';
import type { AxiosRequestConfig } from 'axios';
import axios from '@/stores/axios';
import { formatDate, resolveImageUrl, copyText } from '@/stores/formatDate';
import { displayImageUrl, encodeAlbumId, thumbWidth } from '@/stores/url';
import { useUserStore } from '@/stores/user';
import AlbumWebImport from '@/components/AlbumWebImport.vue';
import AdminPageHeader from '@/components/common/admin-page-header.vue';
import qs from 'qs';

interface AlbumUser {
  _id: string;
  username: string;
}

interface AlbumCover {
  _id?: string;
  thumb?: string;
  url?: string;
}

interface AlbumRow {
  _id: string;
  name: string;
  user: AlbumUser;
  permission: string;
  domainSlug?: string | null;
  imageCount: number;
  createdAt?: string;
  updatedAt?: string;
  allowTouristUpload?: boolean;
  viewCount?: number;
  followerCount?: number;
  coverImage?: AlbumCover | string | null;
  coverFallback?: AlbumCover | null;
}

const openAlbumShare = (row: AlbumRow) => {
  const ownerId = row.user?._id;
  if (!ownerId) {
    window.$message?.warning('该相册缺少所属用户，无法打开分享页');
    return;
  }
  window.open(`/user/${ownerId}/album/${row._id}`, '_blank');
};

const message = useMessage();
const dialog = useDialog();
const userStore = useUserStore();
const albumBaseDomain = computed(() =>
  String((userStore.config?.site as unknown as Record<string, unknown> | undefined)?.albumDomain || '')
    .trim()
    .toLowerCase()
    .replace(/^https?:\/\//, '')
    .replace(/\/.*$/, '')
);

const generateSlug = () => {
  const chars = 'abcdefghijkmnpqrstuvwxyz23456789';
  let slug = '';
  for (let i = 0; i < 8; i += 1) slug += chars[Math.floor(Math.random() * chars.length)];
  albumForm.value.domainSlug = slug;
};

const openDomainPreview = () => {
  if (!albumBaseDomain.value || !albumForm.value.domainSlug) return;
  window.open(`https://${albumBaseDomain.value}/${albumForm.value.domainSlug}`, '_blank');
};
const router = useRouter();

const albums = ref<AlbumRow[]>([]);
const loading = ref(false);
const saving = ref(false);
const modalVisible = ref(false);
const modalType = ref<'create' | 'edit'>('create');
const formRef = ref<FormInst | null>(null);
const userSearchLoading = ref(false);
const userOptions = ref<SelectOption[]>([]);

const userName = ref('');
const name = ref('');
const permission = ref<string | null>(null);

const current = ref(1);
const total = ref(0);
const limit = ref(10);

const albumForm = ref({
  _id: '',
  userId: null as string | null,
  name: '',
  permission: 'private',
  accessPassword: '',
  allowTouristUpload: false,
  domainSlug: ''
});

const clearPassword = ref(false);
const editCover = ref<AlbumCover | null>(null);

const formRules: FormRules = {
  userId: [{ required: true, message: '请选择用户', trigger: ['change'] }],
  name: [{ required: true, message: '请输入相册名称', trigger: ['blur', 'input'] }],
  permission: [{ required: true, message: '请选择权限', trigger: ['change'] }]
};

const permissionOptions = [
  { label: '公开', value: 'public' },
  { label: '私有', value: 'private' },
  { label: '私域', value: 'restricted' }
];

const searchPermissionOptions = [{ label: '全部', value: '' }, ...permissionOptions];

const permissionLabel = (value: string) =>
  ({ public: '公开', private: '私有', restricted: '私域' } as Record<string, string>)[value] || value;

const webCreate = ref(false);
const webCreateUrl = ref('');
const webTitleLoading = ref(false);
const webFetchResult = ref<{ url: string; title: string; screenshot: string; images: unknown[] } | null>(null);
const webImport = reactive({ open: false, id: '', name: '', initialUrl: '', initialData: undefined as Record<string, any> | undefined });

const columns = computed<DataTableColumns<AlbumRow>>(() => [
  {
    title: '相册名称',
    key: 'name',
    minWidth: 140,
    render: row =>
      h(
        'a',
        {
          style: 'color:#2080f0;cursor:pointer;',
          onClick: () => openAlbumShare(row)
        },
        row.name || '—'
      )
  },
  { title: '所属用户', key: 'user', minWidth: 100, render: row => row.user?.username || '' },
  {
    title: '封面',
    key: 'cover',
    minWidth: 70,
    render: row => {
      const cover =
        row.coverImage && typeof row.coverImage === 'object' ? row.coverImage : row.coverFallback;
      const thumb = cover?.thumb;
      return thumb
        ? h('img', {
            src: displayImageUrl(userStore.config?.site?.url as string, thumb, thumbWidth('small')),
            style: {
              width: '44px',
              height: '44px',
              objectFit: 'cover',
              borderRadius: '4px',
              display: 'block'
            },
            alt: 'cover'
          })
        : '-';
    }
  },
  {
    title: '权限',
    key: 'permission',
    minWidth: 80,
    render: row => {
      const color = row.permission === 'public' ? 'success' : row.permission === 'restricted' ? 'warning' : 'default';
      return h(NTag, { size: 'small', bordered: false, type: color as any }, () => permissionLabel(row.permission));
    }
  },
  {
    title: '域名后缀',
    key: 'domainSlug',
    minWidth: 200,
    render: row => {
      if (!row.domainSlug) return '-';
      const text = albumBaseDomain.value ? `${albumBaseDomain.value}/${row.domainSlug}` : row.domainSlug;
      return h(NTag, { size: 'small', bordered: false, type: 'info' }, () => text);
    }
  },
  { title: '图片数量', key: 'imageCount', minWidth: 90, sorter: (a, b) => a.imageCount - b.imageCount },
  {
    title: '游客上传',
    key: 'allowTouristUpload',
    minWidth: 80,
    render: row =>
      h(
        NTag,
        { size: 'small', bordered: false, type: row.allowTouristUpload ? 'success' : 'default' },
        () => (row.allowTouristUpload ? '开' : '关')
      )
  },
  { title: '浏览量', key: 'viewCount', minWidth: 80, render: row => String(row.viewCount ?? 0) },
  { title: '关注数', key: 'followerCount', minWidth: 80, render: row => String(row.followerCount ?? 0) },
  { title: '创建时间', key: 'createdAt', minWidth: 150, render: row => formatDate(row.createdAt) },
  { title: '最后修改时间', key: 'updatedAt', minWidth: 150, render: row => formatDate(row.updatedAt) },
  {
    title: '操作',
    key: 'actions',
    fixed: 'right',
    minWidth: 300,
    render: row =>
      h(NSpace, { size: 4 }, () => [
        h(
          NButton,
          {
            size: 'tiny',
            quaternary: true,
            onClick: () => openAlbumShare(row)
          },
          () => '查看'
        ),
        ...(row.permission !== 'private'
          ? [
              h(
                NButton,
                {
                  size: 'tiny',
                  quaternary: true,
                  onClick: (e: MouseEvent) =>
                    copyText(e, `${userStore.config?.site?.url}/a/${encodeAlbumId(row._id)}`)
                },
                () => '分享'
              )
            ]
          : []),
        h(
          NButton,
          {
            size: 'tiny',
            quaternary: true,
            onClick: () => router.push({ path: '/', query: { album: row._id } })
          },
          () => '上传到此相册'
        ),
        h(NButton, { size: 'tiny', quaternary: true, type: 'primary', onClick: () => showEditModal(row) }, () => '编辑'),
        h(
          NButton,
          { size: 'tiny', quaternary: true, onClick: () => router.push(`/albums/${row._id}/manage`) },
          () => '管理'
        ),
        h(NButton, { size: 'tiny', quaternary: true, onClick: () => openWebImport(row) }, () => '网页导入'),
        h(
          NButton,
          { size: 'tiny', quaternary: true, type: 'error', onClick: () => showConfirm(row) },
          () => '删除'
        )
      ])
  }
]);

const fetchAlbums = async () => {
  loading.value = true;
  try {
    const { data } = await axios.post('/api/admin/albums', qs.stringify({
      page: current.value,
      limit: limit.value,
      name: name.value,
      username: userName.value,
      permission: permission.value || ''
    }));
    albums.value = data.albums || [];
    total.value = data.total || 0;
  } catch (error: any) {
    message.error(error?.response?.data?.error || '获取相册列表失败');
  } finally {
    loading.value = false;
  }
};

const onSearchChange = () => {
  if (!userName.value && !name.value) fetchAlbums();
};

// ===== 页签：相册列表 / 相册用户 / 审核 =====
const activeTab = ref<'list' | 'users' | 'images' | 'review' | 'duplicates'>('list');

// ---- 相册用户（私域白名单） ----
interface WhitelistRow {
  _id: string;
  username: string;
}

interface MemberAlbumRef {
  albumId: string;
  albumName: string;
}

interface MemberRow {
  _id: string;
  username: string;
  albumCount: number;
  albums: MemberAlbumRef[];
}

const albumOptions = ref<{ label: string; value: string }[]>([]);
const selectedAlbumId = ref<string | null>(null);
const whitelistRows = ref<WhitelistRow[]>([]);
const whitelistLoading = ref(false);
const whitelistSaving = ref(false);
const whitelistUsername = ref('');

const members = ref<MemberRow[]>([]);
const membersLoading = ref(false);
const memberSearch = ref('');

const filteredMembers = computed<MemberRow[]>(() => {
  const kw = memberSearch.value.trim().toLowerCase();
  if (!kw) return members.value;
  return members.value.filter(m => m.username.toLowerCase().includes(kw));
});

const loadAllMembers = async () => {
  membersLoading.value = true;
  try {
    const { data } = await axios.get('/api/admin/whitelist-members');
    members.value = data.members || [];
  } catch (error: any) {
    message.error(error?.response?.data?.error || '获取白名单成员失败');
  } finally {
    membersLoading.value = false;
  }
};

const removeMemberAlbum = (row: MemberRow, album: MemberAlbumRef) => {
  dialog.warning({
    title: '移出白名单',
    content: `确定将 ${row.username} 移出相册「${album.albumName}」的白名单吗？`,
    positiveText: '确定',
    negativeText: '取消',
    onPositiveClick: async () => {
      try {
        await axios.delete(`/api/auth/albums/${album.albumId}/whitelist/${row._id}`);
        message.success('已移出白名单');
        await loadAllMembers();
      } catch (error: any) {
        message.error(error?.response?.data?.error || '移除失败');
      }
    }
  });
};

const loadAlbumOptions = async () => {
  try {
    const { data } = await axios.post('/api/admin/albums', qs.stringify({
      page: 1,
      limit: 100,
      name: '',
      username: '',
      permission: ''
    }));
    albumOptions.value = (data.albums || []).map((a: AlbumRow) => ({
      label: `${a.name}（${a.user?.username || '未知用户'}）`,
      value: a._id
    }));
  } catch (error: any) {
    message.error(error?.response?.data?.error || '获取相册选项失败');
  }
};

const loadWhitelist = async (id: string | null) => {
  if (!id) {
    whitelistRows.value = [];
    return;
  }
  whitelistLoading.value = true;
  try {
    const { data } = await axios.get(`/api/auth/albums/${id}`);
    whitelistRows.value = data.album?.whitelist || [];
  } catch (error: any) {
    message.error(error?.response?.data?.error || '获取白名单失败');
  } finally {
    whitelistLoading.value = false;
  }
};

const addWhitelist = async () => {
  if (!selectedAlbumId.value) return;
  const username = whitelistUsername.value.trim();
  if (!username) {
    message.warning('请输入用户名');
    return;
  }
  whitelistSaving.value = true;
  try {
    await axios.post(`/api/auth/albums/${selectedAlbumId.value}/whitelist`, { username });
    message.success('已加入白名单');
    whitelistUsername.value = '';
    loadWhitelist(selectedAlbumId.value);
    loadAllMembers();
  } catch (error: any) {
    message.error(error?.response?.data?.error || '加入白名单失败');
  } finally {
    whitelistSaving.value = false;
  }
};

const removeWhitelist = (row: WhitelistRow) => {
  if (!selectedAlbumId.value) return;
  dialog.warning({
    title: '移出白名单',
    content: `确定将 ${row.username} 移出该相册白名单吗？`,
    positiveText: '确定',
    negativeText: '取消',
    onPositiveClick: async () => {
      try {
        await axios.delete(`/api/auth/albums/${selectedAlbumId.value}/whitelist/${row._id}`);
        message.success('已移出白名单');
        loadWhitelist(selectedAlbumId.value);
        loadAllMembers();
      } catch (error: any) {
        message.error(error?.response?.data?.error || '移除失败');
      }
    }
  });
};

const whitelistColumns = computed<DataTableColumns<WhitelistRow>>(() => [
  { title: '用户名', key: 'username', minWidth: 160 },
  {
    title: '用户 ID',
    key: '_id',
    minWidth: 240,
    render: row => h('span', { class: 'mono-id' }, row._id)
  },
  {
    title: '操作',
    key: 'actions',
    width: 100,
    render: row =>
      h(
        NButton,
        { size: 'tiny', quaternary: true, type: 'error', onClick: () => removeWhitelist(row) },
        () => '移除'
      )
  }
]);

const memberColumns = computed<DataTableColumns<MemberRow>>(() => [
  { title: '用户名', key: 'username', width: 140 },
  {
    title: '所属相册',
    key: 'albums',
    minWidth: 320,
    render: row =>
      h(NSpace, { size: 4, wrap: true }, () =>
        row.albums.map(album =>
          h(
            NTag,
            {
              size: 'small',
              key: album.albumId,
              closable: true,
              onClose: () => removeMemberAlbum(row, album)
            },
            () => album.albumName
          )
        )
      )
  },
  { title: '相册数', key: 'albumCount', width: 80, align: 'center' },
  {
    title: '用户 ID',
    key: '_id',
    minWidth: 240,
    render: row => h('span', { class: 'mono-id' }, row._id)
  }
]);

// ---- 相册图片（第 4 页签：单图增删改查 + 批量操作） ----
interface AlbumImageRow {
  _id: string;
  name: string;
  url: string;
  thumb?: string;
  remarks?: string;
  tags?: string[];
  isPublic?: boolean;
  date?: string;
  createdAt?: string;
}

const albumImages = ref<AlbumImageRow[]>([]);
const imagesLoading = ref(false);
const imagePage = ref(1);
const imagePageSize = ref(10);
const imageTotal = ref(0);
const selectedImageIds = ref<string[]>([]);

const imageEdit = reactive({
  open: false,
  id: '',
  remarks: '',
  tags: [] as string[],
  saving: false
});

const batchMove = reactive({
  open: false,
  target: null as string | null,
  saving: false
});

const batchActionOptions = [
  { label: '移出相册', key: 'remove-album' },
  { label: '设为公开', key: 'public' },
  { label: '设为私密', key: 'private' },
  { label: '删除', key: 'delete' }
];

const rowActionOptions = [
  { label: '设为封面', key: 'cover' },
  { label: '移出相册', key: 'remove-album' },
  { label: '设为公开', key: 'public' },
  { label: '设为私密', key: 'private' },
  { label: '删除', key: 'delete' }
];

const moveTargetOptions = computed(() =>
  albumOptions.value.filter(opt => opt.value !== selectedAlbumId.value)
);

const fetchAlbumImages = async () => {
  if (!selectedAlbumId.value) {
    albumImages.value = [];
    imageTotal.value = 0;
    selectedImageIds.value = [];
    return;
  }
  imagesLoading.value = true;
  try {
    const { data } = await axios.post(
      '/api/admin/images',
      qs.stringify({
        page: imagePage.value,
        limit: imagePageSize.value,
        albumId: selectedAlbumId.value
      })
    );
    albumImages.value = data.images || [];
    imageTotal.value = data.total || 0;
    const visibleIds = new Set(albumImages.value.map(row => row._id));
    selectedImageIds.value = selectedImageIds.value.filter(id => visibleIds.has(id));
  } catch (error: any) {
    message.error(error?.response?.data?.error || '获取相册图片失败');
  } finally {
    imagesLoading.value = false;
  }
};

const onImageAlbumChange = () => {
  imagePage.value = 1;
  selectedImageIds.value = [];
  fetchAlbumImages();
};

const refreshAfterImageChange = () => {
  fetchAlbumImages();
  fetchAlbums();
};

const runBatch = async (action: string, ids: string[]) => {
  if (!ids.length) {
    message.warning('请先选择图片');
    return;
  }
  try {
    const { data } = await axios.post('/api/admin/images/batch', { action, ids });
    message.success(`已处理 ${data.affected || 0} 张图片`);
    selectedImageIds.value = selectedImageIds.value.filter(id => !ids.includes(id));
    refreshAfterImageChange();
  } catch (error: any) {
    message.error(error?.response?.data?.error || '批量操作失败');
  }
};

const confirmDeleteImages = (ids: string[]) => {
  if (!ids.length) {
    message.warning('请先选择图片');
    return;
  }
  dialog.warning({
    title: '删除图片',
    content: `确定删除选中的 ${ids.length} 张图片吗？删除后不可恢复。`,
    positiveText: '确定',
    negativeText: '取消',
    onPositiveClick: async () => {
      await runBatch('delete', ids);
    }
  });
};

const handleBatchAction = (key: string) => {
  const ids = [...selectedImageIds.value];
  if (key === 'delete') {
    confirmDeleteImages(ids);
    return;
  }
  runBatch(key, ids);
};

const openBatchMove = () => {
  if (!selectedImageIds.value.length) {
    message.warning('请先选择图片');
    return;
  }
  batchMove.target = null;
  batchMove.open = true;
};

const confirmBatchMove = async () => {
  if (!batchMove.target) return;
  batchMove.saving = true;
  try {
    const { data } = await axios.post('/api/admin/images/batch', {
      action: 'move',
      ids: [...selectedImageIds.value],
      targetAlbumId: batchMove.target
    });
    message.success(`已移动 ${data.affected || 0} 张图片`);
    batchMove.open = false;
    selectedImageIds.value = [];
    refreshAfterImageChange();
  } catch (error: any) {
    message.error(error?.response?.data?.error || '移动失败');
  } finally {
    batchMove.saving = false;
  }
};

const openImageEdit = (row: AlbumImageRow) => {
  imageEdit.id = row._id;
  imageEdit.remarks = row.remarks || '';
  imageEdit.tags = [...(row.tags || [])];
  imageEdit.open = true;
};

const saveImageEdit = async () => {
  imageEdit.saving = true;
  try {
    await axios.patch(`/api/admin/images/${imageEdit.id}`, {
      remarks: imageEdit.remarks,
      tags: imageEdit.tags
    });
    message.success('图片已更新');
    imageEdit.open = false;
    fetchAlbumImages();
  } catch (error: any) {
    message.error(error?.response?.data?.error || '保存失败');
  } finally {
    imageEdit.saving = false;
  }
};

const setAlbumCover = async (row: AlbumImageRow) => {
  if (!selectedAlbumId.value) return;
  try {
    await axios.put(`/api/admin/albums/${selectedAlbumId.value}`, { coverImage: row._id });
    message.success('已设为相册封面');
    fetchAlbums();
  } catch (error: any) {
    message.error(error?.response?.data?.error || '设置封面失败');
  }
};

const handleRowAction = (row: AlbumImageRow, key: string) => {
  if (key === 'cover') {
    setAlbumCover(row);
    return;
  }
  if (key === 'delete') {
    confirmDeleteImages([row._id]);
    return;
  }
  runBatch(key, [row._id]);
};

const albumImageColumns = computed<DataTableColumns<AlbumImageRow>>(() => [
  { type: 'selection' },
  {
    title: '缩略图',
    key: 'thumb',
    width: 80,
    render: row =>
      h('img', {
        src: displayImageUrl(userStore.config?.site?.url || '', row.thumb || row.url, thumbWidth('small')),
        style: 'width:56px;height:56px;object-fit:cover;border-radius:4px;cursor:pointer;'
      })
  },
  {
    title: '名称 / 备注',
    key: 'name',
    minWidth: 220,
    ellipsis: { tooltip: true },
    render: row =>
      h('div', {}, [
        h('div', {}, row.name || '—'),
        row.remarks
          ? h('div', { style: 'font-size:12px;color:var(--stb-text-3);' }, row.remarks)
          : null
      ])
  },
  {
    title: '标签',
    key: 'tags',
    width: 170,
    render: row =>
      h(NSpace, { size: 4, wrap: true }, () =>
        (row.tags || []).map(tag => h(NTag, { size: 'tiny' }, () => tag))
      )
  },
  {
    title: '公开状态',
    key: 'isPublic',
    width: 90,
    render: row =>
      h(
        NTag,
        { size: 'small', type: row.isPublic === false ? 'warning' : 'success' },
        () => (row.isPublic === false ? '私密' : '公开')
      )
  },
  {
    title: '创建时间',
    key: 'date',
    width: 160,
    render: row => formatDate(row.date || row.createdAt)
  },
  {
    title: '操作',
    key: 'actions',
    fixed: 'right',
    width: 150,
    render: row =>
      h(NSpace, { size: 4 }, () => [
        h(
          NButton,
          { size: 'tiny', quaternary: true, type: 'primary', onClick: () => openImageEdit(row) },
          () => '编辑'
        ),
        h(
          NDropdown,
          { trigger: 'click', options: rowActionOptions, onSelect: (key: string) => handleRowAction(row, key) },
          { default: () => h(NButton, { size: 'tiny', quaternary: true }, () => '更多') }
        )
      ])
  }
]);

// ---- 审核：游客上传 + 访问申请 ----
interface TouristImageRow {
  _id: string;
  name: string;
  thumb?: string;
  url: string;
  status: string;
  uploaderEmail?: string;
  createdAt?: string;
  album: { _id?: string; name?: string; user?: { username?: string } } | null;
}

interface AccessRequestRow {
  _id: string;
  message?: string;
  status: string;
  createdAt?: string;
  user: { _id?: string; username?: string };
  album: { _id?: string; name?: string } | null;
}

interface DuplicateRow {
  _id: string;
  status: string;
  dedupType?: string;
  uploaderEmail?: string;
  createdAt?: string;
  image: {
    _id?: string;
    name?: string;
    thumb?: string;
    url?: string;
    status?: string;
    album?: { _id?: string; name?: string; user?: { username?: string } } | null;
  } | null;
  targetAlbum: { _id?: string; name?: string; user?: { username?: string } } | null;
  sourceAlbum?: { name?: string } | null;
}

const reviewStatusOptions = [
  { label: '待审核', value: 'pending' },
  { label: '已通过', value: 'approved' },
  { label: '已拒绝', value: 'rejected' },
  { label: '全部', value: 'all' }
];

const statusTagType = (status: string) =>
  (status === 'approved' ? 'success' : status === 'rejected' ? 'error' : 'warning') as
    | 'success'
    | 'error'
    | 'warning';

const statusLabel = (status: string) =>
  ({ pending: '待审核', approved: '已通过', rejected: '已拒绝' } as Record<string, string>)[status] ||
  status;

const actingId = ref('');

const uploadStatus = ref('pending');
const uploadRows = ref<TouristImageRow[]>([]);
const uploadLoading = ref(false);
const uploadPage = ref(1);
const uploadTotal = ref(0);
const uploadLimit = ref(10);

const fetchUploads = async () => {
  uploadLoading.value = true;
  try {
    const { data } = await axios.get('/api/admin/tourist-uploads', {
      params: {
        status: uploadStatus.value === 'all' ? '' : uploadStatus.value,
        page: uploadPage.value,
        limit: uploadLimit.value
      }
    });
    uploadRows.value = data.images || [];
    uploadTotal.value = data.total || 0;
  } catch (error: any) {
    message.error(error?.response?.data?.error || '获取游客上传队列失败');
  } finally {
    uploadLoading.value = false;
  }
};

const onUploadStatusChange = () => {
  uploadPage.value = 1;
  fetchUploads();
};

const onUploadPageSizeChange = () => {
  uploadPage.value = 1;
  fetchUploads();
};

const reviewUpload = async (
  row: TouristImageRow,
  action: 'approve' | 'reject',
  reason?: string
): Promise<boolean> => {
  const albumId = row.album?._id;
  if (!albumId) {
    message.warning('该图片所属相册已删除，无法审核');
    return false;
  }
  actingId.value = row._id;
  try {
    await axios.post(`/api/auth/albums/${albumId}/tourist-uploads/${row._id}/${action}`, {
      ...(reason ? { reason } : {})
    });
    message.success(action === 'approve' ? '已通过' : '已拒绝');
    fetchUploads();
    return true;
  } catch (error: any) {
    message.error(error?.response?.data?.error || '审核失败');
    return false;
  } finally {
    actingId.value = '';
  }
};

const rejectVisible = ref(false);
const rejectReason = ref('');
const rejectTarget = ref<TouristImageRow | null>(null);

const openReject = (row: TouristImageRow) => {
  rejectTarget.value = row;
  rejectReason.value = '';
  rejectVisible.value = true;
};

const confirmReject = async () => {
  if (!rejectTarget.value) return;
  const ok = await reviewUpload(
    rejectTarget.value,
    'reject',
    rejectReason.value.trim() || undefined
  );
  if (ok) rejectVisible.value = false;
};

const requestStatus = ref('pending');
const requestRows = ref<AccessRequestRow[]>([]);
const requestLoading = ref(false);
const requestPage = ref(1);
const requestTotal = ref(0);
const requestLimit = ref(10);

const fetchRequests = async () => {
  requestLoading.value = true;
  try {
    const { data } = await axios.get('/api/admin/access-requests', {
      params: {
        status: requestStatus.value === 'all' ? '' : requestStatus.value,
        page: requestPage.value,
        limit: requestLimit.value
      }
    });
    requestRows.value = data.requests || [];
    requestTotal.value = data.total || 0;
  } catch (error: any) {
    message.error(error?.response?.data?.error || '获取访问申请失败');
  } finally {
    requestLoading.value = false;
  }
};

const onRequestStatusChange = () => {
  requestPage.value = 1;
  fetchRequests();
};

const onRequestPageSizeChange = () => {
  requestPage.value = 1;
  fetchRequests();
};

const decideRequest = async (row: AccessRequestRow, action: 'approve' | 'reject') => {
  actingId.value = row._id;
  try {
    await axios.patch(`/api/auth/access-requests/${row._id}`, { action });
    message.success(action === 'approve' ? '已通过申请' : '已驳回申请');
    fetchRequests();
  } catch (error: any) {
    message.error(error?.response?.data?.error || '审批失败');
  } finally {
    actingId.value = '';
  }
};

// ---- 重复上传决策 ----
const duplicateStatus = ref('pending');
const duplicateRows = ref<DuplicateRow[]>([]);
const duplicateLoading = ref(false);
const duplicatePage = ref(1);
const duplicateTotal = ref(0);
const duplicateLimit = ref(10);

const duplicateStatusOptions = [
  { label: '待处理', value: 'pending' },
  { label: '已加入', value: 'joined' },
  { label: '已忽略', value: 'ignored' },
  { label: '全部', value: 'all' }
];

const duplicateStatusLabel = (status: string) =>
  ({ pending: '待处理', joined: '已加入', ignored: '已忽略' } as Record<string, string>)[status] ||
  status;

const fetchDuplicates = async () => {
  duplicateLoading.value = true;
  try {
    const { data } = await axios.get('/api/admin/duplicate-uploads', {
      params: {
        status: duplicateStatus.value === 'all' ? '' : duplicateStatus.value,
        page: duplicatePage.value,
        limit: duplicateLimit.value
      }
    });
    duplicateRows.value = data.requests || [];
    duplicateTotal.value = data.total || 0;
  } catch (error: any) {
    message.error(error?.response?.data?.error || '获取重复上传队列失败');
  } finally {
    duplicateLoading.value = false;
  }
};

const onDuplicateStatusChange = () => {
  duplicatePage.value = 1;
  fetchDuplicates();
};

const onDuplicatePageSizeChange = () => {
  duplicatePage.value = 1;
  fetchDuplicates();
};

const decideDuplicate = async (row: DuplicateRow, action: 'join' | 'ignore') => {
  actingId.value = row._id;
  try {
    await axios.post(`/api/admin/duplicate-uploads/${row._id}/decision`, { action });
    message.success(action === 'join' ? '已加入当前相册' : '已忽略重复上传');
    fetchDuplicates();
  } catch (error: any) {
    message.error(error?.response?.data?.error || '处理失败');
  } finally {
    actingId.value = '';
  }
};

const confirmJoinDuplicate = (row: DuplicateRow) => {
  const source = row.image?.album?.name || row.sourceAlbum?.name || '未归属';
  const target = row.targetAlbum?.name || '目标相册';
  dialog.warning({
    title: '加入当前相册',
    content: `该图片将从「${source}」移动到「${target}」，确定继续？`,
    positiveText: '确定加入',
    negativeText: '取消',
    onPositiveClick: () => decideDuplicate(row, 'join')
  });
};

const duplicateThumb = (row: DuplicateRow) =>
  row.image ? displayImageUrl(userStore.config?.site?.url || '', row.image.thumb || row.image.url || '', thumbWidth('small')) : '';

const duplicateColumns = computed<DataTableColumns<DuplicateRow>>(() => [
  {
    title: '预览',
    key: 'thumb',
    width: 86,
    render: row =>
      row.image
        ? h('img', {
            class: 'review-thumb',
            src: duplicateThumb(row),
            alt: row.image.name,
            onClick: () =>
              window.open(
                resolveImageUrl(userStore.config?.site?.url || '', row.image?.url || ''),
                '_blank'
              )
          })
        : h('span', { class: 'muted-cell' }, '图片已删除')
  },
  {
    title: '图片',
    key: 'image',
    minWidth: 160,
    render: row =>
      row.image
        ? `${row.image.name || '未命名'}${row.image.status === 'pending' ? '（审核中）' : ''}`
        : '—'
  },
  {
    title: '原相册',
    key: 'source',
    minWidth: 150,
    render: row => row.image?.album?.name || row.sourceAlbum?.name || '未归属'
  },
  {
    title: '目标相册',
    key: 'target',
    minWidth: 170,
    render: row =>
      row.targetAlbum?.name
        ? `${row.targetAlbum.name}（${row.targetAlbum.user?.username || '未知用户'}）`
        : '相册已删除'
  },
  {
    title: '上传邮箱',
    key: 'uploaderEmail',
    minWidth: 170,
    render: row => row.uploaderEmail || '—'
  },
  {
    title: '判定',
    key: 'dedupType',
    width: 90,
    render: row => (row.dedupType === 'phash' ? '相似图片' : '相同文件')
  },
  { title: '时间', key: 'createdAt', width: 150, render: row => formatDate(row.createdAt) },
  {
    title: '状态',
    key: 'status',
    width: 90,
    render: row =>
      h(
        NTag,
        {
          size: 'small',
          bordered: false,
          type: row.status === 'joined' ? 'success' : row.status === 'ignored' ? 'error' : 'warning'
        },
        () => duplicateStatusLabel(row.status)
      )
  },
  {
    title: '操作',
    key: 'actions',
    width: 160,
    fixed: 'right',
    render: row =>
      row.status === 'pending'
        ? h(NSpace, { size: 4 }, () => [
            h(
              NButton,
              {
                size: 'tiny',
                type: 'primary',
                quaternary: true,
                loading: actingId.value === row._id,
                onClick: () => confirmJoinDuplicate(row)
              },
              () => '加入'
            ),
            h(
              NButton,
              {
                size: 'tiny',
                type: 'error',
                quaternary: true,
                loading: actingId.value === row._id,
                onClick: () => decideDuplicate(row, 'ignore')
              },
              () => '忽略'
            )
          ])
        : h('span', { class: 'muted-cell' }, '—')
  }
]);

const reviewThumb = (row: TouristImageRow) =>
  resolveImageUrl(userStore.config?.site?.url || '', row.thumb || row.url);

const uploadColumns = computed<DataTableColumns<TouristImageRow>>(() => [
  {
    title: '预览',
    key: 'thumb',
    width: 86,
    render: row =>
      h('img', {
        class: 'review-thumb',
        src: reviewThumb(row),
        alt: row.name,
        onClick: () => window.open(resolveImageUrl(userStore.config?.site?.url || '', row.url), '_blank')
      })
  },
  {
    title: '相册',
    key: 'album',
    minWidth: 170,
    render: row =>
      row.album?.name
        ? `${row.album.name}（${row.album.user?.username || '未知用户'}）`
        : '相册已删除'
  },
  {
    title: '上传邮箱',
    key: 'uploaderEmail',
    minWidth: 180,
    render: row => row.uploaderEmail || '—'
  },
  { title: '上传时间', key: 'createdAt', width: 150, render: row => formatDate(row.createdAt) },
  {
    title: '状态',
    key: 'status',
    width: 90,
    render: row =>
      h(NTag, { size: 'small', bordered: false, type: statusTagType(row.status) }, () =>
        statusLabel(row.status)
      )
  },
  {
    title: '操作',
    key: 'actions',
    width: 130,
    fixed: 'right',
    render: row =>
      row.status === 'pending' && row.album?._id
        ? h(NSpace, { size: 4 }, () => [
            h(
              NButton,
              {
                size: 'tiny',
                type: 'primary',
                quaternary: true,
                loading: actingId.value === row._id,
                onClick: () => reviewUpload(row, 'approve')
              },
              () => '通过'
            ),
            h(
              NButton,
              { size: 'tiny', type: 'error', quaternary: true, onClick: () => openReject(row) },
              () => '拒绝'
            )
          ])
        : h('span', { class: 'muted-cell' }, '—')
  }
]);

const requestColumns = computed<DataTableColumns<AccessRequestRow>>(() => [
  {
    title: '申请人',
    key: 'user',
    minWidth: 120,
    render: row => row.user?.username || '—'
  },
  {
    title: '相册',
    key: 'album',
    minWidth: 150,
    render: row => row.album?.name || '相册已删除'
  },
  {
    title: '留言',
    key: 'message',
    minWidth: 180,
    render: row => row.message || '—'
  },
  { title: '申请时间', key: 'createdAt', width: 150, render: row => formatDate(row.createdAt) },
  {
    title: '状态',
    key: 'status',
    width: 90,
    render: row =>
      h(NTag, { size: 'small', bordered: false, type: statusTagType(row.status) }, () =>
        statusLabel(row.status)
      )
  },
  {
    title: '操作',
    key: 'actions',
    width: 130,
    fixed: 'right',
    render: row =>
      row.status === 'pending'
        ? h(NSpace, { size: 4 }, () => [
            h(
              NButton,
              {
                size: 'tiny',
                type: 'primary',
                quaternary: true,
                loading: actingId.value === row._id,
                onClick: () => decideRequest(row, 'approve')
              },
              () => '通过'
            ),
            h(
              NButton,
              {
                size: 'tiny',
                type: 'error',
                quaternary: true,
                loading: actingId.value === row._id,
                onClick: () => decideRequest(row, 'reject')
              },
              () => '拒绝'
            )
          ])
        : h('span', { class: 'muted-cell' }, '—')
  }
]);

// 审核页签首次打开时才拉取队列，避免首页多两次请求
let reviewLoaded = false;
let duplicatesLoaded = false;
watch(activeTab, tab => {
  if (tab === 'review' && !reviewLoaded) {
    reviewLoaded = true;
    fetchUploads();
    fetchRequests();
  }
  if (tab === 'duplicates' && !duplicatesLoaded) {
    duplicatesLoaded = true;
    fetchDuplicates();
  }
  if (tab === 'images') {
    fetchAlbumImages();
  }
});

// 通知角标/铃铛跳转：?tab=review 直达审核页签
const route = useRoute();
const applyTabFromQuery = () => {
  const tab = String(route.query.tab || '');
  if (tab === 'review' || tab === 'duplicates' || tab === 'list' || tab === 'users') {
    activeTab.value = tab;
  }
};
watch(() => route.query.tab, applyTabFromQuery);

const onPageSizeChange = () => {
  current.value = 1;
  fetchAlbums();
};

const loadUserOptions = async (keyword = '') => {
  userSearchLoading.value = true;
  try {
    const { data } = await axios.post('/api/admin/users/search', qs.stringify({ username: keyword }));
    // 服务端返回 {value,label}（admin /users/search 契约）
    userOptions.value = (data.users || []).map((u: { value: string; label: string }) => ({
      label: u.label,
      value: u.value
    }));
  } catch (error: any) {
    message.error(error?.response?.data?.error || '搜索用户失败');
  } finally {
    userSearchLoading.value = false;
  }
};

const searchUser = async (value: string) => {
  await loadUserOptions(value || '');
};

const showDomainHelp = () => {
  dialog.info({
    title: '相册域名使用说明',
    content: () =>
      h('ol', { style: 'padding-left:18px;line-height:1.8;' }, [
        h('li', '先在「站点设置」填写相册主域名，例如 mpic.dhso.top，并为该域名配置 DNS 解析与 HTTPS 证书。'),
        h('li', '编辑相册时填写后缀，例如 xc001，访问 https://mpic.dhso.top/xc001 即打开该相册分享页。'),
        h('li', '后缀可点击「随机生成」，仅支持 3-32 位小写字母、数字、连字符，且不能重复。'),
        h('li', '主域名下只允许访问有效后缀的相册分享页，根路径与其他页面会返回 404。'),
        h('li', '清空后缀并保存即可停用该相册的独立域名入口。')
      ]),
    positiveText: '知道了'
  });
};

const showCreateModal = () => {
  modalType.value = 'create';
  webCreate.value = false;
  webCreateUrl.value = '';
  webFetchResult.value = null;
  albumForm.value = {
    _id: '',
    userId: null,
    name: '',
    permission: 'private',
    accessPassword: '',
    allowTouristUpload: false,
    domainSlug: ''
  };
  clearPassword.value = false;
  editCover.value = null;
  // 预加载用户列表，打开即可直接下拉选择
  loadUserOptions();
  modalVisible.value = true;
};

const showWebCreateModal = () => {
  showCreateModal();
  webCreate.value = true;
};

const fetchWebTitle = async () => {
  const u = webCreateUrl.value.trim();
  if (!/^https?:\/\//i.test(u)) {
    message.warning('请输入以 http:// 或 https:// 开头的网页地址');
    return;
  }
  webTitleLoading.value = true;
  webFetchResult.value = null;
  try {
    const resp = await fetch('/api/parse/browser', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Authorization: userStore.token ? `Bearer ${userStore.token}` : ''
      },
      body: JSON.stringify({ url: u, screenshot: true, extractImages: true })
    });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) {
      message.error(data.error || '抓取失败');
      return;
    }
    webFetchResult.value = { url: u, title: data.title || '', screenshot: data.screenshot || '', images: data.images || [] };
    let title = (data.title || '').trim();
    if (!title) {
      try { title = new URL(u).hostname; } catch { title = ''; }
    }
    if (!title) {
      message.warning('未取到标题，可手动填写');
      return;
    }
    albumForm.value.name = title.slice(0, 100);
    message.success(`已填入网页标题，抓到 ${webFetchResult.value.images.length} 张图片`);
  } catch (e: any) {
    message.error(e?.message || '抓取失败');
  } finally {
    webTitleLoading.value = false;
  }
};

const openWebImport = (row: AlbumRow) => {
  webImport.id = row._id;
  webImport.name = row.name;
  webImport.initialUrl = '';
  webImport.initialData = undefined;
  webImport.open = true;
};

const showEditModal = (record: AlbumRow) => {
  modalType.value = 'edit';
  webCreate.value = false;
  clearPassword.value = false;
  editCover.value =
    record.coverImage && typeof record.coverImage === 'object' ? record.coverImage : null;
  albumForm.value = {
    _id: record._id,
    userId: record.user?._id || null,
    name: record.name,
    permission: record.permission,
    accessPassword: '',
    allowTouristUpload: !!record.allowTouristUpload,
    domainSlug: record.domainSlug || ''
  };
  userOptions.value = record.user ? [{ label: record.user.username, value: record.user._id }] : [];
  modalVisible.value = true;
};

const onClearPassword = () => {
  clearPassword.value = true;
  albumForm.value.accessPassword = '';
};

const removeAlbumCover = async () => {
  if (!albumForm.value._id) return;
  try {
    await axios.put(`/api/admin/albums/${albumForm.value._id}`, { coverImage: null });
    editCover.value = null;
    message.success('已移除封面');
    fetchAlbums();
  } catch (error: any) {
    message.error(error?.response?.data?.error || '移除封面失败');
  }
};

const handleModalOk = async () => {
  try {
    await formRef.value?.validate();
  } catch {
    return;
  }
  const payload: Record<string, unknown> = {
    name: albumForm.value.name,
    permission: albumForm.value.permission,
    domainSlug: String(albumForm.value.domainSlug || '')
      .trim()
      .toLowerCase()
  };
  if (albumForm.value.permission === 'restricted') {
    if (modalType.value === 'edit' && clearPassword.value) {
      payload.accessPassword = null;
    } else if (albumForm.value.accessPassword) {
      payload.accessPassword = albumForm.value.accessPassword;
    }
  }
  if (modalType.value === 'create') {
    payload.userId = albumForm.value.userId;
  } else {
    payload.allowTouristUpload = albumForm.value.allowTouristUpload;
  }
  saving.value = true;
  try {
    if (modalType.value === 'create') {
      const { data: dupData } = await axios.post('/api/admin/albums', qs.stringify({
        page: 1, limit: 50, name: albumForm.value.name
      }));
      const dup = (dupData.albums || []).find(
        (a: AlbumRow) => a.name === albumForm.value.name && a.user?._id === albumForm.value.userId
      );
      if (dup) {
        message.error('该用户下已存在同名相册');
        return;
      }
      const { data: created } = await axios.post('/api/admin/albums/new', payload);
      message.success('创建相册成功');
      modalVisible.value = false;
      fetchAlbums();
      if (webCreate.value && created?.album?._id) {
        webImport.id = created.album._id;
        webImport.name = created.album.name;
        webImport.initialUrl = webCreateUrl.value.trim();
        webImport.initialData =
          webFetchResult.value && webFetchResult.value.url === webImport.initialUrl ? webFetchResult.value : undefined;
        webImport.open = true;
      }
      void loadAlbumOptions();
    } else {
      await axios.put(`/api/admin/albums/${albumForm.value._id}`, payload);
      message.success('更新相册成功');
      modalVisible.value = false;
      fetchAlbums();
      void loadAlbumOptions();
    }
  } catch (error: any) {
    message.error(error?.response?.data?.error || '操作失败');
  } finally {
    saving.value = false;
  }
};

const handleDelete = async (record: AlbumRow) => {
  try {
    await axios.delete(`/api/admin/albums/${record._id}`);
    message.success('删除相册成功');
    fetchAlbums();
    void loadAlbumOptions();
  } catch (error: any) {
    message.error(error?.response?.data?.error || '删除失败');
  }
};

const showConfirm = (record: AlbumRow) => {
  dialog.warning({
    title: '确定要删除这个相册吗？',
    content: '删除相册不会删除相册内的图片的实际文件',
    positiveText: '确定',
    negativeText: '取消',
    onPositiveClick: () => handleDelete(record)
  });
};

// ===== 后台压缩包导入 =====
const ZIP_TOKEN_KEY = 'adminZipImportToken';
const zipFileRef = ref<HTMLInputElement | null>(null);
const zipModalVisible = ref(false);
const zipTargetAlbum = ref<string | null>(null);
const zipImportToken = ref<string | null>(null);
type ZipJobStatus = 'pending' | 'processing' | 'done' | 'failed';
const zipImportStatus = ref<ZipJobStatus>('pending');
const zipImportTotal = ref(0);
const zipImportProcessed = ref(0);
const zipImportCounts = ref<Record<string, number>>({});
const zipImportFailureReason = ref('');
const zipImportErrors = ref<string[]>([]);
type ZipLogItem = { name: string; action: string; reason: string };
const zipImportLogs = ref<ZipLogItem[]>([]);
let zipLogsLoaded = false;
let zipImportTimer: ReturnType<typeof setInterval> | null = null;

// 未选相册时的默认建相册与重名交互
const zipAsIndependent = ref(false);
const pendingZipFile = ref<File | null>(null);
const zipDupVisible = ref(false);
const zipDupConfirming = ref(false);
const zipDupChoice = ref<'existing' | 'rename' | 'independent'>('existing');
const zipDupName = ref('');
const zipDupNewName = ref('');
const zipDupExistingId = ref<string | null>(null);

const zipImportVisible = computed(() => !!zipImportToken.value);
const zipImportPercent = computed(() =>
  zipImportTotal.value ? Math.round((zipImportProcessed.value / zipImportTotal.value) * 100) : 0
);
const zipImportStatusText = computed(() => {
  if (zipImportStatus.value === 'pending') return '等待中';
  if (zipImportStatus.value === 'processing')
    return `处理中 ${zipImportProcessed.value}/${zipImportTotal.value}`;
  if (zipImportStatus.value === 'done') return '导入完成';
  return '导入失败';
});
const zipProgressStatus = computed(() => {
  if (zipImportStatus.value === 'done') return 'success';
  if (zipImportStatus.value === 'failed') return 'error';
  return 'info';
});
const zipTagType = computed(() => {
  if (zipImportStatus.value === 'done') return 'success';
  if (zipImportStatus.value === 'failed') return 'error';
  return 'info';
});

const stopZipPolling = () => {
  if (zipImportTimer) {
    clearInterval(zipImportTimer);
    zipImportTimer = null;
  }
};

const showZipSummary = () => {
  const c = zipImportCounts.value;
  const parts: string[] = [];
  if (c.imported) parts.push(`成功导入 ${c.imported} 个`);
  if (c.md5Hits) parts.push(`MD5 秒传 ${c.md5Hits} 个（已关联 ${c.md5Linked || 0}，未关联 ${c.md5Unlinked || 0}）`);
  if (c.phashHits) parts.push(`感知去重 ${c.phashHits} 个`);
  if (c.skippedNonImage) parts.push(`跳过非图片 ${c.skippedNonImage} 个`);
  if (c.skippedTooLarge) parts.push(`跳过超限 ${c.skippedTooLarge} 个`);
  if (c.skippedUnsafe) parts.push(`跳过不安全路径 ${c.skippedUnsafe} 个`);
  if (c.failed) parts.push(`失败 ${c.failed} 个`);
  if (zipImportStatus.value === 'done') {
    if (!c.imported && (c.md5Hits || c.phashHits)) {
      message.warning(
        `目标相册无新增：全部命中查重（秒传 ${c.md5Hits || 0} 个，去重 ${c.phashHits || 0} 个），详见处理日志`
      );
    } else if (c.failed > 0) {
      message.warning(`压缩包导入部分失败：${parts.join('，')}`);
    } else if (parts.length) {
      message.success(`压缩包导入完成：${parts.join('，')}`);
    } else {
      message.success('压缩包导入完成，无新增图片');
    }
    fetchAlbums();
    if (activeTab.value === 'images' && selectedAlbumId.value) fetchAlbumImages();
  } else {
    message.error(zipImportFailureReason.value || '导入失败');
  }
};

// 终态后按需拉取条目级日志（轮询响应保持轻量）
const loadZipLogs = async () => {
  if (!zipImportToken.value) return;
  try {
    const { data } = await axios.get(`/api/upload/zip/${zipImportToken.value}`, {
      params: { withLogs: 1 }
    });
    zipImportLogs.value = Array.isArray(data.logs) ? data.logs : [];
  } catch {
    // 日志拉取失败不阻塞结果展示
  }
};

const ZIP_LOG_ACTION_TEXT: Record<string, string> = {
  imported: '入库',
  md5: '秒传',
  phash: '去重',
  skip: '跳过',
  fail: '失败',
  truncated: '提示'
};
const zipLogActionText = (action: string) => ZIP_LOG_ACTION_TEXT[action] || action;
const zipLogTagType = (action: string): 'default' | 'success' | 'warning' | 'error' | 'info' => {
  if (action === 'imported') return 'success';
  if (action === 'md5') return 'info';
  if (action === 'phash') return 'warning';
  if (action === 'fail') return 'error';
  return 'default';
};

const applyZipJob = (data: any) => {
  if (data.token) zipImportToken.value = data.token;
  zipImportTotal.value = data.total || 0;
  zipImportProcessed.value = data.processed || 0;
  zipImportCounts.value = data.counts || {};
  zipImportFailureReason.value = data.failureReason || '';
  zipImportErrors.value = Array.isArray(data.errors) ? data.errors.slice(0, 50) : [];
  // 提交响应只带 token/total，按 pending 处理，避免状态短暂缺失显示为导入失败
  zipImportStatus.value = data.status || 'pending';
  if (data.status === 'done' || data.status === 'failed') {
    stopZipPolling();
    if (typeof window !== 'undefined') sessionStorage.removeItem(ZIP_TOKEN_KEY);
    showZipSummary();
    if (!zipLogsLoaded) {
      zipLogsLoaded = true;
      void loadZipLogs();
    }
  }
};

const pollZipJob = async () => {
  if (!zipImportToken.value) return;
  try {
    const { data } = await axios.get(`/api/upload/zip/${zipImportToken.value}`);
    applyZipJob(data);
  } catch {
    // 404/403 不中断轮询，等待终态
  }
};

const startZipPolling = () => {
  stopZipPolling();
  pollZipJob();
  zipImportTimer = setInterval(() => { pollZipJob(); }, 1500);
};

const openZipImport = (albumId: string | null = null) => {
  zipTargetAlbum.value = albumId;
  zipAsIndependent.value = false;
  pendingZipFile.value = null;
  zipModalVisible.value = true;
  if (!albumOptions.value.length) loadAlbumOptions();
};

const openZipPicker = () => {
  zipFileRef.value?.click();
};

// 文件名清洗为合法相册名（非法字符替换、空白折叠、64 字截断、空值回退）
const sanitizeZipAlbumName = (fileName: string) => {
  const base = fileName
    .replace(/\.zip$/i, '')
    .replace(/[\\/:*?"<>|]/g, ' ')
    // eslint-disable-next-line no-control-regex
    .replace(/[\u0000-\u001f]/g, ' ')
    .replace(/\s+/g, ' ')
    .trim()
    .slice(0, 64)
    .trim();
  if (base) return base;
  const d = new Date();
  const pad = (n: number) => String(n).padStart(2, '0');
  return `压缩包导入-${d.getFullYear()}${pad(d.getMonth() + 1)}${pad(d.getDate())}-${pad(d.getHours())}${pad(d.getMinutes())}`;
};

// 生成不冲突的新名称：base (2)..(20)，兜底时间戳
const nextZipAlbumName = (base: string, existingNames: string[]) => {
  const taken = new Set(existingNames);
  for (let i = 2; i <= 20; i += 1) {
    const candidate = `${base} (${i})`;
    if (!taken.has(candidate)) return candidate;
  }
  return `${base} (${Date.now()})`;
};

// 创建相册供默认导入使用（归属当前管理员，权限与手动新建默认一致）
const createAlbumForZip = async (albumName: string): Promise<string | null> => {
  const userId = userStore.user?._id;
  if (!userId) {
    message.error('无法获取当前用户信息');
    return null;
  }
  try {
    const { data } = await axios.post('/api/admin/albums/new', { name: albumName, permission: 'private', userId });
    const id = data?.album?._id;
    if (!id) {
      message.error('创建相册失败');
      return null;
    }
    return id;
  } catch (error: any) {
    message.error(error?.response?.data?.error || '创建相册失败');
    return null;
  }
};

const submitZipFile = async (file: File, albumId: string | null) => {
  const formData = new FormData();
  formData.append('zip', file);
  if (albumId) formData.append('albumId', albumId);
  try {
    const { data, status } = await axios.post('/api/upload/zip', formData, {
      timeout: 120000,
      allowConcurrent: true
    } as AxiosRequestConfig);
    if (status === 202 || status === 201) {
      pendingZipFile.value = null;
      zipImportLogs.value = [];
      zipLogsLoaded = false;
      applyZipJob(data);
      if (typeof window !== 'undefined') sessionStorage.setItem(ZIP_TOKEN_KEY, data.token);
      startZipPolling();
      message.success('已提交压缩包，正在后台导入…');
    }
  } catch (error: any) {
    const payload = error.response?.data;
    const respStatus = error.response?.status;
    if (respStatus === 409 && payload?.duplicateActive) {
      pendingZipFile.value = null;
      zipImportToken.value = payload.duplicateActive;
      if (typeof window !== 'undefined') sessionStorage.setItem(ZIP_TOKEN_KEY, payload.duplicateActive);
      startZipPolling();
      message.warning('已恢复进行中的导入任务');
    } else {
      message.error(payload?.error || '提交失败');
    }
  }
};

const onZipChange = async (e: Event) => {
  const input = e.target as HTMLInputElement;
  const file = input.files && input.files[0];
  input.value = '';
  if (!file) return;
  if (!/\.zip$/i.test(file.name)) {
    message.error('请选择 .zip 压缩包');
    return;
  }
  pendingZipFile.value = file;
  // 显式选择目标相册或勾选独立图片：直接提交
  if (zipAsIndependent.value) {
    await submitZipFile(file, null);
    return;
  }
  if (zipTargetAlbum.value) {
    await submitZipFile(file, zipTargetAlbum.value);
    return;
  }
  // 未选相册：按压缩包名默认创建相册，重名时弹三选一
  const defaultName = sanitizeZipAlbumName(file.name);
  try {
    const escaped = defaultName.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    const { data } = await axios.post('/api/admin/albums', qs.stringify({ page: 1, limit: 50, name: escaped }));
    const existingAlbums: Array<{ _id: string; name: string; user?: { _id?: string } }> = data.albums || [];
    const myId = userStore.user?._id || '';
    const matched = existingAlbums.find(a => a.name === defaultName && String(a.user?._id) === myId);
    if (matched) {
      zipDupName.value = defaultName;
      zipDupNewName.value = nextZipAlbumName(defaultName, existingAlbums.map(a => a.name));
      zipDupExistingId.value = matched._id;
      zipDupChoice.value = 'existing';
      zipDupVisible.value = true;
      return;
    }
    const albumId = await createAlbumForZip(defaultName);
    if (!albumId) return;
    await submitZipFile(file, albumId);
  } catch (error: any) {
    message.error(error?.response?.data?.error || '默认创建相册失败');
  }
};

const zipDupCancel = () => {
  zipDupVisible.value = false;
  pendingZipFile.value = null;
};

const zipDupConfirm = async () => {
  const file = pendingZipFile.value;
  if (!file) {
    zipDupVisible.value = false;
    return;
  }
  zipDupConfirming.value = true;
  try {
    if (zipDupChoice.value === 'existing') {
      zipDupVisible.value = false;
      if (zipDupExistingId.value) await submitZipFile(file, zipDupExistingId.value);
      return;
    }
    if (zipDupChoice.value === 'rename') {
      const albumId = await createAlbumForZip(zipDupNewName.value);
      if (!albumId) return;
      zipDupVisible.value = false;
      await submitZipFile(file, albumId);
      return;
    }
    zipDupVisible.value = false;
    await submitZipFile(file, null);
  } finally {
    zipDupConfirming.value = false;
  }
};

const resumeZipJob = async () => {
  if (typeof window === 'undefined') return;
  const token = sessionStorage.getItem(ZIP_TOKEN_KEY);
  if (!token) return;
  try {
    const { data } = await axios.get(`/api/upload/zip/${token}`);
    applyZipJob(data);
    if (zipImportStatus.value === 'pending' || zipImportStatus.value === 'processing') {
      startZipPolling();
      zipModalVisible.value = true;
    }
  } catch {
    sessionStorage.removeItem(ZIP_TOKEN_KEY);
  }
};

onMounted(() => {
  fetchAlbums();
  loadAlbumOptions();
  loadAllMembers();
  applyTabFromQuery();
  resumeZipJob();
});

onUnmounted(() => {
  stopZipPolling();
});
</script>

<style scoped>
.albums {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.search-area {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  justify-content: flex-end;
  align-items: center;
}

.search-input {
  width: 220px;
}

.name-group {
  display: flex;
  gap: 8px;
}

.permission-select {
  width: 110px;
}

.name-group :deep(.n-input) {
  width: 200px;
}

.form-hint {
  font-size: 12px;
  color: var(--stb-text-3);
  margin-top: 4px;
}

.web-create-row {
  display: flex;
  gap: 8px;
  width: 100%;
}

.pagination {
  display: flex;
  justify-content: flex-end;
}

.album-tabs :deep(.n-tab-pane) {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.users-toolbar {
  display: flex;
  gap: 10px;
  align-items: center;
}

.album-select {
  width: 360px;
  max-width: 100%;
}

.whitelist-add {
  display: flex;
  gap: 8px;
  max-width: 480px;
}

.review-section {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.review-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.section-subtitle {
  font-size: 14px;
  font-weight: 600;
}

.status-select {
  width: 130px;
}

.review-thumb {
  width: 56px;
  height: 42px;
  object-fit: cover;
  border-radius: 4px;
  cursor: pointer;
  background: rgba(0, 0, 0, 0.04);
}

.mono-id {
  font-family: monospace;
  font-size: 12px;
  color: var(--stb-text-3);
}

.muted-cell {
  color: #bbb;
}

.cover-preview {
  width: 72px;
  height: 72px;
  object-fit: cover;
  border-radius: 6px;
  border: 1px solid rgba(0, 0, 0, 0.08);
}

.zip-form {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.zip-progress-card {
  margin-top: 14px;
  padding: 12px;
  border: 1px solid rgba(0, 0, 0, 0.08);
  border-radius: 8px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.zip-progress-head {
  display: flex;
  align-items: center;
  gap: 10px;
}

.zip-counts {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  font-size: 12px;
  color: var(--stb-text-3);
}

.zip-error-list {
  max-height: 140px;
  overflow-y: auto;
}

.zip-error-line {
  font-size: 12px;
  color: #d03050;
  word-break: break-all;
}

.zip-log-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.zip-log-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  font-size: 12px;
  color: var(--stb-text-2);
}

.zip-log-count {
  color: var(--stb-text-3);
}

.zip-log-scroll {
  max-height: 220px;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.zip-log-line {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 12px;
}

.zip-log-name {
  color: var(--stb-text);
  max-width: 180px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.zip-log-reason {
  color: var(--stb-text-3);
  word-break: break-all;
}

.zip-dup-hint {
  font-size: 14px;
  margin-bottom: 12px;
}

.zip-dup-options {
  display: flex;
  flex-direction: column;
  gap: 10px;
}
</style>
