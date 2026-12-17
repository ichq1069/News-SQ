export type MiniPageBlockType =
  | "banner"
  | "image"
  | "text"
  | "notice"
  | "button"
  | "albums"
  | "grid"
  | "divider"
  | "spacer"
  | "video"
  | "ad"
  | "rich_text"
  | "subscribe"
  | "services"
  | "card"
  | "nav"
  | "search"
  | "profile"
  | "tabs"
  | "columns"
  | "reader";

export type MiniPageImage = {
  url: string;
  link: string;
};

export type MiniNavItem = {
  icon: string;
  label: string;
  link: string;
};

export type MiniPageTab = {
  label: string;
  components: MiniPageBlock[];
};

export type MiniPagePane = {
  width: number;
  components: MiniPageBlock[];
};

export type MiniPageBlockPermission = {
  mode: "login" | "group";
  group_ids?: number[];
  deny?: "hide" | "notice";
  reason?: string;
  action_text?: string;
  action_link?: string;
};

export type MiniPageBlockProps = {
  content?: string;
  text?: string;
  url?: string;
  src?: string;
  poster?: string;
  link?: string;
  size?: number;
  color?: string;
  align?: "left" | "center" | "right";
  weight?: string;
  padding?: number;
  height?: number;
  mode?: string;
  radius?: number;
  background?: string;
  title?: string;
  titleSize?: number;
  titleColor?: string;
  images?: MiniPageImage[];
  albumIds?: string[];
  columns?: number;
  gap?: number;
  margin?: number;
  interval?: number;
  autoplay?: boolean;
  circular?: boolean;
  indicatorDots?: boolean;
  html?: string;
  templateIds?: string[];
  buttonKey?: string;
  items?: string[];
  navItems?: MiniNavItem[];
  showUid?: boolean;
  placeholder?: string;
  description?: string;
  buttonText?: string;
  adUnitId?: string;
  adType?: string;
  adTheme?: string;
  adIntervals?: number;
  buttonBackground?: string;
  tabs?: MiniPageTab[];
  panes?: MiniPagePane[];
  permission?: MiniPageBlockPermission;
};

export type MiniPageBlock = {
  id: string;
  type: MiniPageBlockType;
  props: MiniPageBlockProps;
};

export type MiniPageDraftConfig = {
  title: string;
  theme: Record<string, string>;
  components: MiniPageBlock[];
  sections?: {
    hero?: boolean;
    stats?: boolean;
    points?: boolean;
    functions?: boolean;
    notify?: boolean;
    settings?: boolean;
    [key: string]: boolean | undefined;
  };
  is_home?: boolean;
  single_page?: boolean;
  share_enabled?: boolean;
};

export const MINI_BLOCK_LABELS: Record<MiniPageBlockType, string> = {
  banner: "轮播图",
  image: "单图",
  text: "文字",
  notice: "公告",
  button: "按钮",
  albums: "相册列表",
  grid: "图片宫格",
  divider: "分割线",
  spacer: "空白",
  video: "视频",
  ad: "广告",
  rich_text: "富文本",
  subscribe: "订阅通知",
  services: "服务菜单",
  card: "图文卡片",
  nav: "图标导航",
  search: "搜索框",
  profile: "资料卡",
  tabs: "标签页",
  columns: "分栏",
  reader: "在线阅读",
};

export type MiniServiceItem = {
  key: string;
  icon: string;
  label: string;
  desc: string;
};

export const MINI_SERVICE_ITEMS: MiniServiceItem[] = [
  { key: "search", icon: "🔍", label: "搜索相册", desc: "按名称或关键字查找" },
  { key: "contact", icon: "💬", label: "意见反馈", desc: "联系在线客服" },
  { key: "privacy", icon: "🛡️", label: "隐私保护指引", desc: "查看小程序隐私协议" },
  { key: "about", icon: "ℹ️", label: "关于", desc: "版本与使用说明" },
  { key: "redeem", icon: "🎟️", label: "兑换码", desc: "输入兑换码加入专属用户组" },
  { key: "copy", icon: "🔗", label: "复制链接", desc: "复制本页链接分享给好友" },
  { key: "pickup", icon: "📦", label: "在线取件", desc: "获取资料与文件" },
];

