const $ = (id) => document.getElementById(id);
const DEFAULT_API_BASE = 'https://xhs-down.wo58.cn/api/openapi/v1';

function send(msg) {
  return new Promise((resolve) => {
    chrome.runtime.sendMessage(msg, (resp) => resolve(resp || { ok: false, error: '无响应' }));
  });
}

function showResult(text, isError) {
  const el = $('result');
  el.hidden = false;
  el.className = 'result ' + (isError ? 'err' : 'ok');
  el.textContent = text;
}

async function load() {
  const data = await chrome.storage.local.get(['apiKey', 'apiBase']);
  $('api-key').value = data.apiKey || '';
  $('api-base').value = data.apiBase || DEFAULT_API_BASE;
}

async function save() {
  const apiKey = $('api-key').value.trim();
  const apiBase = $('api-base').value.trim() || DEFAULT_API_BASE;
  if (!apiKey) {
    showResult('请先填写 API Key', true);
    return false;
  }
  await chrome.storage.local.set({ apiKey, apiBase });
  return true;
}

async function test() {
  const resp = await send({ type: 'me' });
  if (!resp.ok) {
    showResult('测试失败：' + (resp.error || '未知错误'), true);
    return;
  }
  const me = resp.data || {};
  const quota = me.quota_daily > 0 ? me.used_today + ' / ' + me.quota_daily : '不限';
  showResult(
    [
      '测试成功',
      '名称：' + (me.name || '-'),
      '权限：' + ((me.scopes || []).join('、') || '-'),
      '今日用量：' + quota,
      '每分钟限制：' + (me.rate_limit_per_min > 0 ? me.rate_limit_per_min + ' 次' : '不限'),
    ].join('\n'),
    false
  );
}

$('save').onclick = async () => {
  if (await save()) showResult('已保存', false);
};
$('test').onclick = async () => {
  if (await save()) await test();
};
$('admin-link').onclick = (e) => {
  const base = ($('api-base').value.trim() || DEFAULT_API_BASE).replace(/\/api\/openapi\/v1\/?$/, '');
  e.preventDefault();
  chrome.tabs.create({ url: base + '/admin?tab=openapi' });
};

load();
