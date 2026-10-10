import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
const PLAYWRIGHT_PATH = process.env.E2E_PLAYWRIGHT || '/tmp/pw-install/node_modules/playwright-core';
const CHROMIUM = process.env.E2E_CHROMIUM || '/root/.cache/ms-playwright/chromium-1248/chrome-linux64/chrome';
const BASE = process.env.E2E_BASE || 'http://localhost:25518';
const USERNAME = process.env.E2E_USERNAME || 'boy';
const PASSWORD = process.env.E2E_PASSWORD || '949389';

const { chromium } = require(PLAYWRIGHT_PATH);

const results = [];
const errs = [];
const ok = (name, cond, extra = '') => results.push(`${cond ? 'PASS' : 'FAIL'} ${name}${extra ? ' | ' + extra : ''}`);

const wait = (p, ms) => p.waitForTimeout(ms);
const bodyText = async p => (await p.textContent('body')).replace(/\s+/g, ' ');

const ADMIN_PAGES = [
  ['/admin/dashboard', '仪表盘'],
  ['/admin/users', '用户管理'],
  ['/admin/storagegroups', '存储组管理'],
  ['/admin/images', '图片管理'],
  ['/admin/albums', '相册管理'],
  ['/admin/logs', '日志管理'],
  ['/admin/links', '链接库'],
  ['/admin/invitecodes', '邀请码'],
  ['/admin/agents', '智能体'],
  ['/admin/ai-chat', 'AI 对话'],
  ['/admin/config', '系统配置']
];

const run = async () => {
  const browser = await chromium.launch({ executablePath: CHROMIUM, args: ['--no-sandbox'] });
  const page = await browser.newPage();

  // expected non-fatal responses: 404 probes, notion gallery gating (400 until notion credentials configured)
  const expected = url => url.includes('notion/gallery') || url.includes('/000000000000000000000000');
  page.on('pageerror', e => errs.push('pageerror: ' + (e.stack || e.message).slice(0, 250)));
  page.on('response', r => {
    if (r.status() >= 400 && r.status() !== 404 && !expected(r.url())) errs.push(`http${r.status()}: ` + r.url().slice(0, 140));
  });
  page.on('console', m => {
    if (m.type() === 'error' && !m.text().includes('Failed to load resource')) errs.push('console: ' + m.text().slice(0, 200));
  });

  // 1. login with redirect round-trip
  await page.goto(`${BASE}/login?redirect=/my`, { waitUntil: 'load', timeout: 30000 });
  await wait(page, 4500);
  ok('login keeps redirect param', page.url().includes('redirect=/my'), page.url());
  const inputs = await page.$$('.n-input input');
  await inputs[0].fill(USERNAME);
  await inputs[1].fill(PASSWORD);
  await page.getByRole('button', { name: '登录账号' }).click();
  await wait(page, 4000);
  ok('login lands on redirect target', page.url().includes('/my'), page.url());
  const myBody = await bodyText(page);
  ok('my page shows albums', myBody.includes('创建相册') && myBody.includes('相册'), myBody.slice(0, 120));

  // 2. admin core pages open with correct titles
  for (const [path, title] of ADMIN_PAGES) {
    await page.goto(BASE + path, { waitUntil: 'load', timeout: 30000 });
    await wait(page, 3000);
    const pageTitle = await page.title();
    const body = await bodyText(page);
    ok(`admin page ${title}`, pageTitle.includes(title) && !body.includes('页面不存在'), `title=${pageTitle}`);
  }

  // 3. images management interaction (tab switch, read-only)
  await page.goto(`${BASE}/admin/images`, { waitUntil: 'load', timeout: 30000 });
  await wait(page, 3000);
  const notionTab = await page.$('.n-tabs-tab:has-text("Notion 画廊")');
  if (notionTab) {
    await notionTab.click();
    await wait(page, 1500);
    ok('images tab switch notion', (await bodyText(page)).includes('Notion 画廊'));
    const listTab = await page.$('.n-tabs-tab:has-text("图片列表")');
    if (listTab) await listTab.click();
    await wait(page, 1500);
  } else {
    ok('images tab switch notion', false, 'tab not found');
  }
  const imgBody = await bodyText(page);
  ok('images list renders batch toolbar', imgBody.includes('批量') || imgBody.includes('图片列表'), imgBody.slice(0, 160));
  const tableRows = await page.$$('.n-data-table tbody tr');
  ok('images table has rows', tableRows.length > 0, `rows=${tableRows.length}`);

  // 4. links collection and schedule
  await page.goto(`${BASE}/admin/links`, { waitUntil: 'load', timeout: 30000 });
  await wait(page, 3000);
  const linkBody = await bodyText(page);
  ok('links collect card', linkBody.includes('收集列表页链接') && linkBody.includes('开始收集'), linkBody.slice(0, 160));
  ok('links schedule plan', linkBody.includes('定时收集') && linkBody.includes('添加计划'));

  // 5. share detail page renders
  await page.goto(`${BASE}/user/6ac9b86561545bbd420ff055/album/6ac9be6c7cfd03c12de5a8b3`, { waitUntil: 'load', timeout: 30000 });
  await wait(page, 3500);
  const shareBody = await bodyText(page);
  ok('share page renders', shareBody.includes('公开示例相册') && shareBody.includes('照片'), shareBody.slice(0, 160));

  await browser.close();
};

run()
  .then(() => {
    console.log('--- results ---');
    results.forEach(r => console.log(r));
    console.log('--- errors ---');
    console.log(errs.length ? errs.join('\n') : '(none)');
    const failed = results.filter(r => r.startsWith('FAIL')).length;
    console.log(`SUMMARY=${results.length - failed}/${results.length}`);
    if (failed > 0 || errs.length > 0) process.exitCode = 1;
  })
  .catch(e => {
    console.error('E2E crashed: ' + e.message);
    process.exitCode = 1;
  });