export const MINI_SERVICE_KEYS = MINI_SERVICE_ITEMS.map((item) => item.key);

export const DEFAULT_MINI_THEME: Record<string, string> = {
  background: "#f8f8f8",
  card: "#ffffff",
  text: "#141414",
  muted: "#9c9c9c",
  primary: "#1878f3",
  ink: "#141414",
  line: "rgba(0,0,0,0.06)",
};

const LEGACY_THEME_COLORS: Record<string, Record<string, string>> = {
  background: {
    "#111111": "#f8f8f8",
    "#f5f5f5": "#f8f8f8",
    "#f4f1ea": "#f8f8f8",
    "#fbf9f5": "#f8f8f8",
    "#15130f": "#f8f8f8",
  },
  card: {
    "#1c1c1e": "#ffffff",
    "#fbf9f5": "#ffffff",
  },
  text: {
    "#f5f5f5": "#141414",
    "#1a1a1a": "#141414",
    "#15130f": "#141414",
  },
  muted: {
    "#8e8e93": "#9c9c9c",
    "#8c857a": "#9c9c9c",
  },
  primary: {
    "#ff2d55": "#1878f3",
    "#ff6a00": "#1878f3",
    "#c0432a": "#1878f3",
  },
};

function isDarkColor(value: string): boolean {
  const match = /^#?([0-9a-f]{6})$/i.exec(String(value || "").trim());
  if (!match) return false;
  const hex = match[1];
  const red = parseInt(hex.slice(0, 2), 16);
  const green = parseInt(hex.slice(2, 4), 16);
  const blue = parseInt(hex.slice(4, 6), 16);
  return (red * 299 + green * 587 + blue * 114) / 1000 < 128;
}

export function resolveMiniTheme(theme?: Record<string, string>): Record<string, string> {
  const incoming = theme || {};
  const resolved: Record<string, string> = { ...DEFAULT_MINI_THEME };
  Object.keys(LEGACY_THEME_COLORS).forEach((key) => {
    const value = incoming[key];
    if (!value) return;
    const normalized = String(value).trim().toLowerCase();
    resolved[key] = LEGACY_THEME_COLORS[key][normalized] || value;
  });
  if (!incoming.ink) resolved.ink = resolved.text;
  if (isDarkColor(resolved.background)) {
    if (isDarkColor(resolved.ink)) resolved.ink = "#f8f8f8";
    if (isDarkColor(resolved.text)) resolved.text = "#f8f8f8";
    if (isDarkColor(resolved.muted)) resolved.muted = "#7d7d7d";
    if (isDarkColor(resolved.line)) resolved.line = "rgba(255,255,255,0.08)";
  }
  return resolved;
}

export function newBlockId(): string {
  return `block-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 7)}`;
}

