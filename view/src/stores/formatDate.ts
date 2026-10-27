import { createDiscreteApi } from 'naive-ui';
import { resolveImageUrl } from '@/stores/url';
import { formatDateTime } from '@/utils/datetime';

export { resolveImageUrl };

const { message } = createDiscreteApi(['message']);

// 时间格式转换：统一委托北京时间工具，保留原有导出名与返回格式
export const formatDate = (timestamp: unknown) => formatDateTime(timestamp);

// 图片大小转换
export const formatFileSize = (bytes: number) => {
  if (bytes === 0) return '0 B';
  const k = 1024;
  const sizes = ['B', 'KB', 'MB', 'GB'];
  const i = Math.floor(Math.log(bytes) / Math.log(k));
  return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + ' ' + sizes[i];
};

// 复制到剪贴板：在点击回调内同步执行。
// ClipboardJS 在事件回调里构造时会晚于当前事件派发，首次点击收不到 click，故改用直接写入。
const copyToClipboard = (text: string) => {
  const succeed = () => message.success('链接已复制到剪贴板');
  const fail = () => message.error('复制失败, 请检查当前浏览器是否支持复制功能');

  const legacyCopy = () => {
    const textarea = document.createElement('textarea');
    textarea.value = text;
    textarea.setAttribute('readonly', '');
    textarea.style.position = 'fixed';
    textarea.style.top = '-9999px';
    textarea.style.left = '-9999px';
    document.body.appendChild(textarea);
    textarea.select();
    let copied = false;
    try {
      copied = document.execCommand('copy');
    } catch {
      copied = false;
    }
    document.body.removeChild(textarea);
    if (copied) succeed();
    else fail();
  };

  if (typeof navigator !== 'undefined' && navigator.clipboard?.writeText) {
    navigator.clipboard.writeText(text).then(succeed).catch(legacyCopy);
  } else {
    legacyCopy();
  }
};

// 复制任意文本
export const copyText = (event: Event, text: string) => {
  copyToClipboard(text);
};

// 复制链接
export const copyImages = (event: Event, image: { url?: string }, userStore: { config: { site?: { url?: string } } | null }) => {
  copyToClipboard(resolveImageUrl(userStore.config?.site?.url, image.url));
};

// 图片所属存储类型
const storageLabels: Record<string, string> = {
  local: '本地存储',
  oss: '阿里云OSS',
  cos: '腾讯云COS',
  s3: 'AWS S3',
  r2: 'Cloudflare R2',
  qiniu: '七牛云 Kodo',
  upyun: '又拍云 USS',
  sftp: 'SFTP',
  ftp: 'FTP',
  webdav: 'WebDAV',
  telegram: 'Telegram',
  github: 'GitHub'
};

export const imageStoreType: Record<string, any> = {
  ...storageLabels,
  get: (key: string) => storageLabels[key] ?? key
};

// 图片健康状态
export const imageHealthStatus: Record<string, { color: string; text: string }> = {
  Block: {
    color: 'red',
    text: '建议屏蔽'
  },
  Review: {
    color: 'orange',
    text: '建议人工审核'
  },
  Pass: {
    color: 'green',
    text: '建议通过'
  },
  high: {
    color: 'red',
    text: '高风险'
  },
  medium: {
    color: 'orange',
    text: '中风险'
  },
  low: {
    color: 'green',
    text: '低风险'
  },
  none: {
    color: 'gray',
    text: '无风险'
  }
};

// 图片检测结果
export const imageCheckResult: Record<string, { color: string; text: string }> = {
  Porn: {
    color: 'red',
    text: '色情'
  },
  Ad: {
    color: 'red',
    text: '广告'
  },
  Abuse: {
    color: 'red',
    text: '暴力'
  },
  Normal: {
    color: 'green',
    text: '正常'
  },
  unsafe: {
    color: 'red',
    text: '不安全'
  },
  safe: {
    color: 'green',
    text: '安全'
  }
};
