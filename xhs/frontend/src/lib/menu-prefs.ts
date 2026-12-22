export type MenuModule = "xhs" | "douyin" | "weibo" | "hub" | "ins" | "x";

export interface MenuEntry {
  key: string;
  label: string;
}

export const MENU_MODULE_LABELS: Record<MenuModule, string> = {
  xhs: "小红书",
  douyin: "抖音",
  weibo: "微博",
  hub: "统管平台",
  ins: "Instagram",
  x: "X (Twitter)",
};

export const MENU_MODULES: MenuModule[] = ["xhs", "douyin", "weibo", "hub", "ins", "x"];

export const MODULE_MENUS: Record<MenuModule, MenuEntry[]> = {
  xhs: [
    { key: "/platforms/xhs/dashboard", label: "总览" },
    { key: "/platforms/xhs/accounts", label: "小红书账号" },
    { key: "/platforms/xhs/discovery", label: "笔记发现" },
    { key: "/platforms/xhs/crawler", label: "数据抓取" },
    { key: "/platforms/xhs/keywords", label: "关键词组" },
    { key: "/platforms/xhs/download-queue", label: "下载队列" },
    { key: "/platforms/xhs/user-hall", label: "名人堂" },
    { key: "/platforms/xhs/analytics", label: "数据洞察" },
    { key: "/platforms/xhs/benchmarks", label: "竞品监控" },
    { key: "/platforms/xhs/image-studio", label: "图片工坊" },
    { key: "/platforms/xhs/video-studio", label: "视频工坊" },
    { key: "/platforms/xhs/library", label: "内容库" },
    { key: "/platforms/xhs/drafts", label: "草稿工坊" },
    { key: "/platforms/xhs/publish", label: "发布中心" },
    { key: "/unified-publish", label: "统发中心" },
    { key: "/matrix/admin", label: "跨平台账号矩阵" },
    { key: "/platforms/xhs/auto-ops", label: "自动运营" },
    { key: "/hub", label: "统管平台" },
    { key: "/tasks", label: "任务中心" },
    { key: "/hub/models", label: "模型配置" },
    { key: "/hub/trash", label: "回收站" },
    { key: "/hub/logs", label: "操作日志" },
    { key: "/hub/settings", label: "设置" },
  ],
  douyin: [
    { key: "/platforms/douyin/dashboard", label: "总览" },
    { key: "/platforms/douyin/accounts", label: "账号" },
    { key: "/platforms/douyin/crawl", label: "主页采集" },
    { key: "/platforms/douyin/search", label: "关键词采集" },
    { key: "/platforms/douyin/works", label: "抖音作品" },
    { key: "/platforms/douyin/author-hall", label: "名人堂" },
    { key: "/platforms/douyin/library", label: "内容库" },
    { key: "/platforms/douyin/download-queue", label: "下载队列" },
    { key: "/platforms/douyin/image-studio", label: "图片工坊" },
    { key: "/platforms/douyin/video-studio", label: "视频工坊" },
    { key: "/hub", label: "统管平台" },
    { key: "/tasks", label: "任务中心" },
    { key: "/hub/models", label: "模型配置" },
    { key: "/hub/trash", label: "回收站" },
    { key: "/hub/logs", label: "操作日志" },
    { key: "/hub/settings", label: "设置" },
  ],
  weibo: [
    { key: "/platforms/weibo/dashboard", label: "总览" },
    { key: "/platforms/weibo/accounts", label: "账号" },
    { key: "/platforms/weibo/crawl", label: "主页采集" },
    { key: "/platforms/weibo/search", label: "关键词采集" },
    { key: "/platforms/weibo/link", label: "链接采集" },
    { key: "/platforms/weibo/works", label: "微博作品" },
    { key: "/platforms/weibo/author-hall", label: "名人堂" },
    { key: "/platforms/weibo/download-queue", label: "下载队列" },
    { key: "/platforms/weibo/library", label: "内容库" },
    { key: "/platforms/weibo/publish", label: "发布中心" },
    { key: "/hub", label: "统管平台" },
    { key: "/tasks", label: "任务中心" },
    { key: "/hub/models", label: "模型配置" },
    { key: "/hub/trash", label: "回收站" },
    { key: "/hub/logs", label: "操作日志" },
    { key: "/hub/settings", label: "设置" },
  ],
  ins: [
    { key: "/platforms/ins/dashboard", label: "总览" },
    { key: "/platforms/ins/accounts", label: "账号" },
    { key: "/platforms/ins/crawl", label: "作品采集" },
    { key: "/platforms/ins/works", label: "Instagram 作品" },
    { key: "/platforms/ins/author-hall", label: "名人堂" },
    { key: "/platforms/ins/download-queue", label: "下载队列" },
    { key: "/platforms/ins/library", label: "内容库" },
    { key: "/hub", label: "统管平台" },
    { key: "/tasks", label: "任务中心" },
    { key: "/hub/models", label: "模型配置" },
    { key: "/hub/trash", label: "回收站" },
    { key: "/hub/logs", label: "操作日志" },
    { key: "/hub/settings", label: "设置" },
  ],
  x: [
    { key: "/platforms/x/dashboard", label: "总览" },
    { key: "/platforms/x/accounts", label: "账号" },
    { key: "/platforms/x/crawl", label: "作品采集" },
    { key: "/platforms/x/works", label: "X 作品" },
    { key: "/platforms/x/author-hall", label: "名人堂" },
    { key: "/platforms/x/download-queue", label: "下载队列" },
    { key: "/platforms/x/library", label: "内容库" },
    { key: "/hub", label: "统管平台" },
    { key: "/tasks", label: "任务中心" },
    { key: "/hub/models", label: "模型配置" },
    { key: "/hub/trash", label: "回收站" },
    { key: "/hub/logs", label: "操作日志" },
    { key: "/hub/settings", label: "设置" },
  ],
  hub: [
    { key: "/hub", label: "统管平台" },
    { key: "/hub/tasks", label: "任务中心（统管）" },
    { key: "/hub/r2", label: "R2 文件目录" },
    { key: "/hub/trash", label: "回收站" },
    { key: "/hub/models", label: "模型配置" },
    { key: "/hub/logs", label: "操作日志" },
    { key: "/hub/settings", label: "设置" },
    { key: "/hub/admin", label: "总管理后台" },
  ],
};