export function createMiniPageBlock(type: MiniPageBlockType): MiniPageBlock {
  const id = newBlockId();
  const props: MiniPageBlockProps = {};
  if (type === "banner") {
    Object.assign(props, {
      images: [{ url: "", link: "" }],
      height: 320,
      interval: 3500,
      autoplay: true,
      circular: true,
      indicatorDots: true,
    });
  }
  if (type === "image") {
    Object.assign(props, { url: "", link: "", mode: "widthFix", radius: 0, padding: 32 });
  }
  if (type === "text") {
    Object.assign(props, {
      content: "在这里输入文字",
      size: 30,
      color: DEFAULT_MINI_THEME.text,
      align: "left",
      weight: "400",
      padding: 20,
    });
  }
  if (type === "notice") {
    Object.assign(props, {
      text: "公告内容",
      size: 26,
      color: DEFAULT_MINI_THEME.text,
      background: "transparent",
    });
  }
  if (type === "button") {
    Object.assign(props, {
      text: "立即查看",
      link: "",
      background: DEFAULT_MINI_THEME.primary,
      color: "#ffffff",
      radius: 24,
      size: 28,
      padding: 24,
    });
  }
  if (type === "albums") {
    Object.assign(props, { title: "我的相册", titleSize: 34, titleColor: DEFAULT_MINI_THEME.text });
  }
  if (type === "grid") {
    Object.assign(props, {
      images: [{ url: "", link: "" }, { url: "", link: "" }, { url: "", link: "" }],
      columns: 3,
      gap: 8,
      height: 220,
      radius: 0,
      padding: 32,
    });
  }
  if (type === "divider") {
    Object.assign(props, { color: "", height: 1, margin: 24 });
  }
  if (type === "spacer") {
    Object.assign(props, { height: 32 });
  }
  if (type === "video") {
    Object.assign(props, { src: "", poster: "", height: 420, radius: 0, padding: 32 });
  }
  if (type === "ad") {
    Object.assign(props, {
      adUnitId: "",
      adType: "banner",
      adTheme: "",
      padding: 32,
    });
  }
  if (type === "rich_text") {
    Object.assign(props, {
      html: "<p>支持基础 HTML 标签</p>",
      size: 28,
      color: DEFAULT_MINI_THEME.text,
      padding: 32,
    });
  }
  if (type === "services") {
    Object.assign(props, {
      title: "服务",
      items: [...MINI_SERVICE_KEYS],
    });
  }
  if (type === "subscribe") {
    Object.assign(props, {
      title: "开启更新提醒",
      titleSize: 34,
      description: "相册更新与访问提醒可第一时间收到",
      buttonText: "开启通知",
      buttonBackground: DEFAULT_MINI_THEME.primary,
      templateIds: [],
    });
  }
  if (type === "card") {
    Object.assign(props, {
      url: "",
      title: "图文卡片",
      description: "补充一句简短说明",
      link: "",
      buttonText: "查看详情",
      radius: 20,
      padding: 32,
    });
  }
  if (type === "nav") {
    Object.assign(props, {
      title: "快捷入口",
      navItems: [
        { icon: "🖼", label: "相册", link: "" },
        { icon: "🔍", label: "搜索", link: "pages/search/search" },
        { icon: "🎟", label: "兑换", link: "pages/redeem/redeem" },
        { icon: "ℹ", label: "关于", link: "pages/about/about" },
      ],
      columns: 4,
    });
  }
  if (type === "search") {
    Object.assign(props, {
      placeholder: "搜索相册名称或关键字",
      buttonText: "搜索",
    });
  }
  if (type === "profile") {
    Object.assign(props, {
      title: "我的",
      showUid: true,
    });
  }
  if (type === "reader") {
    Object.assign(props, {
      title: "在线阅读",
      description: "PDF 文档与图文文章在线阅读",
      buttonText: "进入阅读",
    });
  }
  if (type === "tabs") {
    Object.assign(props, {
      tabs: [
        { label: "标签一", components: [] },
        { label: "标签二", components: [] },
      ],
    });
  }
  if (type === "columns") {
    Object.assign(props, {
      panes: [
        { width: 50, components: [] },
        { width: 50, components: [] },
      ],
      gap: 16,
      padding: 16,
    });
  }
  return { id, type, props };
}

export function ensureMiniPageDraft(config: {
  title?: string;
  theme?: Record<string, string>;
  components?: Array<{ id: string; type: string; props?: Record<string, unknown> }>;
  sections?: MiniPageDraftConfig["sections"];
  is_home?: boolean;
  single_page?: boolean;
  share_enabled?: boolean;
}): MiniPageDraftConfig {
  return {
    title: config.title || "相册",
    theme: resolveMiniTheme(config.theme),
    components: Array.isArray(config.components)
      ? config.components.map((component) => ({
          id: component.id,
          type: component.type as MiniPageBlockType,
          props: (component.props || {}) as MiniPageBlockProps,
        }))
      : [],
    ...(config.sections ? { sections: config.sections } : {}),
    ...(config.is_home !== undefined ? { is_home: config.is_home } : {}),
    ...(config.single_page !== undefined ? { single_page: config.single_page } : {}),
    ...(config.share_enabled !== undefined ? { share_enabled: config.share_enabled } : {}),
  };
}
