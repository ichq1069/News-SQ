const $ = (id) => document.getElementById(id);

let items = [];
let uploading = false;

function send(msg) {
  return new Promise((resolve) => {
    chrome.runtime.sendMessage(msg, (resp) => resolve(resp || { ok: false, error: '无响应' }));
  });
}

function setStatus(text, isError) {
  const el = $('status');
  el.textContent = text;
  el.className = 'status' + (isError ? ' error' : '');
}

function collectImages() {
  const out = [];
  const seen = new Set();
  const push = (url, w, h, alt) => {
    if (!url || !/^https?:/i.test(url)) return;
    if (seen.has(url)) return;
    seen.add(url);
    out.push({ url, width: w || 0, height: h || 0, alt: alt || '' });
  };
  document.querySelectorAll('img').forEach((img) => {
    const src = img.currentSrc || img.src;
    const w = img.naturalWidth || img.width || 0;
    const h = img.naturalHeight || img.height || 0;
    if (w && h && w * h < 40 * 40) return;
    push(src, w, h, img.alt);
  });
  const og = document.querySelector('meta[property="og:image"]');
  if (og) push(og.content, 0, 0, 'og:image');
  document.querySelectorAll('[style*="background"]').forEach((el) => {
    const bg = getComputedStyle(el).backgroundImage || '';
    const m = /url\(["']?(https?:\/\/[^"')]+)["']?\)/.exec(bg);
    if (m) push(m[1], 0, 0, '');
  });
  return out.slice(0, 80);
}

function updateUploadButton() {
  const count = items.filter((it) => it.checked).length;
  $('upload-selected').textContent = '上传所选 (' + count + ')';
  $('upload-selected').disabled = uploading || count === 0;
}

function renderList() {
  const list = $('list');
  list.innerHTML = '';
  if (!items.length) return;
  const all = document.createElement('label');
  all.className = 'check';
  all.style.margin = '4px 0';
  const allBox = document.createElement('input');
  allBox.type = 'checkbox';
  allBox.checked = items.every((it) => it.checked);
  allBox.onchange = () => {
    items.forEach((it) => { it.checked = allBox.checked; });
    renderList();
  };
  all.appendChild(allBox);
  all.appendChild(document.createTextNode(' 全选 / 取消'));
  list.appendChild(all);

  items.forEach((it) => {
    const row = document.createElement('div');
    row.className = 'item';
    const box = document.createElement('input');
    box.type = 'checkbox';
    box.checked = it.checked;
    box.onchange = () => { it.checked = box.checked; updateUploadButton(); };
    const img = document.createElement('img');
    img.src = it.url;
    img.loading = 'lazy';
    img.referrerPolicy = 'no-referrer';
    const meta = document.createElement('div');
    meta.className = 'meta';
    const dim = document.createElement('div');
    dim.className = 'dim';
    const sizeText = it.width && it.height ? it.width + ' × ' + it.height : '尺寸未知';
    dim.textContent = sizeText + (it.alt ? ' · ' + it.alt.slice(0, 30) : '');
    const urlEl = document.createElement('div');
    urlEl.className = 'url';
    urlEl.textContent = it.url;
    meta.appendChild(dim);
    meta.appendChild(urlEl);
    row.appendChild(box);
    row.appendChild(img);
    row.appendChild(meta);
    list.appendChild(row);
  });
  updateUploadButton();
}

function renderResults(results) {
  const box = $('results');
  box.innerHTML = '';
  results.forEach((res) => {
    const row = document.createElement('div');
    row.className = 'result ' + (res.ok ? 'ok' : 'err');
    if (res.ok) {
      const text = document.createElement('div');
      text.className = 'link';
      text.textContent = res.data && res.data.url ? res.data.url : '上传成功';
      const btn = document.createElement('button');
      btn.textContent = '复制链接';
      btn.onclick = async () => {
        try {
          await navigator.clipboard.writeText(res.data.url || '');
          btn.textContent = '已复制';
          setTimeout(() => { btn.textContent = '复制链接'; }, 1200);
        } catch (e) {
          btn.textContent = '复制失败';
        }
      };
      row.appendChild(text);
      row.appendChild(btn);
    } else {
      row.textContent = (res.source || '') + ' → ' + res.error;
    }
    box.appendChild(row);
  });
}

