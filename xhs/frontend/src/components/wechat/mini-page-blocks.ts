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
  | "subscribe";

export type MiniPageImage = {
  url: string;
  link: string;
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
  columns?: number;
  gap?: number;
  margin?: number;
  interval?: number;
  autoplay?: boolean;
  circular?: boolean;
  indicatorDots?: boolean;
  html?: string;
  templateIds?: string[];
  description?: string;
  buttonText?: string;
  adUnitId?: string;
  adType?: string;
  adTheme?: string;
  adIntervals?: number;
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
};

export const DEFAULT_MINI_THEME: Record<string, string> = {
  background: "#111111",
  card: "#1c1c1e",
  text: "#f5f5f5",
  muted: "#8e8e93",
  primary: "#ff2d55",
};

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
    Object.assign(props, { url: "", link: "", mode: "widthFix", radius: 16, padding: 24 });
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
      color: "#ff8fa3",
      background: "rgba(255,45,85,0.12)",
    });
  }
  if (type === "button") {
    Object.assign(props, {
      text: "立即查看",
      link: "",
      background: DEFAULT_MINI_THEME.primary,
      color: "#ffffff",
      radius: 999,
      size: 30,
      padding: 16,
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
      radius: 12,
      padding: 16,
    });
  }
  if (type === "divider") {
    Object.assign(props, { color: "rgba(255,255,255,0.12)", height: 1, margin: 20 });
  }
  if (type === "spacer") {
    Object.assign(props, { height: 32 });
  }
  if (type === "video") {
    Object.assign(props, { src: "", poster: "", height: 420, radius: 16, padding: 24 });
  }
  if (type === "ad") {
    Object.assign(props, {
      adUnitId: "",
      adType: "banner",
      adTheme: "",
      padding: 24,
    });
  }
  if (type === "rich_text") {
    Object.assign(props, {
      html: "<p>支持基础 HTML 标签</p>",
      size: 28,
      color: DEFAULT_MINI_THEME.text,
      padding: 24,
    });
  }
  if (type === "subscribe") {
    Object.assign(props, {
      title: "开启更新提醒",
      description: "相册更新与访问提醒可第一时间收到",
      buttonText: "开启通知",
      templateIds: [],
    });
  }
  return { id, type, props };
}

export function ensureMiniPageDraft(config: {
  title?: string;
  theme?: Record<string, string>;
  components?: Array<{ id: string; type: string; props?: Record<string, unknown> }>;
}): MiniPageDraftConfig {
  return {
    title: config.title || "相册",
    theme: { ...DEFAULT_MINI_THEME, ...(config.theme || {}) },
    components: Array.isArray(config.components)
      ? config.components.map((component) => ({
          id: component.id,
          type: component.type as MiniPageBlockType,
          props: (component.props || {}) as MiniPageBlockProps,
        }))
      : [],
  };
}
