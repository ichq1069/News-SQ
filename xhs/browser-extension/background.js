const DEFAULT_API_BASE = 'https://xhs-down.wo58.cn/api/openapi/v1';

async function getConfig() {
  const data = await chrome.storage.local.get(['apiKey', 'apiBase', 'albumId', 'autoApprove']);
  return {
    apiKey: String(data.apiKey || '').trim(),
    apiBase: String(data.apiBase || DEFAULT_API_BASE).trim().replace(/\/+$/, ''),
    albumId: String(data.albumId || '').trim(),
    autoApprove: Boolean(data.autoApprove),
  };
}

async function apiFetch(path, options = {}) {
  const cfg = await getConfig();
  if (!cfg.apiKey) throw new Error('未设置 API Key，请先打开扩展设置');
  const headers = Object.assign({ 'X-API-Key': cfg.apiKey }, options.headers || {});
  let res;
  try {
    res = await fetch(cfg.apiBase + path, {
      method: options.method || 'GET',
      headers,
      body: options.body,
    });
  } catch (e) {
    throw new Error('网络错误：' + (e && e.message ? e.message : e));
  }
  const text = await res.text();
  let data = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch (e) {
    data = text;
  }
  if (!res.ok) {
    let detail = 'HTTP ' + res.status;
    if (data && data.detail) {
      detail = typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail);
    }
    throw new Error(detail);
  }
  return data;
}

function guessFilename(url, contentType) {
  let name = '';
  try {
    name = decodeURIComponent(new URL(url).pathname.split('/').pop() || '');
  } catch (e) {
    name = '';
  }
  name = (name || 'image').replace(/[^\w.\-]+/g, '_').slice(0, 60);
  if (/\.(jpe?g|png|gif|webp)$/i.test(name)) return name;
  const map = { 'image/jpeg': '.jpg', 'image/png': '.png', 'image/gif': '.gif', 'image/webp': '.webp' };
  const ext = map[(contentType || '').split(';')[0].trim().toLowerCase()] || '.jpg';
  return name + ext;
}

async function uploadImageUrl(url, opts) {
  const cfg = await getConfig();
  const albumId = opts && opts.albumId !== undefined ? opts.albumId : cfg.albumId;
  const autoApprove = opts && opts.autoApprove !== undefined ? opts.autoApprove : cfg.autoApprove;
  // 1) 浏览器侧抓取图片字节后上传（不依赖服务端域名白名单，任意网站图片可用）
  try {
    const resp = await fetch(url, { credentials: 'omit' });
    if (resp.ok) {
      const blob = await resp.blob();
      const type = blob.type || 'image/jpeg';
      if (blob.size > 0 && blob.size <= 20 * 1024 * 1024 && type.indexOf('image/') === 0) {
        const form = new FormData();
        form.append('file', blob, guessFilename(url, type));
        if (albumId) form.append('album_id', albumId);
        if (autoApprove) form.append('auto_approve', 'true');
        return await apiFetch('/images', { method: 'POST', body: form });
      }
    }
  } catch (e) {
    // 浏览器抓取失败则回退服务端抓取
  }
  const body = { url };
  if (albumId) body.album_id = albumId;
  if (autoApprove) body.auto_approve = true;
  return apiFetch('/images/from-url', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
}

async function notify(title, message) {
  try {
    await chrome.notifications.create({
      type: 'basic',
      iconUrl: 'icons/icon128.png',
      title: String(title).slice(0, 60),
      message: String(message || '').slice(0, 200),
    });
  } catch (e) {
    // 通知失败忽略
  }
}

function copyInTab(tabId, text) {
  if (!tabId || !text) return;
  try {
    chrome.scripting
      .executeScript({
        target: { tabId },
        func: (value) => {
          try {
            navigator.clipboard.writeText(value);
          } catch (e) {}
        },
        args: [text],
      })
      .catch(() => {});
  } catch (e) {}
}

chrome.runtime.onInstalled.addListener(() => {
  chrome.contextMenus.removeAll(() => {
    chrome.contextMenus.create({ id: 'stb-save-image', title: '收藏图片到 STB', contexts: ['image'] });
    chrome.contextMenus.create({ id: 'stb-save-link', title: '收藏链接图片到 STB', contexts: ['link'] });
  });
});

chrome.contextMenus.onClicked.addListener(async (info, tab) => {
  let url = '';
  if (info.menuItemId === 'stb-save-image') url = info.srcUrl || '';
  if (info.menuItemId === 'stb-save-link') url = info.linkUrl || '';
  if (!url || !/^https?:/i.test(url)) return;
  try {
    const data = await uploadImageUrl(url);
    await chrome.storage.local.set({
      lastResult: { ok: true, url: data.url || '', thumb: data.thumb || '', source: url, at: Date.now() },
    });
    await notify('已收藏到 STB', data.url || '');
    copyInTab(tab && tab.id, data.url || '');
  } catch (err) {
    const msg = String((err && err.message) || err);
    await chrome.storage.local.set({ lastResult: { ok: false, error: msg, source: url, at: Date.now() } });
    await notify('收藏失败', msg);
  }
});

chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  (async () => {
    try {
      if (msg && msg.type === 'config') sendResponse({ ok: true, data: await getConfig() });
      else if (msg && msg.type === 'me') sendResponse({ ok: true, data: await apiFetch('/me') });
      else if (msg && msg.type === 'albums') sendResponse({ ok: true, data: await apiFetch('/albums') });
      else if (msg && msg.type === 'upload') sendResponse({ ok: true, data: await uploadImageUrl(msg.url, msg) });
      else sendResponse({ ok: false, error: '未知请求' });
    } catch (e) {
      sendResponse({ ok: false, error: String((e && e.message) || e) });
    }
  })();
  return true;
});