const STORAGE_KEY = "sq-menu-hidden";

type HiddenMap = Record<string, string[]>;

function readHiddenMap(): HiddenMap {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return {};
    const parsed = JSON.parse(raw);
    return parsed && typeof parsed === "object" ? (parsed as HiddenMap) : {};
  } catch {
    return {};
  }
}

export function readHiddenMenus(module: MenuModule): Set<string> {
  const map = readHiddenMap();
  const list = Array.isArray(map[module]) ? map[module] : [];
  return new Set(list);
}

export function isMenuVisible(module: MenuModule, key: string): boolean {
  return !readHiddenMenus(module).has(key);
}

export function setMenuVisible(module: MenuModule, key: string, visible: boolean): void {
  const map = readHiddenMap();
  const current = new Set(Array.isArray(map[module]) ? map[module] : []);
  if (visible) current.delete(key);
  else current.add(key);
  map[module] = [...current];
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(map));
  } catch {
    /* ignore storage errors */
  }
}

export function resetMenus(module: MenuModule): void {
  const map = readHiddenMap();
  delete map[module];
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(map));
  } catch {
    /* ignore storage errors */
  }
}

export function filterNavItems<T>(items: T[] | undefined, module: MenuModule): T[] {
  const result: T[] = [];
  for (const item of items || []) {
    if (item == null || typeof item !== "object") continue;
    const record = item as Record<string, unknown>;
    const children = record.children;
    if (Array.isArray(children)) {
      const filtered = filterNavItems(children as T[], module);
      if (filtered.length) result.push({ ...record, children: filtered } as unknown as T);
    } else if (record.key != null && isMenuVisible(module, String(record.key))) {
      result.push(item);
    }
  }
  return result;
}
