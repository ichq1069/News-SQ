/**
 * R2 Downloader Worker
 * 
 * 功能：
 *   - 批量提交图片/文件链接，下载并存储到 R2
 *   - 提交时立即返回预生成的 R2 链接（无需等待下载完成）
 *   - 后台异步下载，Cron 定时处理积压任务
 *   - 查询单个链接是否已存储
 *   - 查询批次进度
 *   - 批次列表
 *   - R2/D1 连通性检测
 *   - 支持 Google 相册公开分享链接（自动解析直链并转存）
 *   - 在线表单页面 + API 文档
 * 
 * 绑定需求：
 *   - R2 bucket (binding 名: IMAGES)
 *   - D1 database (binding 名: DB)
 * 
 * 环境变量（在 Dashboard 或 wrangler.toml 中设置）：
 *   - SECRET_KEY: 提交和查询的密钥（请修改为强随机字符串）
 *   - R2_PUBLIC_URL: R2 公开访问域名（如 https://pub-xxxx.r2.dev）
 */

// ==================== 配置常量 ====================

const BATCH_SIZE = 8;                      // 每批 8 张，避开免费版约 50 次 subrequest / 30s CPU 上限
const MAX_PER_RUN = 48;                    // 外部定时接口单次最多处理 48 张
const MAX_FILE_SIZE = 10 * 1024 * 1024;    // 单文件最大 10MB
const DOWNLOAD_TIMEOUT = 20000;            // 单文件下载超时 20 秒
const DEFAULT_PATH = 'r2down';             // 默认 R2 存储路径前缀（可通过提交时 path 参数覆盖）

// ==================== 工具函数 ====================

/** 从 URL 生成确定性 R2 key（SHA-256 哈希前 32 位 + 扩展名） */
async function generateKey(url, title, seq, basePath) {
  const data = new TextEncoder().encode(url);
  const hashBuffer = await crypto.subtle.digest('SHA-256', data);
  const hashHex = Array.from(new Uint8Array(hashBuffer))
    .map(b => b.toString(16).padStart(2, '0')).join('');

  // 提取扩展名
  let ext = 'bin';
  try {
    const u = new URL(url);
    if (u.hostname.endsWith('googleusercontent.com')) {
      ext = 'jpg';
    } else {
      const m = u.pathname.match(/\.([a-zA-Z0-9]{2,5})(?:$|\?)/);
      if (m) ext = m[1].toLowerCase();
    }
  } catch (e) {}

  const hash = hashHex.substring(0, 32);
  let parts = [];
  if (basePath) parts.push(basePath);
  if (title) parts.push(title);
  let filename = hash + '.' + ext;
  if (seq) filename = String(seq).padStart(3, '0') + '-' + filename;
  if (parts.length) return parts.join('/') + '/' + filename;
  return filename;
}

/** 验证密钥 */
function checkSecret(request, env) {
  const secret = request.headers.get('X-Secret-Key')
    || new URL(request.url).searchParams.get('secret')
    || '';
  return secret === env.SECRET_KEY;
}

/** 批次 ID：月日时分（上海时区）+ 4 位随机，如 10101220-a3f1 */
function generateBatchId() {
  const parts = new Intl.DateTimeFormat('en-GB', {
    timeZone: 'Asia/Shanghai',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    hourCycle: 'h23',
  }).formatToParts(new Date());
  const get = (t) => parts.find((p) => p.type === t).value;
  const stamp = get('month') + get('day') + get('hour') + get('minute');
  const rand = crypto.randomUUID().replace(/-/g, '').slice(0, 4);
  return stamp + '-' + rand;
}

const STATUS_LABEL = {
  completed: '已完成',
  pending: '待处理',
  failed: '失败',
  partial: '部分失败',
  not_found: '未找到',
};

function formatShanghaiTime(ms) {
  if (!ms) return null;
  return new Intl.DateTimeFormat('zh-CN', {
    timeZone: 'Asia/Shanghai',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hourCycle: 'h23',
  }).format(new Date(ms));
}

function batchOverallStatus(completed, pending, failed) {
  if (pending > 0) return 'pending';
  if (failed > 0 && completed === 0) return 'failed';
  if (failed > 0) return 'partial';
  return 'completed';
}

function isGooglePhotosShare(url) {
  try {
    const u = new URL(url);
    const host = u.hostname;
    if (host === 'photos.app.goo.gl' || host === 'goo.gl') return true;
    if (host === 'photos.google.com' && u.pathname.startsWith('/share/')) return true;
    return false;
  } catch (e) {
    return false;
  }
}

const IMAGE_EXT_RE = /\.(jpe?g|png|gif|webp|bmp|svg|avif|ico)(\?|$)/i;
const VIDEO_EXT_RE = /\.(mp4|webm|mov|m4v|mkv|avi|flv|wmv|ts|m3u8|mpd)(\?|$)/i;
const MEDIA_EXT_RE = /\.(jpe?g|png|gif|webp|bmp|svg|avif|ico|mp4|webm|mov|m4v|mkv|avi|flv|wmv|ts|m3u8|mpd|mp3|wav|ogg|flac|aac|m4a|pdf|zip|rar|7z|gz|tar|doc|docx|xls|xlsx|ppt|pptx|txt|csv|json|xml|html|css|js|wasm|exe|apk|dmg|iso|bin)(\?|$)/i;

function isImageUrl(url) {
  try {
    const u = new URL(url);
    return IMAGE_EXT_RE.test(u.pathname) || u.hostname.endsWith('googleusercontent.com');
  } catch (e) {
    return false;
  }
}

function isVideoUrl(url) {
  try {
    const u = new URL(url);
    return VIDEO_EXT_RE.test(u.pathname);
  } catch (e) {
    return false;
  }
}

function isDirectFileUrl(url) {
  try {
    const u = new URL(url);
    return MEDIA_EXT_RE.test(u.pathname) || u.hostname.endsWith('googleusercontent.com');
  } catch (e) {
    return false;
  }
}

function isWebPage(url) {
  try {
    const u = new URL(url);
    if (isGooglePhotosShare(url)) return false;
    if (isDirectFileUrl(url)) return false;
    return u.protocol === 'http:' || u.protocol === 'https:';
  } catch (e) {
    return false;
  }
}