async function uploadSelected() {
  if (uploading) return;
  const targets = items.filter((it) => it.checked);
  if (!targets.length) return;
  uploading = true;
  updateUploadButton();
  $('scan-status').textContent = '上传中 0/' + targets.length + '…';
  const results = [];
  const albumId = $('album').value;
  const autoApprove = $('auto-approve').checked;
  for (let i = 0; i < targets.length; i += 1) {
    const it = targets[i];
    const resp = await send({ type: 'upload', url: it.url, albumId, autoApprove });
    if (resp.ok) results.push({ ok: true, data: resp.data, source: it.url });
    else results.push({ ok: false, error: resp.error || '上传失败', source: it.url });
    $('scan-status').textContent = '上传中 ' + (i + 1) + '/' + targets.length + '…';
    renderResults(results);
  }
  uploading = false;
  const okCount = results.filter((r) => r.ok).length;
  $('scan-status').textContent = '完成：成功 ' + okCount + '，失败 ' + (results.length - okCount);
  updateUploadButton();
}

async function scan() {
  const tabs = await chrome.tabs.query({ active: true, currentWindow: true });
  const tab = tabs && tabs[0];
  if (!tab || !tab.id) return;
  $('scan-status').textContent = '正在扫描…';
  try {
    const res = await chrome.scripting.executeScript({ target: { tabId: tab.id }, func: collectImages });
    const found = (res && res[0] && res[0].result) || [];
    items = found.map((it) => Object.assign({}, it, { checked: true }));
    renderList();
    $('scan-status').textContent = found.length ? '发现 ' + found.length + ' 张图片' : '未发现图片';
  } catch (e) {
    $('scan-status').textContent = '扫描失败：' + (e && e.message ? e.message : e);
  }
}

async function init() {
  $('open-options').onclick = (e) => { e.preventDefault(); chrome.runtime.openOptionsPage(); };
  $('hint-options').onclick = (e) => { e.preventDefault(); chrome.runtime.openOptionsPage(); };

  const cfgResp = await send({ type: 'config' });
  const cfg = (cfgResp && cfgResp.data) || {};
  if (!cfg.apiKey) {
    setStatus('未配置 API Key');
    $('setup-hint').hidden = false;
    return;
  }
  $('main').hidden = false;

  const meResp = await send({ type: 'me' });
  if (meResp.ok && meResp.data) {
    const me = meResp.data;
    const quota = me.quota_daily > 0 ? me.used_today + '/' + me.quota_daily : '不限';
    setStatus((me.name || 'Key') + ' · 今日 ' + quota + (me.remaining_today != null ? '（剩余 ' + me.remaining_today + '）' : ''), false);
  } else {
    setStatus('Key 校验失败：' + (meResp.error || '未知错误'), true);
  }

  const albumsResp = await send({ type: 'albums' });
  if (albumsResp.ok && albumsResp.data && Array.isArray(albumsResp.data.items)) {
    const select = $('album');
    albumsResp.data.items.forEach((a) => {
      const opt = document.createElement('option');
      opt.value = a.id;
      opt.textContent = a.name || a.id;
      select.appendChild(opt);
    });
    if (cfg.albumId) select.value = cfg.albumId;
  }
  $('auto-approve').checked = Boolean(cfg.autoApprove);
  $('album').onchange = () => chrome.storage.local.set({ albumId: $('album').value });
  $('auto-approve').onchange = () => chrome.storage.local.set({ autoApprove: $('auto-approve').checked });
  $('scan').onclick = scan;
  $('upload-selected').onclick = uploadSelected;

  try {
    const stored = await chrome.storage.local.get('lastResult');
    const last = stored && stored.lastResult;
    if (last) {
      const box = $('last');
      box.hidden = false;
      box.innerHTML = '';
      const card = document.createElement('div');
      card.className = 'card ' + (last.ok ? 'ok' : 'err');
      if (last.ok) {
        const title = document.createElement('div');
        title.textContent = '最近一次右键收藏：';
        const link = document.createElement('div');
        link.className = 'link';
        link.textContent = last.url || '';
        card.appendChild(title);
        card.appendChild(link);
      } else {
        card.textContent = '最近一次右键收藏失败：' + (last.error || '');
      }
      box.appendChild(card);
    }
  } catch (e) {}
}

init();