function extractWebMedia(html, baseUrl) {
  const urls = new Set();
  // <img src="...">
  const imgRe = /<img[^>]+src=["']([^"']+)["']/gi;
  let m;
  while ((m = imgRe.exec(html)) !== null) {
    try {
      const abs = new URL(m[1], baseUrl).href;
      if (isDirectFileUrl(abs)) urls.add(abs);
    } catch (e) {}
  }
  // <video src="..."> / <video><source src="...">
  const videoRe = /<video[^>]*(?:src=["']([^"']+)["'])?/gi;
  while ((m = videoRe.exec(html)) !== null) {
    if (m[1]) {
      try {
        const abs = new URL(m[1], baseUrl).href;
        urls.add(abs);
      } catch (e) {}
    }
  }
  const sourceRe = /<source[^>]+src=["']([^"']+)["']/gi;
  while ((m = sourceRe.exec(html)) !== null) {
    try {
      const abs = new URL(m[1], baseUrl).href;
      urls.add(abs);
    } catch (e) {}
  }
  // data-src / data-original（懒加载）
  const lazyRe = /data-(?:src|original|lazy-src)=["']([^"']+)["']/gi;
  while ((m = lazyRe.exec(html)) !== null) {
    try {
      const abs = new URL(m[1], baseUrl).href;
      if (isDirectFileUrl(abs)) urls.add(abs);
    } catch (e) {}
  }
  // srcset
  const srcsetRe = /srcset=["']([^"']+)["']/gi;
  while ((m = srcsetRe.exec(html)) !== null) {
    for (const part of m[1].split(',')) {
      const src = part.trim().split(/\s+/)[0];
      if (!src) continue;
      try {
        const abs = new URL(src, baseUrl).href;
        if (isDirectFileUrl(abs)) urls.add(abs);
      } catch (e) {}
    }
  }
  // CSS background-image: url(...)
  const bgRe = /background(?:-image)?\s*:\s*url\(["']?([^"')]+)["']?\)/gi;
  while ((m = bgRe.exec(html)) !== null) {
    try {
      const abs = new URL(m[1], baseUrl).href;
      if (isDirectFileUrl(abs)) urls.add(abs);
    } catch (e) {}
  }
  // 直接出现在 HTML 中的媒体文件链接（mp4/webm/jpg/png 等）
  const urlRe = /https?:\/\/[^\s"'<>]+\.(?:jpe?g|png|gif|webp|bmp|svg|avif|mp4|webm|mov|m4v|mkv|mp3|wav|ogg|flac|pdf|zip)(?:\?[^\s"'<>]*)?/gi;
  while ((m = urlRe.exec(html)) !== null) {
    try {
      const abs = new URL(m[0]).href;
      urls.add(abs);
    } catch (e) {}
  }
  return Array.from(urls);
}

async function fetchWebPageImages(pageUrl) {
  const resp = await fetch(pageUrl, {
    signal: AbortSignal.timeout(DOWNLOAD_TIMEOUT),
    redirect: 'follow',
    headers: {
      'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
      'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7',
      'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
      'Accept-Encoding': 'gzip, deflate, br',
      'Referer': new URL(pageUrl).origin + '/',
      'Connection': 'keep-alive',
      'Upgrade-Insecure-Requests': '1',
      'Sec-Fetch-Dest': 'document',
      'Sec-Fetch-Mode': 'navigate',
      'Sec-Fetch-Site': 'same-origin',
      'Sec-Fetch-User': '?1',
      'Cache-Control': 'max-age=0',
      'sec-ch-ua': '"Google Chrome";v="131", "Chromium";v="131", "Not_A Brand";v="24"',
      'sec-ch-ua-mobile': '?0',
      'sec-ch-ua-platform': '"Windows"',
    },
  });
  if (!resp.ok) throw new Error('网页打开失败: HTTP ' + resp.status);
  const html = await resp.text();
  const urls = extractWebMedia(html, pageUrl);
  if (!urls.length) throw new Error('未从该网页解析到图片或视频');
  const title = extractPageTitle(html);
  return { title, urls };
}

function upgradeGoogleImageUrl(url) {
  try {
    const u = new URL(url);
    if (!u.hostname.endsWith('googleusercontent.com')) return url;
    const base = url.split('=')[0];
    return base + '=d';
  } catch (e) {
    return url;
  }
}

function extractGoogleImageUrls(html) {
  const re = /https:\/\/lh[0-9]\.googleusercontent\.com\/pw\/([A-Za-z0-9_-]+)/g;
  const seen = new Set();
  const urls = [];
  let m;
  while ((m = re.exec(html)) !== null) {
    if (seen.has(m[1])) continue;
    seen.add(m[1]);
    urls.push('https://lh3.googleusercontent.com/pw/' + m[1] + '=d');
  }
  return urls;
}

function extractPageTitle(html) {
  const m = html.match(/<title[^>]*>([^<]+)<\/title>/i);
  if (!m) return '';
  return m[1].trim()
    .replace(/\s+/g, '-')
    .replace(/[\[\](){}]/g, '')
    .replace(/[\/\\?%*:|"<>#&=]/g, '')
    .replace(/-+/g, '-')
    .replace(/^-|-$/g, '');
}

async function expandGooglePhotosAlbum(shareUrl) {
  const resp = await fetch(shareUrl, {
    signal: AbortSignal.timeout(DOWNLOAD_TIMEOUT),
    redirect: 'follow',
    headers: {
      'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
      'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7',
      'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
      'Referer': 'https://photos.google.com/',
      'Upgrade-Insecure-Requests': '1',
      'Sec-Fetch-Dest': 'document',
      'Sec-Fetch-Mode': 'navigate',
      'Sec-Fetch-Site': 'same-origin',
      'sec-ch-ua': '"Google Chrome";v="131", "Chromium";v="131", "Not_A Brand";v="24"',
      'sec-ch-ua-mobile': '?0',
      'sec-ch-ua-platform': '"Windows"',
    },
  });
  if (!resp.ok) throw new Error('Google 相册页面打开失败: HTTP ' + resp.status);
  const html = await resp.text();
  const urls = extractGoogleImageUrls(html);
  if (!urls.length) throw new Error('未从 Google 相册解析到图片，请确认链接可公开访问');
  const title = extractPageTitle(html);
  return { title, urls };
}

async function expandSubmitUrls(rawUrls, albumPath) {
  const out = [];
  const seen = new Set();
  let seq = 0;
  for (const raw of rawUrls) {
    const url = String(raw || '').trim();
    if (!url) continue;
    if (isGooglePhotosShare(url)) {
      const { title, urls } = await expandGooglePhotosAlbum(url);
      const effectiveTitle = albumPath === 'google' ? 'google' : title;
      for (const p of urls) {
        if (seen.has(p)) continue;
        seen.add(p);
        seq++;
        out.push({ url: p, title: effectiveTitle, seq, sourceUrl: url });
      }
    } else if (isWebPage(url)) {
      const { title, urls } = await fetchWebPageImages(url);
      for (const p of urls) {
        if (seen.has(p)) continue;
        seen.add(p);
        seq++;
        out.push({ url: p, title, seq, sourceUrl: url });
      }
    } else {
      const upgraded = upgradeGoogleImageUrl(url);
      if (seen.has(upgraded)) continue;
      seen.add(upgraded);
      out.push({ url: upgraded, title: '', seq: 0, sourceUrl: '' });
    }
  }
  return out;
}

/** 初始化 D1 表（自动迁移新列） */
async function initDB(env) {
  // 1. 确保表存在（老结构建表）
  await env.DB.prepare(`
    CREATE TABLE IF NOT EXISTS tasks (
      id TEXT PRIMARY KEY,
      original_url TEXT NOT NULL,
      r2_key TEXT NOT NULL,
      r2_url TEXT NOT NULL,
      status TEXT DEFAULT 'pending',
      batch_id TEXT,
      file_size INTEGER,
      error TEXT,
      created_at INTEGER,
      completed_at INTEGER
    )
  `).run();

  // 2. 逐列迁移（列已存在时静默失败）
  const cols = ['source_url TEXT', 'image_name TEXT', 'content_hash TEXT', 'md5_hash TEXT', 'sha1_hash TEXT'];
  for (const col of cols) {
    try { await env.DB.prepare('ALTER TABLE tasks ADD COLUMN ' + col).run(); } catch (e) {}
  }

  // 3. 建索引
  await env.DB.batch([
    env.DB.prepare('CREATE INDEX IF NOT EXISTS idx_url ON tasks(original_url)'),
    env.DB.prepare('CREATE INDEX IF NOT EXISTS idx_status ON tasks(status)'),
    env.DB.prepare('CREATE INDEX IF NOT EXISTS idx_batch ON tasks(batch_id)'),
    env.DB.prepare('CREATE INDEX IF NOT EXISTS idx_hash ON tasks(content_hash)'),
    env.DB.prepare('CREATE INDEX IF NOT EXISTS idx_md5 ON tasks(md5_hash)'),
    env.DB.prepare('CREATE INDEX IF NOT EXISTS idx_sha1 ON tasks(sha1_hash)'),
  ]);
}

// ==================== 下载并存储到 R2 ====================

/** 计算 ArrayBuffer 的 MD5 十六进制 hash */
function md5Buffer(buf) {
  function safeAdd(x, y) {
    var lsw = (x & 0xFFFF) + (y & 0xFFFF);
    var msw = (x >> 16) + (y >> 16) + (lsw >> 16);
    return (msw << 16) | (lsw & 0xFFFF);
  }
  function rotl(num, cnt) {
    return (num << cnt) | (num >>> (32 - cnt));
  }
  function md5cycle(x, k) {
    var a = x[0], b = x[1], c = x[2], d = x[3];
    a = ff(a, b, c, d, k[0], 7, -680876936); d = ff(d, a, b, c, k[1], 12, -389564586);
    c = ff(c, d, a, b, k[2], 17, 606105819); b = ff(b, c, d, a, k[3], 22, -1044525330);
    a = ff(a, b, c, d, k[4], 7, -176418897); d = ff(d, a, b, c, k[5], 12, 1200080426);
    c = ff(c, d, a, b, k[6], 17, -1473231341); b = ff(b, c, d, a, k[7], 22, -45705983);
    a = ff(a, b, c, d, k[8], 7, 1770035416); d = ff(d, a, b, c, k[9], 12, -1958414417);
    c = ff(c, d, a, b, k[10], 17, -42063); b = ff(b, c, d, a, k[11], 22, -1990404162);
    a = ff(a, b, c, d, k[12], 7, 1804603682); d = ff(d, a, b, c, k[13], 12, -40341101);
    c = ff(c, d, a, b, k[14], 17, -1502002290); b = ff(b, c, d, a, k[15], 22, 1236535329);
    a = gg(a, b, c, d, k[1], 5, -165796510); d = gg(d, a, b, c, k[6], 9, -1069501632);
    c = gg(c, d, a, b, k[11], 14, 643717713); b = gg(b, c, d, a, k[0], 20, -373897302);
    a = gg(a, b, c, d, k[5], 5, -701558691); d = gg(d, a, b, c, k[10], 9, 38016083);
    c = gg(c, d, a, b, k[15], 14, -660478335); b = gg(b, c, d, a, k[4], 20, -405537848);
    a = gg(a, b, c, d, k[9], 5, 568446438); d = gg(d, a, b, c, k[14], 9, -1019803690);
    c = gg(c, d, a, b, k[3], 14, -187363961); b = gg(b, c, d, a, k[8], 20, 1163531501);
    a = gg(a, b, c, d, k[13], 5, -1444681467); d = gg(d, a, b, c, k[2], 9, -51403784);
    c = gg(c, d, a, b, k[7], 14, 1735328473); b = gg(b, c, d, a, k[12], 20, -1926607734);
    a = hh(a, b, c, d, k[5], 4, -378558); d = hh(d, a, b, c, k[8], 11, -2022574463);
    c = hh(c, d, a, b, k[11], 16, 1839030562); b = hh(b, c, d, a, k[14], 23, -35309556);
    a = hh(a, b, c, d, k[1], 4, -1530992060); d = hh(d, a, b, c, k[4], 11, 1272893353);
    c = hh(c, d, a, b, k[7], 16, -155497632); b = hh(b, c, d, a, k[10], 23, -1094730640);
    a = hh(a, b, c, d, k[13], 4, 681279174); d = hh(d, a, b, c, k[0], 11, -358537222);
    c = hh(c, d, a, b, k[3], 16, -722521979); b = hh(b, c, d, a, k[6], 23, 76029189);
    a = hh(a, b, c, d, k[9], 4, -640364487); d = hh(d, a, b, c, k[12], 11, -421815835);
    c = hh(c, d, a, b, k[15], 16, 530742520); b = hh(b, c, d, a, k[2], 23, -995338651);
    a = ii(a, b, c, d, k[0], 6, -198630844); d = ii(d, a, b, c, k[7], 10, 1126891415);
    c = ii(c, d, a, b, k[14], 15, -1416354905); b = ii(b, c, d, a, k[5], 21, -57434055);
    a = ii(a, b, c, d, k[12], 6, 1700485571); d = ii(d, a, b, c, k[3], 10, -1894986606);
    c = ii(c, d, a, b, k[10], 15, -1051523); b = ii(b, c, d, a, k[1], 21, -2054922799);
    a = ii(a, b, c, d, k[8], 6, 1873313359); d = ii(d, a, b, c, k[15], 10, -30611744);
    c = ii(c, d, a, b, k[6], 15, -1560198380); b = ii(b, c, d, a, k[13], 21, 1309151649);
    a = ii(a, b, c, d, k[4], 6, -145523070); d = ii(d, a, b, c, k[11], 10, -1120210379);
    c = ii(c, d, a, b, k[2], 15, 718787259); b = ii(b, c, d, a, k[9], 21, -343485551);
    x[0] = safeAdd(a, x[0]); x[1] = safeAdd(b, x[1]); x[2] = safeAdd(c, x[2]); x[3] = safeAdd(d, x[3]);
  }
  function cmn(q, a, b, x, s, t) { a = safeAdd(safeAdd(a, q), safeAdd(x, t)); return safeAdd(rotl(a, s), b); }
  function ff(a, b, c, d, x, s, t) { return cmn((b & c) | (~b & d), a, b, x, s, t); }
  function gg(a, b, c, d, x, s, t) { return cmn((b & d) | (c & ~d), a, b, x, s, t); }
  function hh(a, b, c, d, x, s, t) { return cmn(b ^ c ^ d, a, b, x, s, t); }
  function ii(a, b, c, d, x, s, t) { return cmn(c ^ (b | ~d), a, b, x, s, t); }
  function md5blk(s) {
    var md5blks = [], i;
    for (i = 0; i < 64; i += 4) {
      md5blks[i >> 2] = s.charCodeAt(i) + (s.charCodeAt(i + 1) << 8) +
        (s.charCodeAt(i + 2) << 16) + (s.charCodeAt(i + 3) << 24);
    }
    return md5blks;
  }

  var bytes = new Uint8Array(buf);
  var n = bytes.length;
  var state = [1732584193, -271733879, -1732584194, 271733878];
  var i;
  for (i = 64; i <= n; i += 64) {
    md5cycle(state, md5blkFromArray(bytes, i - 64, i));
  }
  var tail = new Uint8Array(n < 64 ? n + 1 : ((n + 8) & ~63) + 1);
  for (i = 0; i < n; i++) tail[i] = bytes[i];
  tail[n] = 0x80;
  if (n >= 56) {
    // need extra block
  }
  tail[n] = 0x80;
  var totalLen = n * 8;
  tail[tail.length - 8] = totalLen & 0xFF;
  tail[tail.length - 7] = (totalLen >>> 8) & 0xFF;
  tail[tail.length - 6] = (totalLen >>> 16) & 0xFF;
  tail[tail.length - 5] = (totalLen >>> 24) & 0xFF;
  for (i = 0; i < tail.length; i += 64) {
    md5cycle(state, md5blkFromArray(tail, i, i + 64));
  }

  function md5blkFromArray(arr, start, end) {
    var md5blks = [];
    for (var i = start; i < end; i += 4) {
      md5blks[(i - start) >> 2] = arr[i] + (arr[i + 1] << 8) + (arr[i + 2] << 16) + (arr[i + 3] << 24);
    }
    return md5blks;
  }

  var hex_chr = '0123456789abcdef'.split('');
  function rhex(n) {
    var s = '', j;
    for (j = 0; j < 4; j++) s += hex_chr[(n >> (j * 8 + 4)) & 0x0F] + hex_chr[(n >> (j * 8)) & 0x0F];
    return s;
  }
  return rhex(state[0]) + rhex(state[1]) + rhex(state[2]) + rhex(state[3]);
}

/** 计算 ArrayBuffer 的 SHA-1 十六进制 hash */
async function sha1Buffer(buf) {
  const hash = await crypto.subtle.digest('SHA-1', buf);
  return Array.from(new Uint8Array(hash)).map(b => b.toString(16).padStart(2, '0')).join('');
}

/** 计算 ArrayBuffer 的 SHA-256 十六进制 hash */
async function sha256Buffer(buf) {
  const hash = await crypto.subtle.digest('SHA-256', buf);
  return Array.from(new Uint8Array(hash)).map(b => b.toString(16).padStart(2, '0')).join('');
}

/** 计算所有 hash */
async function computeHashes(buf) {
  const [md5, sha1, sha256] = await Promise.all([
    Promise.resolve(md5Buffer(buf)),
    sha1Buffer(buf),
    sha256Buffer(buf),
  ]);
  return { md5, sha1, sha256 };
}

async function downloadAndStore(url, key, env, meta) {
  const resp = await fetch(url, {
    signal: AbortSignal.timeout(DOWNLOAD_TIMEOUT),
    redirect: 'follow',
    headers: {
      'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
      'Referer': 'https://photos.google.com/',
      'Accept': 'image/*,application/octet-stream;q=0.9,*/*;q=0.8',
    },
  });

  if (!resp.ok) throw new Error('Download failed: HTTP ' + resp.status);

  const cl = parseInt(resp.headers.get('content-length') || '0');
  if (cl > MAX_FILE_SIZE) throw new Error('File too large: ' + cl + ' bytes');

  const contentType = resp.headers.get('content-type') || 'application/octet-stream';
  const buf = await resp.arrayBuffer();
  if (buf.byteLength > MAX_FILE_SIZE) throw new Error('File too large: ' + buf.byteLength + ' bytes');

  const hashes = await computeHashes(buf);

  const putOpts = { httpMetadata: { contentType } };
  const customMetadata = {
    md5: hashes.md5,
    sha1: hashes.sha1,
    sha256: hashes.sha256,
    content_hash: hashes.sha256,
  };
  if (meta) {
    if (meta.sourceUrl) customMetadata.source_url = meta.sourceUrl;
    if (meta.imageName) customMetadata.image_name = meta.imageName;
    if (meta.md) customMetadata.md = meta.md;
    if (meta.originalUrl) customMetadata.original_url = meta.originalUrl;
  }
  putOpts.customMetadata = customMetadata;

  await env.IMAGES.put(key, buf, putOpts);
  return { size: buf.byteLength, contentType, ...hashes };
}

// ==================== 处理待下载任务 ====================

async function processPending(env, max) {
  const pending = await env.DB.prepare(
    'SELECT * FROM tasks WHERE status = ? LIMIT ?'
  ).bind('pending', max || BATCH_SIZE).all();

  const results = [];
  for (const task of pending.results || []) {
    try {
      const imageName = task.image_name || task.r2_key.split('/').pop();
      const md = '![' + imageName + '](' + task.r2_url + ')';
      const meta = {
        sourceUrl: task.source_url || '',
        imageName,
        md,
        originalUrl: task.original_url,
      };

      // 下载并计算 hash
      const resp = await fetch(task.original_url, {
        signal: AbortSignal.timeout(DOWNLOAD_TIMEOUT),
        redirect: 'follow',
        headers: {
          'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
          'Referer': 'https://photos.google.com/',
          'Accept': 'image/*,application/octet-stream;q=0.9,*/*;q=0.8',
        },
      });
      if (!resp.ok) throw new Error('Download failed: HTTP ' + resp.status);
      const cl = parseInt(resp.headers.get('content-length') || '0');
      if (cl > MAX_FILE_SIZE) throw new Error('File too large: ' + cl + ' bytes');
      const contentType = resp.headers.get('content-type') || 'application/octet-stream';
      const buf = await resp.arrayBuffer();
      if (buf.byteLength > MAX_FILE_SIZE) throw new Error('File too large: ' + buf.byteLength + ' bytes');
      const hashes = await computeHashes(buf);

      // 查重：相同 sha256 已存在则跳过存储
      const dup = await env.DB.prepare(
        "SELECT r2_url FROM tasks WHERE content_hash = ? AND status = 'completed' LIMIT 1"
      ).bind(hashes.sha256).first();

      if (dup) {
        await env.DB.prepare(
          'UPDATE tasks SET status = ?, content_hash = ?, md5_hash = ?, sha1_hash = ?, file_size = ?, completed_at = ?, r2_url = ?, r2_key = ? WHERE id = ?'
        ).bind('completed', hashes.sha256, hashes.md5, hashes.sha1, buf.byteLength, Date.now(), dup.r2_url, '', task.id).run();
        results.push({ id: task.id, status: 'duplicate', r2_url: dup.r2_url, md5: hashes.md5, sha1: hashes.sha1, sha256: hashes.sha256 });
        continue;
      }

      // 存入 R2（含元数据）
      const putOpts = { httpMetadata: { contentType } };
      const customMetadata = { md5: hashes.md5, sha1: hashes.sha1, sha256: hashes.sha256, content_hash: hashes.sha256 };
      if (meta.sourceUrl) customMetadata.source_url = meta.sourceUrl;
      if (meta.imageName) customMetadata.image_name = meta.imageName;
      if (meta.md) customMetadata.md = meta.md;
      if (meta.originalUrl) customMetadata.original_url = meta.originalUrl;
      putOpts.customMetadata = customMetadata;
      await env.IMAGES.put(task.r2_key, buf, putOpts);

      await env.DB.prepare(
        'UPDATE tasks SET status = ?, file_size = ?, content_hash = ?, md5_hash = ?, sha1_hash = ?, completed_at = ? WHERE id = ?'
      ).bind('completed', buf.byteLength, hashes.sha256, hashes.md5, hashes.sha1, Date.now(), task.id).run();
      results.push({ id: task.id, status: 'completed', md5: hashes.md5, sha1: hashes.sha1, sha256: hashes.sha256 });
    } catch (err) {
      await env.DB.prepare(
        'UPDATE tasks SET status = ?, error = ? WHERE id = ?'
      ).bind('failed', err.message, task.id).run();
      results.push({ id: task.id, status: 'failed', error: err.message });
    }
  }
  return results;
}

async function remainingPending(env) {
  const row = await env.DB.prepare(
    'SELECT COUNT(*) as c FROM tasks WHERE status = ?'
  ).bind('pending').first();
  return row && row.c ? Number(row.c) : 0;
}

function processSecret(env) {
  return env.PROCESS_KEY || env.SECRET_KEY || '';
}

function workerOrigin(env, origin) {
  const base = origin || env.BASE_URL || '';
  return String(base).replace(/\/$/, '');
}

async function kickNextBatch(env, origin) {
  const left = await remainingPending(env);
  if (left <= 0) return;
  const secret = processSecret(env);
  const base = workerOrigin(env, origin);
  if (!secret || !base) return;
  await fetch(base + '/api/process', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'X-Secret-Key': secret,
      'X-Internal-Kick': '1',
    },
  });
}

// ==================== API 处理器 ====================

/** 统一 JSON 响应格式 */
function json(data, status) {
  return new Response(JSON.stringify(data, null, 2), {
    status: status || 200,
    headers: { 'Content-Type': 'application/json; charset=utf-8' },
  });
}

/** 成功响应 */
function ok(data) {
  return json({ success: true, data });
}

/** 错误响应 */
function fail(error, code, status) {
  return json({ success: false, error, code: code || 'UNKNOWN' }, status || 400);
}

/** POST /api/submit — 提交下载链接 */
async function handleSubmit(request, env, ctx) {
  if (!checkSecret(request, env)) return fail('密钥无效', 'UNAUTHORIZED', 401);
  await initDB(env);

  let body;
  try { body = await request.json(); } catch (e) { return fail('Invalid JSON', 'BAD_REQUEST'); }

  const rawUrls = body.urls || body.链接;
  if (!Array.isArray(rawUrls) || rawUrls.length === 0)
    return fail('urls 必须是非空数组', 'BAD_REQUEST');
  if (rawUrls.length > 200)
    return fail('每次最多 200 个链接，请分批提交', 'LIMIT_EXCEEDED');

  let basePath = String(body.path || body.路径 || DEFAULT_PATH || '').trim();
  basePath = basePath.replace(/^\/+|\/+$/g, '').replace(/\/+/g, '/');
  if (basePath) basePath = basePath.replace(/[\\?%*:|"<>#&=]/g, '');

  const albumPath = String(body.albumPath || body.相册路径 || 'title').trim();

  let urls;
  try {
    urls = await expandSubmitUrls(rawUrls, albumPath);
  } catch (e) {
    return fail(String(e.message || e), 'PARSE_ERROR');
  }
  if (!urls.length) return fail('未解析到可下载的链接', 'NO_URLS');
  if (urls.length > 200)
    return fail('解析后超过 200 个，请拆成多个相册或分批提交', 'LIMIT_EXCEEDED');

  const batchId = generateBatchId();
  const items = [];

  for (const item of urls) {
    const url = item.url;
    const existing = await env.DB.prepare(
      'SELECT * FROM tasks WHERE original_url = ? LIMIT 1'
    ).bind(url).first();

    if (existing && existing.status === 'completed') {
      items.push({
        original_url: url,
        r2_url: existing.r2_url,
        status: 'completed',
        note: '已存储（去重命中）',
      });
      continue;
    }

    const key = await generateKey(url, item.title, item.seq, basePath);
    const r2Url = env.R2_PUBLIC_URL + '/' + key;
    const imageName = item.seq ? String(item.seq).padStart(3, '0') + '-' + key.split('/').pop() : key.split('/').pop();
    const sourceUrl = item.sourceUrl || '';

    if (existing) {
      await env.DB.prepare(
        'UPDATE tasks SET status = ?, batch_id = ?, source_url = ?, image_name = ? WHERE id = ?'
      ).bind('pending', batchId, sourceUrl, imageName, existing.id).run();
    } else {
      await env.DB.prepare(
        'INSERT INTO tasks (id, original_url, r2_key, r2_url, status, batch_id, created_at, source_url, image_name) VALUES (?,?,?,?,?,?,?,?,?)'
      ).bind(crypto.randomUUID(), url, key, r2Url, 'pending', batchId, Date.now(), sourceUrl, imageName).run();
    }

    items.push({
      original_url: url,
      r2_url: r2Url,
      status: 'pending',
      note: '已加入下载队列',
    });
  }

  ctx.waitUntil(kickNextBatch(env, new URL(request.url).origin));

  return ok({
    batch_id: batchId,
    total: urls.length,
    pending: urls.length,
    items,
    message: '提交成功，后台自动消化积压',
  });
}

/** GET /api/query?url=xxx — 查询单个链接是否已存储 */
async function handleQuery(request, env) {
  if (!checkSecret(request, env)) return fail('密钥无效', 'UNAUTHORIZED', 401);
  await initDB(env);

  const url = new URL(request.url).searchParams.get('url');
  if (!url) return fail('需要 url 参数', 'BAD_REQUEST');

  const task = await env.DB.prepare(
    'SELECT * FROM tasks WHERE original_url = ? LIMIT 1'
  ).bind(url).first();

  if (!task) return ok({ url, stored: false, status: 'not_found' });

  return ok({
    url,
    stored: task.status === 'completed',
    status: task.status,
    r2_url: task.r2_url,
    file_size: task.file_size,
    md5: task.md5_hash,
    sha1: task.sha1_hash,
    sha256: task.content_hash,
    error: task.error,
    completed_at: task.completed_at,
  });
}

/** GET /api/status?batch_id=xxx — 查询批次进度 */
async function handleStatus(request, env) {
  if (!checkSecret(request, env)) return fail('密钥无效', 'UNAUTHORIZED', 401);
  await initDB(env);

  const batchId = new URL(request.url).searchParams.get('batch_id');
  if (!batchId) return fail('需要 batch_id 参数', 'BAD_REQUEST');

  const stats = await env.DB.prepare(`
    SELECT
      COUNT(*) as total,
      SUM(CASE WHEN status='completed' THEN 1 ELSE 0 END) as completed,
      SUM(CASE WHEN status='pending' THEN 1 ELSE 0 END) as pending,
      SUM(CASE WHEN status='failed' THEN 1 ELSE 0 END) as failed
    FROM tasks WHERE batch_id = ?
  `).bind(batchId).first();

  const tasks = await env.DB.prepare(
    'SELECT original_url, r2_url, status, file_size, error, created_at, completed_at, md5_hash, sha1_hash, content_hash, image_name FROM tasks WHERE batch_id = ? ORDER BY created_at ASC'
  ).bind(batchId).all();

  const items = (tasks.results || []).map((t, i) => ({
    index: i + 1,
    original_url: t.original_url,
    r2_url: t.r2_url,
    status: t.status,
    file_size: t.file_size,
    md5: t.md5_hash,
    sha1: t.sha1_hash,
    sha256: t.content_hash,
    image_name: t.image_name,
    error: t.error,
    created_at: t.created_at,
    completed_at: t.completed_at,
  }));

  return ok({
    batch_id: batchId,
    total: stats.total || 0,
    completed: stats.completed || 0,
    pending: stats.pending || 0,
    failed: stats.failed || 0,
    progress: stats.total > 0 ? Math.round((stats.completed || 0) / stats.total * 100) : 0,
    status: batchOverallStatus(stats.completed || 0, stats.pending || 0, stats.failed || 0),
    items,
  });
}

/** GET /api/batches — 批次列表 */
async function handleBatches(request, env) {
  if (!checkSecret(request, env)) return fail('密钥无效', 'UNAUTHORIZED', 401);
  await initDB(env);

  const params = new URL(request.url).searchParams;
  const limit = Math.min(Math.max(parseInt(params.get('limit') || '50', 10) || 50, 1), 100);
  const offset = Math.max(parseInt(params.get('offset') || '0', 10) || 0, 0);

  const rows = await env.DB.prepare(`
    SELECT
      batch_id,
      COUNT(*) as total,
      SUM(CASE WHEN status='completed' THEN 1 ELSE 0 END) as completed,
      SUM(CASE WHEN status='pending' THEN 1 ELSE 0 END) as pending,
      SUM(CASE WHEN status='failed' THEN 1 ELSE 0 END) as failed,
      MIN(created_at) as created_at
    FROM tasks
    WHERE batch_id IS NOT NULL AND batch_id != ''
    GROUP BY batch_id
    ORDER BY created_at DESC
    LIMIT ? OFFSET ?
  `).bind(limit, offset).all();

  const items = (rows.results || []).map((r) => {
    const total = r.total || 0;
    const completed = r.completed || 0;
    const pending = r.pending || 0;
    const failed = r.failed || 0;
    return {
      batch_id: r.batch_id,
      total,
      completed,
      pending,
      failed,
      progress: total > 0 ? Math.round(completed / total * 100) : 0,
      status: batchOverallStatus(completed, pending, failed),
      created_at: r.created_at,
    };
  });

  return ok({ total: items.length, limit, offset, items });
}

/** GET /api/health — 健康检查 */
async function handleHealth(env) {
  let dbOk = false;
  let r2Ok = false;
  try { await env.DB.prepare('SELECT 1').first(); dbOk = true; } catch (e) {}
  try { await env.IMAGES.head('__health__'); r2Ok = true; } catch (e) { r2Ok = true; }
  return ok({
    status: dbOk && r2Ok ? 'ok' : 'degraded',
    db: dbOk,
    r2: r2Ok,
    timestamp: Date.now(),
  });
}

/** POST /api/process — 手动触发处理 */
async function handleProcess(request, env, ctx) {
  if (!checkSecret(request, env)) return fail('密钥无效', 'UNAUTHORIZED', 401);
  await initDB(env);
  const results = await processPending(env, BATCH_SIZE);
  const remaining = await env.DB.prepare(
    "SELECT COUNT(*) as c FROM tasks WHERE status = 'pending'"
  ).first();
  return ok({
    processed: results.length,
    remaining: remaining?.c || 0,
    results,
  });
}

/** GET /api/process-pending — 定时推进 */
async function handleProcessPendingExternal(request, env) {
  if (!checkSecret(request, env)) return fail('密钥无效', 'UNAUTHORIZED', 401);
  await initDB(env);
  const results = await processPending(env, MAX_PER_RUN);
  const remaining = await env.DB.prepare(
    "SELECT COUNT(*) as c FROM tasks WHERE status = 'pending'"
  ).first();
  return ok({
    processed: results.length,
    remaining: remaining?.c || 0,
    results,
  });
}

/** GET /api/hash — 按 hash 查重 */
async function handleHashQuery(request, env) {
  if (!checkSecret(request, env)) return fail('密钥无效', 'UNAUTHORIZED', 401);
  await initDB(env);

  const params = new URL(request.url).searchParams;
  const sha256 = params.get('hash') || params.get('sha256') || '';
  const md5 = params.get('md5') || '';
  const sha1 = params.get('sha1') || '';

  if (!sha256 && !md5 && !sha1) return fail('需要 hash / sha256 / md5 / sha1 参数', 'BAD_REQUEST');

  let task = null;
  if (sha256) {
    task = await env.DB.prepare(
      "SELECT * FROM tasks WHERE content_hash = ? AND status = 'completed' LIMIT 1"
    ).bind(sha256).first();
  }
  if (!task && md5) {
    task = await env.DB.prepare(
      "SELECT * FROM tasks WHERE md5_hash = ? AND status = 'completed' LIMIT 1"
    ).bind(md5).first();
  }
  if (!task && sha1) {
    task = await env.DB.prepare(
      "SELECT * FROM tasks WHERE sha1_hash = ? AND status = 'completed' LIMIT 1"
    ).bind(sha1).first();
  }

  if (!task) return ok({ exists: false, md5, sha1, sha256 });

  return ok({
    exists: true,
    r2_url: task.r2_url,
    file_size: task.file_size,
    md5: task.md5_hash,
    sha1: task.sha1_hash,
    sha256: task.content_hash,
    image_name: task.image_name,
    source_url: task.source_url,
    original_url: task.original_url,
    completed_at: task.completed_at,
  });
}

/** POST /api/retry — 重试失败任务 */
async function handleRetry(request, env) {
  if (!checkSecret(request, env)) return fail('密钥无效', 'UNAUTHORIZED', 401);
  await initDB(env);

  let body;
  try { body = await request.json(); } catch (e) { return fail('Invalid JSON', 'BAD_REQUEST'); }

  const batchId = String(body.batch_id || '').trim();
  if (!batchId) return fail('需要 batch_id', 'BAD_REQUEST');

  const result = await env.DB.prepare(
    "UPDATE tasks SET status = 'pending', error = NULL, updated_at = strftime('%s','now') WHERE batch_id = ? AND status = 'failed'"
  ).bind(batchId).run();

  const count = result.meta?.changes || 0;
  return ok({ batch_id: batchId, retried: count });
}

/** GET /api/batch-hashes?batch_id=xxx — 按批次查询所有文件的 hash */
async function handleBatchHashes(request, env) {
  if (!checkSecret(request, env)) return fail('密钥无效', 'UNAUTHORIZED', 401);
  await initDB(env);

  const batchId = new URL(request.url).searchParams.get('batch_id');
  if (!batchId) return fail('需要 batch_id 参数', 'BAD_REQUEST');

  const rows = await env.DB.prepare(
    'SELECT original_url, r2_url, status, file_size, md5_hash, sha1_hash, content_hash, image_name FROM tasks WHERE batch_id = ? ORDER BY created_at ASC'
  ).bind(batchId).all();

  const items = (rows.results || []).map((t) => ({
    original_url: t.original_url,
    r2_url: t.r2_url,
    status: t.status,
    file_size: t.file_size,
    md5: t.md5_hash,
    sha1: t.sha1_hash,
    sha256: t.content_hash,
    image_name: t.image_name,
  }));

  return ok({ batch_id: batchId, count: items.length, items });
}

/** POST /api/parse — 解析 Google 相册分享页或普通网页 */
async function handleParse(request, env) {
  if (!checkSecret(request, env)) return fail('密钥无效', 'UNAUTHORIZED', 401);

  let body;
  try { body = await request.json(); } catch (e) { return fail('Invalid JSON', 'BAD_REQUEST'); }

  const share = String(body.url || body.share || '').trim();
  if (!share) return fail('需要 url', 'BAD_REQUEST');

  try {
    let title, urls, type;
    if (isGooglePhotosShare(share)) {
      ({ title, urls } = await expandGooglePhotosAlbum(share));
      type = 'google_photos';
    } else if (isWebPage(share)) {
      ({ title, urls } = await fetchWebPageImages(share));
      type = 'webpage';
    } else {
      return fail('请输入 Google 相册分享链接或普通网页链接', 'UNSUPPORTED_URL');
    }
    return ok({ url: share, title, count: urls.length, urls, type });
  } catch (e) {
    return fail(String(e.message || e), 'PARSE_ERROR');
  }
}

// ==================== HTML 表单页面 ====================

function formPage() {
  return `<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>R2 Downloader</title>
<style>
*{margin:0;padding:0;box-sizing:border-box}
body{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;background:#f4f5f7;color:#1a1a1a;padding:20px}
.container{max-width:900px;margin:0 auto}
h1{margin-bottom:6px;color:#f38020;font-size:24px}
.subtitle{color:#666;margin-bottom:24px;font-size:14px}
.card{background:#fff;border-radius:12px;padding:24px;margin-bottom:20px;box-shadow:0 1px 3px rgba(0,0,0,.1)}
.card h2{margin-bottom:16px;font-size:18px}
label{display:block;margin-bottom:6px;font-weight:500;font-size:14px}
input[type=text],input[type=password],textarea{width:100%;padding:10px 12px;border:1px solid #ddd;border-radius:8px;font-size:14px;margin-bottom:14px}
textarea{min-height:150px;font-family:monospace;resize:vertical}
button{background:#f38020;color:#fff;border:none;padding:10px 24px;border-radius:8px;font-size:14px;cursor:pointer;font-weight:500}
button:hover{background:#e07010}
.result{margin-top:16px;padding:12px;background:#f8f9fa;border-radius:8px;font-size:13px;max-height:500px;overflow-y:auto}
.result pre{white-space:pre-wrap;word-break:break-all}
.tabs{display:flex;gap:4px;margin-bottom:20px;flex-wrap:wrap}
.tab{padding:8px 20px;border-radius:8px 8px 0 0;cursor:pointer;font-size:14px;font-weight:500;background:#e8e8e8}
.bid-link{color:#f38020;cursor:pointer;text-decoration:underline}
.tab.active{background:#f38020;color:#fff}
.tc{display:none}.tc.active{display:block}
.badge{display:inline-block;padding:2px 8px;border-radius:4px;font-size:12px;font-weight:500}
.b-completed{background:#d4edda;color:#155724}
.b-pending{background:#fff3cd;color:#856404}
.b-failed{background:#f8d7da;color:#721c24}
.b-partial{background:#ffe8cc;color:#9a5b00}
.hint{color:#666;font-size:12px;margin:-8px 0 14px}
.btn-row{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:8px}
button.secondary{background:#6b7280}
button.secondary:hover{background:#4b5563}
table{width:100%;border-collapse:collapse;font-size:13px;margin-top:8px}
th,td{padding:8px;text-align:left;border-bottom:1px solid #eee}
th{background:#f8f9fa}
.dot{display:inline-block;width:12px;height:12px;border-radius:50%;margin-right:6px}
.dot-ok{background:#28a745}.dot-err{background:#dc3545}
code{background:#eef;padding:2px 6px;border-radius:4px;font-size:13px}
.live{color:#f38020;font-size:12px;margin-left:8px}
.bar{display:inline-block;width:72px;height:8px;background:#eee;border-radius:4px;overflow:hidden;vertical-align:middle;margin-right:6px}
.bar>i{display:block;height:100%;background:#f38020}
</style>
</head>
<body>
<div class="container">
<h1>R2 Downloader</h1>
<p class="subtitle">批量下载图片/文件链接并存储到 Cloudflare R2</p>

<div class="tabs">
<div class="tab active" onclick="sw('submit')">提交下载</div>
<div class="tab" onclick="sw('query')">查询状态</div>
<div class="tab" onclick="sw('batches')">批次列表</div>
<div class="tab" onclick="sw('cron')">🔗 定时推进</div>
<div class="tab" onclick="sw('health')">连通性检测</div>
<div class="tab" onclick="sw('docs')">API 文档</div>
</div>

<!-- 提交下载 -->
<div class="tc active" id="t-submit">
<div class="card">
<h2>提交下载链接</h2>
<label>密钥 (Secret Key)</label>
<input type="password" id="sk1" placeholder="输入你的密钥">
<label>存储路径（可选，留空用默认）</label>
<input type="text" id="path1" placeholder="如 photos/vacation — 留空则用默认路径">
<label>Google 相册文件夹</label>
<div class="btn-row" style="margin-bottom:8px">
<label style="display:inline-flex;align-items:center;gap:4px;margin:0;font-weight:400"><input type="radio" name="albumPath" value="title" checked> 相册标题</label>
<label style="display:inline-flex;align-items:center;gap:4px;margin:0;font-weight:400"><input type="radio" name="albumPath" value="google"> google</label>
</div>
<p class="hint">选择 Google 相册图片的存储文件夹：用相册标题或统一放 google 目录。直接链接不受影响。</p>
<label>Google 相册分享页 / 普通网页</label>
<input type="text" id="share1" placeholder="https://photos.google.com/share/... 或 https://example.com/page/">
<p class="hint">支持 Google 相册分享链接和普通网页（自动提取页面中的图片），点「解析并填充」写入下方列表。</p>
<div class="btn-row">
<button type="button" class="secondary" onclick="parseShare()">解析并填充</button>
</div>
<label>图片/文件链接（每行一个，也支持网页链接）</label>
<textarea id="urls1" placeholder="https://example.com/image1.jpg&#10;https://lh3.googleusercontent.com/pw/...&#10;https://example.com/album-page/"></textarea>
<button onclick="submitUrls()">提交下载</button>
<div class="result" id="r1" style="display:none"></div>
</div>
</div>

<!-- 查询状态 -->
<div class="tc" id="t-query">
<div class="card">
<h2>查询单个链接是否已存储</h2>
<label>密钥</label>
<input type="password" id="sk2" placeholder="输入你的密钥">
<label>链接 URL</label>
<input type="text" id="qu" placeholder="https://example.com/image1.jpg">
<button onclick="queryOne()">查询</button>
<div class="result" id="r2" style="display:none"></div>
</div>
<div class="card">
<h2>查询批次进度</h2>
<label>密钥</label>
<input type="password" id="sk3" placeholder="输入你的密钥">
<label>批次 ID (Batch ID)</label>
<input type="text" id="bid" placeholder="从提交结果获取">
<div class="btn-row">
<button onclick="queryBatch()">查询进度</button>
<button type="button" class="secondary" id="btnProcess" onclick="continueProcess()">继续处理积压</button>
<button type="button" class="secondary" id="btnRetry" onclick="retryFailed()">重试失败项</button>
</div>
<div class="result" id="r3" style="display:none"></div>
</div>
</div>

<!-- 批次列表 -->
<div class="tc" id="t-batches">
<div class="card">
<h2>批次列表</h2>
<label>密钥</label>
<input type="password" id="sk4" placeholder="输入你的密钥">
<div class="btn-row">
<button id="btnBatches" onclick="listBatches()">刷新列表</button>
<button type="button" class="secondary" onclick="continueFromBatches()">继续处理积压</button>
</div>
<div class="result" id="r5" style="display:none"></div>
</div>
</div>

<!-- 🔗 定时推进 -->
<div class="tc" id="t-cron">
<div class="card">
<h2>🔗 外部定时推进链接</h2>
<p style="margin-bottom:12px;color:#666">将下方链接添加到外部定时任务，自动消化下载积压</p>
<label>密钥</label>
<input type="password" id="sk_cron" placeholder="输入密钥自动生成调用地址">
<p style="margin:8px 0 4px"><strong>GET 直接调用（复制到定时任务）：</strong></p>
<div class="url-box" id="cron_get_url">输入密钥自动生成</div>
<div class="btn-row">
<button type="button" onclick="copyCronGet()">复制 GET 链接</button>
</div>
<p style="margin:12px 0 4px"><strong>POST 调用：</strong></p>
<div class="url-box" id="cron_post_url">输入密钥自动生成</div>
<div class="btn-row">
<button type="button" onclick="copyCronPost()">复制 POST 信息</button>
</div>
<button style="margin-top:12px" onclick="cronTest()">立即测试调用</button>
<div class="result" id="r_cron" style="display:none"></div>
</div>
<div class="card">
<h2>配置说明</h2>
<p style="color:#666;font-size:14px;line-height:1.8">
推荐频率：每 1-2 分钟一次<br>
适用场景：
</p>
<ul style="margin-left:20px;margin-top:4px;color:#666;font-size:13px;line-height:1.8">
<li>cron-job.org / easyCron / UptimeRobot：直接粘贴 GET 链接</li>
<li>GitHub Actions schedule cron：用 curl 调用 GET 或 POST</li>
<li>服务器 crontab：<code>curl -s "你的地址?secret=密钥"</code> 每分钟执行</li>
<li>返回 <code>剩余待处理: 0</code> 表示全部完成，可暂停定时</li>
</ul>
<p style="margin-top:10px;color:#999;font-size:12px">Cloudflare Dashboard 部署时若未配置 Cron Triggers，此接口为唯一自动消化方式。若已在 Dashboard 开启 Cron Triggers（每分钟），则此接口可作为备用。</p>
</div>
</div>

<!-- 连通性检测 -->
<div class="tc" id="t-health">
<div class="card">
<h2>R2 / D1 连通性检测</h2>
<p style="margin-bottom:12px;color:#666">检测 R2 存储和 D1 数据库是否正常连接</p>
<button onclick="checkHealth()">开始检测</button>
<div class="result" id="r4" style="display:none"></div>
</div>
</div>

<!-- API 文档 -->
<div class="tc" id="t-docs">
<div class="card">
<h2>API 调用说明</h2>
<div style="font-size:14px;line-height:1.8">

<h3 style="margin:16px 0 8px">0. 解析 Google 相册分享页</h3>
<pre style="background:#f8f9fa;padding:12px;border-radius:8px;overflow-x:auto;font-size:12px">POST /api/parse
Header: X-Secret-Key: 你的密钥
Body:
{
  "url": "https://photos.google.com/share/...?key=..."
}

响应:
{
  "数量": 29,
  "链接": ["https://lh3.googleusercontent.com/pw/...=d"]
}</pre>
<p style="color:#666">页面上可在「Google 相册分享页」输入框粘贴链接，点「解析并填充」自动写入下方列表。</p>

<h3 style="margin:16px 0 8px">1. 提交下载</h3>
<pre style="background:#f8f9fa;padding:12px;border-radius:8px;overflow-x:auto;font-size:12px">POST /api/submit
Header: X-Secret-Key: 你的密钥
Body:
{
  "urls": ["https://example.com/1.jpg", "https://example.com/2.png"],
  "path": "photos/vacation"
}

响应:
{
  "batch_id": "uuid",
  "total": 2,
  "results": [
    {
      "original_url": "https://example.com/1.jpg",
      "r2_url": "https://pub-xxx.r2.dev/photos/vacation/a1b2c3....jpg",
      "status": "pending",
      "message": "已加入下载队列"
    }
  ]
}</pre>
<p style="color:#666">path 可选，指定 R2 存储路径前缀（如 photos/vacation），留空则用 DEFAULT_PATH。相册链接会自动附加「相册标题/序号-文件名」。urls 里可直接放 Google 相册公开分享链接，Worker 会解析出图片直链再入队。</p>

<h3 style="margin:16px 0 8px">2. 查询单个链接是否已存储</h3>
<pre style="background:#f8f9fa;padding:12px;border-radius:8px;overflow-x:auto;font-size:12px">GET /api/query?url=https://example.com/1.jpg&secret=你的密钥

响应:
{
  "url": "https://example.com/1.jpg",
  "stored": true,
  "status": "completed",
  "r2_url": "https://pub-xxx.r2.dev/a1b2c3....jpg",
  "file_size": 512000
}</pre>
<p style="color:#666">用原始 URL 查询，不需要知道 R2 key。status: completed=已存储, pending=下载中, failed=失败, not_found=未提交。</p>

<h3 style="margin:16px 0 8px">3. 查询批次进度</h3>
<pre style="background:#f8f9fa;padding:12px;border-radius:8px;overflow-x:auto;font-size:12px">GET /api/status?batch_id=10101220-a3f1&secret=你的密钥

响应:
{
  "batch_id": "uuid",
  "total": 100,
  "completed": 80,
  "pending": 15,
  "failed": 5,
  "progress": "80%"
}</pre>

<h3 style="margin:16px 0 8px">4. 批次列表</h3>
<pre style="background:#f8f9fa;padding:12px;border-radius:8px;overflow-x:auto;font-size:12px">GET /api/batches?secret=你的密钥
GET /api/batches?limit=50&offset=0&secret=你的密钥

响应:
{
  "总数": 2,
  "列表": [
    {
      "批次ID": "10101220-a3f1",
      "总数": 10,
      "已完成": 10,
      "待处理": 0,
      "失败": 0,
      "进度": "100%",
      "状态": "已完成",
      "创建时间": "2026/10/10 12:20:15"
    }
  ]
}</pre>

<h3 style="margin:16px 0 8px">5. 连通性检测（无需密钥）</h3>
<pre style="background:#f8f9fa;padding:12px;border-radius:8px;overflow-x:auto;font-size:12px">GET /api/health

响应:
{
  "overall": "healthy",
  "checks": {
    "r2": { "status": "ok", "message": "R2 写/读/删正常" },
    "d1": { "status": "ok", "message": "D1 连接正常" }
  }
}</pre>

<h3 style="margin:16px 0 8px">6. 手动触发处理（可选）</h3>
<pre style="background:#f8f9fa;padding:12px;border-radius:8px;overflow-x:auto;font-size:12px">POST /api/process
Header: X-Secret-Key: 你的密钥</pre>
<p style="color:#666">Cron 每分钟自动处理积压任务，也可手动触发。</p>

<h3 style="margin:16px 0 8px">7. 外部定时推进接口</h3>
<pre style="background:#f8f9fa;padding:12px;border-radius:8px;overflow-x:auto;font-size:12px">GET  /api/process-pending?secret=你的密钥
POST /api/process-pending
Header: X-Secret-Key: 你的密钥

响应:
{
  "状态": "已处理",
  "本次处理": 8,
  "剩余待处理": 12,
  "消息": "尚有任务，继续请求此接口",
  "结果": [...]
}</pre>
<p style="color:#666">专为外部定时任务设计（cron-job.org / GitHub Actions / crontab）。单次最多处理 48 张，每 1-2 分钟调用一次即可消化积压。</p>

<h3 style="margin:16px 0 8px">8. 按内容 Hash 查重</h3>
<pre style="background:#f8f9fa;padding:12px;border-radius:8px;overflow-x:auto;font-size:12px">GET /api/hash?hash=SHA256值&secret=你的密钥

响应（已存在）:
{
  "Hash": "a1b2c3...",
  "存在": true,
  "状态": "已完成",
  "R2链接": "https://pub-xxx.r2.dev/r2down/xxx.jpg",
  "文件大小": 512000,
  "图片名称": "001-hash.jpg",
  "来源地址": "https://photos.google.com/share/..."
}

响应（不存在）:
{
  "Hash": "a1b2c3...",
  "存在": false,
  "状态": "未找到"
}</pre>
<p style="color:#666">下载时自动计算文件 SHA-256 并存入 R2 元数据和 D1。相同内容的文件自动跳过存储，复用已有 R2 链接。</p>

<h3 style="margin:16px 0 8px">外部调用示例 (curl)</h3>
<pre style="background:#f8f9fa;padding:12px;border-radius:8px;overflow-x:auto;font-size:12px"># 提交
curl -X POST https://your-worker.workers.dev/api/submit \\
  -H "Content-Type: application/json" \\
  -H "X-Secret-Key: 你的密钥" \\
  -d '{"urls":["https://example.com/1.jpg"]}'

# 查询
curl "https://your-worker.workers.dev/api/query?url=https://example.com/1.jpg&secret=你的密钥"

# 进度
curl "https://your-worker.workers.dev/api/status?batch_id=10101220-a3f1&secret=你的密钥"

# 批次列表
curl "https://your-worker.workers.dev/api/batches?secret=你的密钥"

# 外部定时推进（每 1-2 分钟调用）
curl "https://your-worker.workers.dev/api/process-pending?secret=你的密钥"

# 按内容 hash 查重
curl "https://your-worker.workers.dev/api/hash?hash=a1b2c3...&secret=你的密钥"

# 健康检查
curl https://your-worker.workers.dev/api/health</pre>

</div>
</div>
</div>

</div>

<script>
var batchTimer=null;
var processBusy=false;
function stopBatchLive(){ if(batchTimer){clearInterval(batchTimer);batchTimer=null;} }

async function drainQueue(secret){
  if(!secret || processBusy) return;
  processBusy=true;
  try{
    for(var i=0;i<200;i++){
      var resp=await fetch('/api/process',{method:'POST',headers:{'Content-Type':'application/json','X-Secret-Key':secret}});
      var raw=await resp.json();
      var data=raw.data||raw;
      var left=data.remaining!=null?data.remaining:data.剩余待处理;
      if(!left) break;
    }
  }catch(e){
  }finally{
    processBusy=false;
  }
}
function sw(name){
  document.querySelectorAll('.tab').forEach(function(t){t.classList.remove('active')});
  event.target.classList.add('active');
  document.querySelectorAll('.tc').forEach(function(c){c.classList.remove('active')});
  document.getElementById('t-'+name).classList.add('active');
  if(name==='cron') updateCronUrls();
  if(name!=='batches') stopBatchLive();
}

function updateCronUrls(){
  var sk=document.getElementById('sk_cron').value||'你的密钥';
  var origin=window.location.origin;
  document.getElementById('cron_get_url').textContent=origin+'/api/process-pending?secret='+encodeURIComponent(sk);
  document.getElementById('cron_post_url').innerHTML='地址: '+origin+'/api/process-pending\\nHeader: X-Secret-Key: '+sk;
}

function copyCronGet(){
  var text=document.getElementById('cron_get_url').textContent;
  navigator.clipboard.writeText(text).then(function(){alert('已复制')});
}

function copyCronPost(){
  var text=document.getElementById('cron_post_url').textContent;
  navigator.clipboard.writeText(text).then(function(){alert('已复制')});
}

async function cronTest(){
  var secret=document.getElementById('sk_cron').value;
  if(!secret){alert('请填写密钥');return}
  var d=document.getElementById('r_cron');d.style.display='block';d.innerHTML='正在调用...';
  try{
    var resp=await fetch('/api/process-pending?secret='+encodeURIComponent(secret));
    var data=await resp.json();
    d.innerHTML='<pre>'+JSON.stringify(data,null,2)+'</pre>';
  }catch(e){
    d.innerHTML='<div class="error-text">调用失败: '+e.message+'</div>';
  }
}

// 同步所有密钥输入框
['sk1','sk2','sk3','sk4','sk_cron'].forEach(function(id){
  var el=document.getElementById(id);
  if(!el)return;
  el.addEventListener('input',function(e){
    ['sk1','sk2','sk3','sk4','sk_cron'].forEach(function(other){
      if(id!==other){var o=document.getElementById(other);if(o)o.value=e.target.value;}
    });
    updateCronUrls();
  });
});

async function parseShare(){
  var secret=document.getElementById('sk1').value;
  var share=document.getElementById('share1').value.trim();
  if(!secret||!share){alert('请填写密钥和分享页/网页链接');return}
  var d=document.getElementById('r1');d.style.display='block';d.innerHTML='正在解析页面...';
  var resp=await fetch('/api/parse',{method:'POST',headers:{'Content-Type':'application/json','X-Secret-Key':secret},body:JSON.stringify({url:share})});
  var body=await resp.json();
  var data=body.data||body;
  if(!resp.ok||body.success===false){d.innerHTML='<pre>'+JSON.stringify(body,null,2)+'</pre>';return}
  var urls=data.urls||data.链接||[];
  var title=data.title||data.标题||'';
  var box=document.getElementById('urls1');
  var existing=box.value.split('\\n').map(function(u){return u.trim()}).filter(function(u){return u});
  var seen={};
  existing.forEach(function(u){seen[u]=true});
  urls.forEach(function(u){if(!seen[u]){existing.push(u);seen[u]=true}});
  box.value=existing.join('\\n');
  if(title){
    var pathBox=document.getElementById('path1');
    if(pathBox&&!pathBox.value.trim()) pathBox.value=title;
  }
  d.innerHTML='已解析 <strong>'+urls.length+'</strong> 张图片'+(title?'，页面标题：<code>'+title+'</code>':'')+'，并填入下方链接列表。确认后点击「提交下载」。';
}

async function submitUrls(){
  var secret=document.getElementById('sk1').value;
  var path=document.getElementById('path1').value.trim();
  var albumPath=document.querySelector('input[name="albumPath"]:checked');
  albumPath=albumPath?albumPath.value:'title';
  var urls=document.getElementById('urls1').value.split('\\n').map(function(u){return u.trim()}).filter(function(u){return u});
  if(!secret||urls.length===0){alert('请填写密钥和链接');return}
  var d=document.getElementById('r1');d.style.display='block';d.innerHTML='提交中...';
  var body={urls:urls,albumPath:albumPath};
  if(path) body.path=path;
  var resp=await fetch('/api/submit',{method:'POST',headers:{'Content-Type':'application/json','X-Secret-Key':secret},body:JSON.stringify(body)});
  var raw=await resp.json();
  var data=raw.data||raw;
  var h='<pre>'+JSON.stringify(raw,null,2)+'</pre>';
  var rows=data.items||data.结果||data.results;
  if(rows){
    h+='<table><tr><th>原始链接</th><th>R2 链接</th><th>状态</th></tr>';
    rows.forEach(function(r){
      var st=r.status||'';
      var stLabel=r.note||r.说明||st;
      h+='<tr><td style="max-width:200px;word-break:break-all">'+(r.original_url||r.原始链接)+'</td>'+
         '<td style="max-width:250px;word-break:break-all"><a href="'+(r.r2_url||r.R2链接)+'" target="_blank">'+(r.r2_url||r.R2链接)+'</a></td>'+
         '<td><span class="badge b-'+st+'">'+stLabel+'</span></td></tr>';
    });
    h+='</table>';
    var bid=data.batch_id||data.批次ID;
    if(bid){
      h+='<p style="margin-top:8px">批次 ID: <code>'+bid+'</code>　后台正在自动消化积压</p>';
    }
  }
  d.innerHTML=h;
  drainQueue(secret);
}

async function queryOne(){
  var secret=document.getElementById('sk2').value;
  var url=document.getElementById('qu').value;
  if(!secret||!url){alert('请填写密钥和链接');return}
  var d=document.getElementById('r2');d.style.display='block';d.innerHTML='查询中...';
  var resp=await fetch('/api/query?url='+encodeURIComponent(url)+'&secret='+encodeURIComponent(secret));
  var data=await resp.json();
  d.innerHTML='<pre>'+JSON.stringify(data,null,2)+'</pre>';
}

async function queryBatch(){
  var secret=document.getElementById('sk3').value;
  var bid=document.getElementById('bid').value;
  if(!secret||!bid){alert('请填写密钥和批次 ID');return}
  var d=document.getElementById('r3');d.style.display='block';d.innerHTML='查询中...';
  var resp=await fetch('/api/status?batch_id='+encodeURIComponent(bid)+'&secret='+encodeURIComponent(secret));
  var raw=await resp.json();
  var data=raw.data||raw;
  var progress=data.progress!=null?data.progress:(data.进度||'0');
  if(typeof progress==='number') progress=progress+'%';
  var h='<p>批次 <code>'+(data.batch_id||data.批次ID||bid)+'</code>　进度 '+progress+
       '　已完成 '+(data.completed!=null?data.completed:data.已完成)+
       ' / 总数 '+(data.total!=null?data.total:data.总数)+
       '　待处理 '+(data.pending!=null?data.pending:data.待处理)+
       '　失败 '+(data.failed!=null?data.failed:data.失败)+'</p>';
  var tasks=data.items||data.tasks||data.任务||[];
  if(tasks.length){
    h+='<table><tr><th>#</th><th>状态</th><th>原始链接</th><th>R2 链接</th><th>大小</th><th>MD5</th><th>错误 / 时间</th></tr>';
    tasks.forEach(function(t){
      var st=t.status||'';
      var url=t.original_url||t.原始链接||'';
      var r2=t.r2_url||t.R2链接||'';
      var err=t.error||t.错误||'';
      var md5=t.md5||t.MD5||'';
      var extra=err||(t.completed_at||t.完成时间||'');
      h+='<tr><td>'+(t.index||t.序号||'')+'</td>'+
         '<td><span class="badge b-'+st+'">'+st+'</span></td>'+
         '<td style="max-width:200px;word-break:break-all"><a href="'+url+'" target="_blank">'+url+'</a></td>'+
         '<td style="max-width:200px;word-break:break-all">'+(r2?'<a href="'+r2+'" target="_blank">'+r2+'</a>':'')+'</td>'+
         '<td>'+(t.file_size||t.文件大小||'')+'</td>'+
         '<td style="font-family:monospace;font-size:11px">'+(md5?md5.substring(0,12)+'...':'')+'</td>'+
         '<td style="max-width:160px;word-break:break-all">'+extra+'</td></tr>';
    });
    h+='</table>';
  } else {
    h+='<pre>'+JSON.stringify(raw,null,2)+'</pre>';
  }
  d.innerHTML=h;
}

async function continueProcess(){
  var secret=document.getElementById('sk3').value||document.getElementById('sk4').value||document.getElementById('sk1').value;
  if(!secret){alert('请填写密钥');return}
  var btn=document.getElementById('btnProcess');
  var d=document.getElementById('r3');d.style.display='block';
  if(btn){btn.disabled=true;btn.textContent='处理中...';}
  try{
    var resp=await fetch('/api/process',{method:'POST',headers:{'Content-Type':'application/json','X-Secret-Key':secret}});
    var raw=await resp.json();
    var data=raw.data||raw;
    var n=data.processed!=null?data.processed:data.本次处理;
    d.innerHTML='<p>本次处理 '+n+' 条。下方刷新进度查看最新任务日志。</p><pre>'+JSON.stringify(raw,null,2)+'</pre>';
    if(document.getElementById('bid').value) await queryBatch();
  }catch(e){
    d.innerHTML='处理失败：'+(e.message||e);
  }finally{
    if(btn){btn.disabled=false;btn.textContent='继续处理积压';}
  }
}

async function retryFailed(){
  var secret=document.getElementById('sk3').value||document.getElementById('sk4').value||document.getElementById('sk1').value;
  if(!secret){alert('请填写密钥');return}
  var bid=document.getElementById('bid').value;
  if(!bid){alert('请填写批次 ID');return}
  var btn=document.getElementById('btnRetry');
  var d=document.getElementById('r3');d.style.display='block';
  if(btn){btn.disabled=true;btn.textContent='重试中...';}
  try{
    var resp=await fetch('/api/retry',{method:'POST',headers:{'Content-Type':'application/json','X-Secret-Key':secret},body:JSON.stringify({batch_id:bid})});
    var raw=await resp.json();
    var data=raw.data||raw;
    d.innerHTML='<p>已重置 '+(data.retried!=null?data.retried:0)+' 个失败任务为待处理。</p><pre>'+JSON.stringify(raw,null,2)+'</pre>';
    await queryBatch();
  }catch(e){
    d.innerHTML='重试失败：'+(e.message||e);
  }finally{
    if(btn){btn.disabled=false;btn.textContent='重试失败项';}
  }
}

function renderBatchList(raw, live){
  var data=raw.data||raw;
  var list=data.items||data.batches||data.列表||[];
  var pending=0;
  list.forEach(function(b){ pending+=(b.pending!=null?b.pending:b.待处理)||0; });
  var h='<p>共 '+(data.total!=null?data.total:list.length)+' 个批次';
  if(live && pending>0) h+='<span class="live">实时刷新中 · 待处理 '+pending+'</span>';
  else if(live) h+='<span class="live">已全部完成</span>';
  h+='</p>';
  if(list.length){
    h+='<table><tr><th>批次 ID</th><th>总数</th><th>已完成</th><th>待处理</th><th>失败</th><th>进度</th><th>状态</th><th>操作</th></tr>';
    list.forEach(function(b){
      var st=b.status||'';
      var bid=b.batch_id||b.批次ID||'';
      var total=b.total!=null?b.total:b.总数||0;
      var done=b.completed!=null?b.completed:b.已完成||0;
      var failed=b.failed!=null?b.failed:b.失败||0;
      var pct=b.progress!=null?b.progress:(total?Math.round(done/total*100):0);
      h+='<tr><td><span class="bid-link" onclick="openBatch(\\''+bid+'\\')">'+bid+'</span></td>'+
         '<td>'+total+'</td>'+
         '<td>'+done+'</td>'+
         '<td>'+(b.pending!=null?b.pending:0)+'</td>'+
         '<td>'+failed+'</td>'+
         '<td><span class="bar"><i style="width:'+pct+'%"></i></span>'+pct+'%</td>'+
         '<td><span class="badge b-'+st+'">'+st+'</span></td>'+
         '<td>'+(failed>0?'<button type="button" class="secondary" style="padding:2px 8px;font-size:12px" onclick="retryBatch(\\''+bid+'\\')">重试</button>':'')+'</td></tr>';
    });
    h+='</table>';
  } else {
    h+='<p style="color:#666;margin-top:8px">暂无批次</p>';
  }
  return {html:h, pending:pending};
}

async function retryBatch(bid){
  var secret=document.getElementById('sk4').value||document.getElementById('sk1').value;
  if(!secret){alert('请填写密钥');return}
  try{
    await fetch('/api/retry',{method:'POST',headers:{'Content-Type':'application/json','X-Secret-Key':secret},body:JSON.stringify({batch_id:bid})});
    await listBatches();
  }catch(e){}
}

async function fetchBatches(secret){
  var ctrl=new AbortController();
  var timer=setTimeout(function(){ctrl.abort();},15000);
  var resp=await fetch('/api/batches?secret='+encodeURIComponent(secret),{signal:ctrl.signal});
  clearTimeout(timer);
  return await resp.json();
}

function startBatchLive(){
  stopBatchLive();
  batchTimer=setInterval(function(){
    var pane=document.getElementById('t-batches');
    if(!pane || !pane.classList.contains('active')){ stopBatchLive(); return; }
    refreshBatches(true);
  },3000);
}

async function refreshBatches(silent){
  var secret=document.getElementById('sk4').value;
  if(!secret){ if(!silent) alert('请填写密钥'); return; }
  var btn=document.getElementById('btnBatches');
  var d=document.getElementById('r5');d.style.display='block';
  if(!silent){
    d.innerHTML='加载中...';
    if(btn){btn.disabled=true;btn.textContent='加载中...';}
  }
  try{
    var data=await fetchBatches(secret);
    if(data.error){ d.innerHTML='<pre>'+JSON.stringify(data,null,2)+'</pre>'; stopBatchLive(); return; }
    var view=renderBatchList(data, true);
    d.innerHTML=view.html;
    if(view.pending>0){
      startBatchLive();
      drainQueue(secret);
    } else {
      stopBatchLive();
    }
  }catch(e){
    if(!silent) d.innerHTML='加载失败：'+(e.name==='AbortError'?'请求超时，请重试':(e.message||e));
  }finally{
    if(btn){btn.disabled=false;btn.textContent='刷新列表';}
  }
}

async function listBatches(){
  stopBatchLive();
  await refreshBatches(false);
}

async function continueFromBatches(){
  var secret=document.getElementById('sk4').value;
  if(!secret){alert('请填写密钥');return}
  document.getElementById('sk3').value=secret;
  document.querySelectorAll('.tab').forEach(function(t){t.classList.remove('active')});
  document.querySelectorAll('.tab')[1].classList.add('active');
  document.querySelectorAll('.tc').forEach(function(c){c.classList.remove('active')});
  document.getElementById('t-query').classList.add('active');
  await continueProcess();
}

function openBatch(bid){
  document.getElementById('bid').value=bid;
  var sk4=document.getElementById('sk4').value;
  if(sk4) document.getElementById('sk3').value=sk4;
  document.querySelectorAll('.tab').forEach(function(t){t.classList.remove('active')});
  document.querySelectorAll('.tab')[1].classList.add('active');
  document.querySelectorAll('.tc').forEach(function(c){c.classList.remove('active')});
  document.getElementById('t-query').classList.add('active');
  queryBatch();
}

async function checkHealth(){
  var d=document.getElementById('r4');d.style.display='block';d.innerHTML='检测中...';
  var resp=await fetch('/api/health');
  var data=await resp.json();
  var h='<pre>'+JSON.stringify(data,null,2)+'</pre>';
  if(data.checks){
    h+='<div style="margin-top:12px">';
    Object.keys(data.checks).forEach(function(name){
      var c=data.checks[name];
      var cls=c.status==='ok'?'dot-ok':'dot-err';
      h+='<p><span class="dot '+cls+'"></span><strong>'+name.toUpperCase()+'</strong>: '+c.message+'</p>';
    });
    h+='</div>';
  }
  d.innerHTML=h;
}
</script>
</body>
</html>`;
}

// ==================== 主入口 ====================

export default {
  async fetch(request, env, ctx) {
    const url = new URL(request.url);
    const path = url.pathname;

    try {
      // 页面
      if (path === '/' || path === '/index.html')
        return new Response(formPage(), { headers: { 'Content-Type': 'text/html; charset=utf-8' } });

      // API
      if (path === '/api/submit' && request.method === 'POST')
        return await handleSubmit(request, env, ctx);

      if (path === '/api/query' && request.method === 'GET')
        return await handleQuery(request, env);

      if (path === '/api/status' && request.method === 'GET')
        return await handleStatus(request, env);

      if (path === '/api/batches' && request.method === 'GET')
        return await handleBatches(request, env);

      if (path === '/api/health' && request.method === 'GET')
        return await handleHealth(env);

      if (path === '/api/process' && request.method === 'POST')
        return await handleProcess(request, env, ctx);

      if (path === '/api/process-pending' && (request.method === 'GET' || request.method === 'POST'))
        return await handleProcessPendingExternal(request, env);

      if (path === '/api/hash' && request.method === 'GET')
        return await handleHashQuery(request, env);

      if (path === '/api/batch-hashes' && request.method === 'GET')
        return await handleBatchHashes(request, env);

      if (path === '/api/parse' && request.method === 'POST')
        return await handleParse(request, env);

      if (path === '/api/retry' && request.method === 'POST')
        return await handleRetry(request, env);

      return fail('Not found: ' + path, 'NOT_FOUND', 404);
    } catch (err) {
      return fail('Internal error: ' + err.message, 'INTERNAL_ERROR', 500);
    }
  },

  // Cron 定时处理积压任务（每分钟执行）
  async scheduled(event, env, ctx) {
    await initDB(env);
    ctx.waitUntil((async () => {
      await processPending(env, BATCH_SIZE);
      await kickNextBatch(env, env.BASE_URL);
    })());
  },
};
