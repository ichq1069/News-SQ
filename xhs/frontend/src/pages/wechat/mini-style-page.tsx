import {
  AutoComplete,
  Button,
  Card,
  Empty,
  Input,
  InputNumber,
  Modal,
  Segmented,
  Select,
  Space,
  Switch,
  Table,
  Tabs,
  Tag,
  Typography,
  Upload,
  message,
} from "antd";
import type { UploadProps } from "antd";
import {
  DeleteOutlined,
  EditOutlined,
  GiftOutlined,
  PlusOutlined,
  ReloadOutlined,
  ThunderboltOutlined,
  UploadOutlined,
} from "@ant-design/icons";
import { useEffect, useMemo, useRef, useState } from "react";
import type { CSSProperties } from "react";

import { PageHeader } from "../../components/layout/app-shell";
import {
  createWechatMiniFrame,
  createWechatMiniMedal,
  deleteWechatMiniFrame,
  deleteWechatMiniMedal,
  fetchWechatAccounts,
  fetchWechatMiniAccountUsers,
  fetchWechatMiniFrames,
  fetchWechatMiniMedals,
  generateWechatMiniFrameImage,
  generateWechatMiniFrameStyle,
  grantWechatMiniMedal,
  updateWechatMiniFrame,
  updateWechatMiniMedal,
  uploadWechatMiniStyleAsset,
} from "../../lib/api";
import type {
  WechatAccount,
  WechatMiniFrameAdmin,
  WechatMiniFrameGeometry,
  WechatMiniFrameInput,
  WechatMiniFrameKind,
  WechatMiniFrameStyle,
  WechatMiniFrameUnlockType,
  WechatMiniMedalAdmin,
  WechatMiniMedalInput,
  WechatMiniMedalRuleType,
  WechatMiniUserRow,
} from "../../types";

const { Text } = Typography;

const RULE_OPTIONS: { value: WechatMiniMedalRuleType; label: string; hint: string }[] = [
  { value: "manual", label: "手动/任务/商城获得", hint: "不自动解锁，由后台授予或活动发放" },
  { value: "birth_days", label: "注册天数达到", hint: "统计用户注册至今的自然日天数" },
  { value: "checkin_streak", label: "连续签到达到", hint: "统计当前连续签到天数" },
  { value: "checkin_total", label: "累计签到达到", hint: "统计历史签到总次数（含补签）" },
  { value: "points_earned", label: "累计获得积分达到", hint: "统计历史累计获得积分" },
  { value: "invite_count", label: "邀请好友达到", hint: "统计成功邀请的好友数量" },
  { value: "task_count", label: "完成任务达到", hint: "统计已领取奖励的任务次数" },
];

const ICON_OPTIONS = [
  { value: "medalfill", label: "勋章" },
  { value: "medal", label: "勋章线框" },
  { value: "crownfill", label: "皇冠" },
  { value: "vipcard", label: "会员卡" },
  { value: "presentfill", label: "礼盒" },
  { value: "calendarfill", label: "日历" },
  { value: "communityfill", label: "社群" },
  { value: "rankfill", label: "排行" },
  { value: "likefill", label: "点赞" },
  { value: "starfill", label: "星星" },
];

const UNLOCK_OPTIONS: { value: WechatMiniFrameUnlockType; label: string }[] = [
  { value: "free", label: "免费领取" },
  { value: "points", label: "积分兑换" },
  { value: "medal", label: "勋章解锁" },
];

const CSS_PRESET = [
  { value: "frame-classic", label: "经典白", ring: "#e2e8f0" },
  { value: "frame-gold", label: "鎏金", ring: "#f6b23f" },
  { value: "frame-neon", label: "霓虹", ring: "#8b5cf6" },
  { value: "frame-sakura", label: "樱花", ring: "#f472b6" },
  { value: "frame-ocean", label: "海洋", ring: "#22d3ee" },
  { value: "frame-star", label: "星耀", ring: "#facc15" },
];

const EMPTY_MEDAL: WechatMiniMedalInput = {
  code: "",
  name: "",
  description: "",
  icon: "medalfill",
  image_url: "",
  color: "#1878f3",
  rule_type: "manual",
  rule_value: 0,
  enabled: true,
  sort_order: 0,
};

const EMPTY_FRAME: WechatMiniFrameInput = {
  code: "",
  name: "",
  kind: "css",
  css_class: "frame-classic",
  image_url: "",
  style: null,
  price_points: 0,
  unlock_type: "free",
  unlock_medal_id: 0,
  enabled: true,
  sort_order: 0,
};

const DEFAULT_FRAME_STYLE: WechatMiniFrameStyle = {
  mode: "solid",
  colors: ["#f6b23f"],
  angle: 135,
  width: 6,
  glow: "#f6b23f",
  glow_blur: 24,
  glow_alpha: 55,
  dashed: false,
  anim: "none",
  anim_speed: 6,
  emblem: "",
  emblem_pos: "bottom-right",
  emblem_size: 36,
  emblem_color: "#ffffff",
  emblem_bg: "",
};

const EMBLEM_POSITION_OPTIONS = [
  { value: "bottom-right", label: "右下" },
  { value: "top-right", label: "右上" },
  { value: "top", label: "顶部" },
  { value: "bottom", label: "底部" },
  { value: "left", label: "左侧" },
  { value: "right", label: "右侧" },
  { value: "top-left", label: "左上" },
  { value: "bottom-left", label: "左下" },
  { value: "all", label: "四向环绕" },
];

const HEX_COLOR_RE = /^#[0-9a-fA-F]{6}$/;
const FRAME_SHEEN_BG =
  "conic-gradient(from 205deg, rgba(255,255,255,0) 0deg, rgba(255,255,255,0.9) 30deg, rgba(255,255,255,0.18) 62deg, rgba(255,255,255,0) 100deg, rgba(255,255,255,0) 218deg, rgba(255,255,255,0.32) 248deg, rgba(255,255,255,0) 288deg)";

function hexToRgb(hex: string): [number, number, number] {
  return [parseInt(hex.slice(1, 3), 16), parseInt(hex.slice(3, 5), 16), parseInt(hex.slice(5, 7), 16)];
}

function hex2(value: number): string {
  const text = Math.max(0, Math.min(255, Math.round(value))).toString(16);
  return text.length < 2 ? `0${text}` : text;
}

function mixHex(a: string, b: string, t: number): string {
  const A = hexToRgb(a);
  const B = hexToRgb(b);
  return `#${hex2(A[0] + (B[0] - A[0]) * t)}${hex2(A[1] + (B[1] - A[1]) * t)}${hex2(A[2] + (B[2] - A[2]) * t)}`;
}

const lightenHex = (color: string, t: number) => mixHex(color, "#ffffff", t);
const darkenHex = (color: string, t: number) => mixHex(color, "#000000", t);

function hexToRgba(hex: string, alpha: number): string {
  const raw = String(hex || "").trim();
  if (!HEX_COLOR_RE.test(raw)) return `rgba(148, 163, 184, ${alpha})`;
  const [r, g, b] = hexToRgb(raw);
  return `rgba(${r}, ${g}, ${b}, ${alpha})`;
}

function metallicGradient(colors: string[], angle: number): string {
  if (colors.length === 1) return colors[0];
  const stops: string[] = [];
  if (colors.length === 2) {
    stops.push(
      `${colors[0]} 0%`,
      `${lightenHex(colors[0], 0.55)} 16%`,
      `${colors[1]} 40%`,
      `${lightenHex(colors[1], 0.38)} 54%`,
      `${darkenHex(colors[0], 0.12)} 74%`,
      `${colors[0]} 100%`,
    );
  } else {
    stops.push(
      `${colors[0]} 0%`,
      `${lightenHex(colors[0], 0.5)} 12%`,
      `${colors[1]} 34%`,
      `${lightenHex(colors[1], 0.5)} 48%`,
      `${colors[2]} 68%`,
      `${lightenHex(colors[2], 0.35)} 82%`,
      `${colors[0]} 100%`,
    );
  }
  return `linear-gradient(${angle}deg, ${stops.join(", ")})`;
}

function emblemGradient(colors: string[], angle: number): string {
  if (colors.length === 1) return `linear-gradient(135deg, ${darkenHex(colors[0], 0.18)}, ${darkenHex(colors[0], 0.42)})`;
  const dark = colors.map((color) => darkenHex(color, 0.34));
  if (dark.length === 2) {
    return `linear-gradient(${angle}deg, ${dark[0]} 0%, ${mixHex(dark[0], "#ffffff", 0.16)} 42%, ${dark[1]} 100%)`;
  }
  return `linear-gradient(${angle}deg, ${dark[0]} 0%, ${dark[1]} 52%, ${dark[2]} 100%)`;
}

const EMBLEM_OFFSET_STYLES: Record<string, (s: number) => CSSProperties> = {
  top: (s) => ({ left: "50%", top: -Math.round(s * 0.4), transform: "translateX(-50%)" }),
  "top-right": (s) => ({ right: Math.round(s * 0.12), top: Math.round(s * 0.12) }),
  right: (s) => ({ right: -Math.round(s * 0.4), top: "50%", transform: "translateY(-50%)" }),
  "bottom-right": (s) => ({ right: Math.round(s * 0.12), bottom: Math.round(s * 0.12) }),
  bottom: (s) => ({ left: "50%", bottom: -Math.round(s * 0.4), transform: "translateX(-50%)" }),
  "bottom-left": (s) => ({ left: Math.round(s * 0.12), bottom: Math.round(s * 0.12) }),
  left: (s) => ({ left: -Math.round(s * 0.4), top: "50%", transform: "translateY(-50%)" }),
  "top-left": (s) => ({ left: Math.round(s * 0.12), top: Math.round(s * 0.12) }),
};

function frameRingAnimCss(anim?: string, speed?: number): string | undefined {
  const sec = Math.max(1, Math.min(20, Number(speed) || 6));
  if (anim === "spin" || anim === "spin_pulse") return `mini-frame-spin ${sec}s linear infinite`;
  return undefined;
}

function frameGlowAnimCss(anim?: string, speed?: number): string | undefined {
  const sec = Math.max(1, Math.min(20, Number(speed) || 6));
  if (anim === "pulse" || anim === "spin_pulse") return `mini-frame-breathe ${sec}s ease-in-out infinite`;
  return undefined;
}

function FrameVisualPreview({
  kind,
  cssClass,
  imageUrl,
  style,
  geometry,
  size = 120,
  animate = false,
}: {
  kind: WechatMiniFrameKind;
  cssClass?: string;
  imageUrl?: string;
  style?: WechatMiniFrameStyle | null;
  geometry?: WechatMiniFrameGeometry | null;
  size?: number;
  animate?: boolean;
}) {
  const scale = size / 152;
  const ringWidth = style
    ? Math.max(2, Math.round((Number(style.width) || 6) * scale))
    : Math.max(2, Math.round(6 * scale));
  const mockAvatar = (
    <div
      style={{
        width: "100%",
        height: "100%",
        borderRadius: "50%",
        background: "linear-gradient(135deg, #eaf1ff 0%, #f2eeff 100%)",
        color: "#1878f3",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        fontSize: Math.max(10, Math.round(size * 0.3)),
        fontWeight: 600,
      }}
    >
      微
    </div>
  );
  if (kind === "image") {
    const geo = geometry && geometry.width > 0 && geometry.height > 0 && geometry.r > 0 ? geometry : null;
    const imgW = geo ? geo.width : 1;
    const imgH = geo ? geo.height : 1;
    const cx = geo ? geo.cx : imgW / 2;
    const cy = geo ? geo.cy : imgH / 2;
    const holeR = geo ? geo.r : Math.min(imgW, imgH) * 0.38;
    const imgScale = (size / 2) / holeR;
    return (
      <div style={{ position: "relative", width: size, height: size, overflow: "visible" }}>
        <div
          style={{
            position: "absolute",
            left: 0,
            top: 0,
            width: size,
            height: size,
            borderRadius: "50%",
            overflow: "hidden",
            zIndex: 1,
          }}
        >
          {mockAvatar}
        </div>
        {imageUrl ? (
          <img
            src={imageUrl}
            alt=""
            style={{
              position: "absolute",
              left: size / 2 - cx * imgScale,
              top: size / 2 - cy * imgScale,
              width: imgW * imgScale,
              height: imgH * imgScale,
              objectFit: "contain",
              display: "block",
              zIndex: 2,
              pointerEvents: "none",
              filter: "drop-shadow(0 4px 10px rgba(15, 23, 42, 0.28))",
            }}
          />
        ) : null}
      </div>
    );
  }
  const colors = style
    ? (Array.isArray(style.colors) ? style.colors : []).filter((item) => HEX_COLOR_RE.test(String(item || "")))
    : [];
  if (style && colors.length) {
    const width = Math.max(2, Math.min(20, Number(style.width) || 6));
    const paramRingWidth = Math.max(1, Math.round(width * scale));
    const gradient = style.mode === "gradient" && colors.length >= 2;
    const angle = Math.max(0, Math.min(360, Number(style.angle) || 135));
    const glow = HEX_COLOR_RE.test(String(style.glow || "")) ? String(style.glow) : "";
    const glowAlphaRaw = Number(style.glow_alpha);
    let alpha = Math.max(0, Math.min(100, Number.isNaN(glowAlphaRaw) ? 55 : glowAlphaRaw)) / 100;
    let blur = Math.max(0, Math.min(80, Number(style.glow_blur) || 0));
    const anim = String(style.anim || "none");
    const wantsPulse = anim === "pulse" || anim === "spin_pulse";
    let glowColor = glow;
    if (wantsPulse) {
      if (!glowColor) glowColor = colors[0];
      if (!blur) blur = 24;
      if (Number.isNaN(glowAlphaRaw)) alpha = 0.36;
    }
    const glowShadow =
      glowColor && blur > 0
        ? `0 0 ${Math.max(1, Math.round(blur * 0.55 * scale))}px ${hexToRgba(glowColor, Math.min(1, alpha * 0.85))}, 0 0 ${Math.max(2, Math.round(blur * 1.35 * scale))}px ${hexToRgba(glowColor, Math.min(1, alpha * 0.45))}`
        : undefined;
    const glowStyle: CSSProperties | null = glowShadow
      ? {
          position: "absolute",
          left: 0,
          top: 0,
          width: size,
          height: size,
          borderRadius: "50%",
          boxShadow: glowShadow,
          zIndex: 0,
          pointerEvents: "none",
          animation: animate ? frameGlowAnimCss(anim, style.anim_speed) : undefined,
        }
      : null;
    const ringStyle: CSSProperties = {
      position: "absolute",
      left: 0,
      top: 0,
      width: size,
      height: size,
      borderRadius: "50%",
      boxSizing: "border-box",
      pointerEvents: "none",
      zIndex: 1,
      background: gradient ? metallicGradient(colors, angle) : colors[0],
      boxShadow: `inset 0 0 0 ${Math.max(1, Math.round(1.5 * scale))}px rgba(255,255,255,0.38), inset 0 -${Math.max(1, Math.round(4 * scale))}px ${Math.max(2, Math.round(9 * scale))}px rgba(0,0,0,0.2), 0 ${Math.round(2 * scale)}px ${Math.max(1, Math.round(6 * scale))}px rgba(15,23,42,0.22)`,
    };
    if (!gradient && style.dashed) {
      ringStyle.background = "transparent";
      ringStyle.border = `${paramRingWidth}px dashed ${colors[0]}`;
      ringStyle.boxShadow = undefined;
    }
    if (animate) {
      const ringAnim = frameRingAnimCss(anim, style.anim_speed);
      if (ringAnim) ringStyle.animation = ringAnim;
    }
    const innerSize = Math.max(8, size - paramRingWidth * 2);
    const borderW = Math.max(1, Math.round(2 * scale));
    const emblemText = String(style.emblem || "").trim();
    const emblemSize = Math.max(10, Math.round((Number(style.emblem_size) || 36) * scale));
    const emblemColor = HEX_COLOR_RE.test(String(style.emblem_color || "")) ? String(style.emblem_color) : "#ffffff";
    const emblemBg = HEX_COLOR_RE.test(String(style.emblem_bg || "")) ? String(style.emblem_bg) : "";
    const emblemBgCss = emblemBg || (gradient ? emblemGradient(colors, angle) : emblemGradient([colors[0]], angle));
    const positions =
      style.emblem_pos === "all"
        ? ["top", "right", "bottom", "left"]
        : [String(style.emblem_pos || "bottom-right")];
    return (
      <div style={{ position: "relative", width: size, height: size }}>
        {glowStyle ? <div style={glowStyle} /> : null}
        <div style={ringStyle} />
        {!style.dashed ? (
          <div
            style={{
              position: "absolute",
              left: 0,
              top: 0,
              width: size,
              height: size,
              borderRadius: "50%",
              zIndex: 2,
              pointerEvents: "none",
              background: FRAME_SHEEN_BG,
            }}
          />
        ) : null}
        <div
          style={{
            position: "absolute",
            left: paramRingWidth,
            top: paramRingWidth,
            width: innerSize,
            height: innerSize,
            borderRadius: "50%",
            overflow: "hidden",
            zIndex: 3,
            boxSizing: "border-box",
            border: `${borderW}px solid rgba(255,255,255,0.92)`,
          }}
        >
          {mockAvatar}
        </div>
        {emblemText
          ? positions.map((pos, index) => {
              const offset = (EMBLEM_OFFSET_STYLES[pos] || EMBLEM_OFFSET_STYLES["bottom-right"])(emblemSize);
              return (
                <span
                  key={`${pos}-${index}`}
                  style={{
                    position: "absolute",
                    zIndex: 4,
                    pointerEvents: "none",
                    width: emblemSize,
                    height: emblemSize,
                    borderRadius: "50%",
                    background: emblemBgCss,
                    border: `${borderW}px solid rgba(255,255,255,0.92)`,
                    color: emblemColor,
                    fontSize: Math.max(8, Math.round(emblemSize * 0.55)),
                    fontWeight: 700,
                    lineHeight: 1,
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "center",
                    boxSizing: "border-box",
                    boxShadow: `0 ${Math.max(1, Math.round(2 * scale))}px ${Math.max(2, Math.round(8 * scale))}px rgba(0,0,0,0.32)`,
                    textShadow: "0 1px 2px rgba(0,0,0,0.3)",
                    ...offset,
                  }}
                >
                  {emblemText}
                </span>
              );
            })
          : null}
      </div>
    );
  }
  const preset = CSS_PRESET.find((item) => item.value === cssClass);
  const ringColor = preset?.ring || "#94a3b8";
  return (
    <div style={{ position: "relative", width: size, height: size }}>
      <div
        style={{
          position: "absolute",
          left: 0,
          top: 0,
          width: size,
          height: size,
          borderRadius: "50%",
          boxSizing: "border-box",
          border: `${ringWidth}px solid ${ringColor}`,
          boxShadow: `0 0 ${Math.max(2, Math.round(16 * scale))}px ${ringColor}88`,
        }}
      />
      <div
        style={{
          position: "absolute",
          left: ringWidth,
          top: ringWidth,
          width: size - ringWidth * 2,
          height: size - ringWidth * 2,
          borderRadius: "50%",
          overflow: "hidden",
        }}
      >
        {mockAvatar}
      </div>
    </div>
  );
}

function FramePreview({ frame }: { frame: WechatMiniFrameAdmin }) {
  return (
    <FrameVisualPreview
      kind={frame.kind}
      cssClass={frame.css_class}
      imageUrl={frame.image_url}
      style={frame.style}
      geometry={frame.image_geometry}
      size={44}
      animate={false}
    />
  );
}

export function WechatMiniStylePage() {
  const [accounts, setAccounts] = useState<WechatAccount[]>([]);
  const [accountId, setAccountId] = useState<number | undefined>(undefined);
  const [medals, setMedals] = useState<WechatMiniMedalAdmin[]>([]);
  const [frames, setFrames] = useState<WechatMiniFrameAdmin[]>([]);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [tab, setTab] = useState("medals");

  const [medalModal, setMedalModal] = useState(false);
  const [editingMedal, setEditingMedal] = useState<WechatMiniMedalAdmin | null>(null);
  const [medalDraft, setMedalDraft] = useState<WechatMiniMedalInput>(EMPTY_MEDAL);

  const [frameModal, setFrameModal] = useState(false);
  const [editingFrame, setEditingFrame] = useState<WechatMiniFrameAdmin | null>(null);
  const [frameDraft, setFrameDraft] = useState<WechatMiniFrameInput>(EMPTY_FRAME);
  const [uploading, setUploading] = useState(false);
  const [aiStyleLoading, setAiStyleLoading] = useState(false);
  const [aiImageLoading, setAiImageLoading] = useState(false);
  const [frameImageGeometry, setFrameImageGeometry] = useState<WechatMiniFrameGeometry | null>(null);
  const [frameStyleHint, setFrameStyleHint] = useState("");

  const [grantTarget, setGrantTarget] = useState<WechatMiniMedalAdmin | null>(null);
  const [grantUserId, setGrantUserId] = useState<number | undefined>(undefined);
  const [userOptions, setUserOptions] = useState<WechatMiniUserRow[]>([]);
  const [userLoading, setUserLoading] = useState(false);
  const searchTimer = useRef<number | undefined>(undefined);

  useEffect(() => {
    void fetchWechatAccounts({ include_mini: true }).then(({ items: list }) => {
      const mini = list.filter((item) => item.account_type === "mini" && item.enabled);
      setAccounts(mini);
      if (mini[0]) setAccountId(mini[0].id);
    });
  }, []);

  const load = async () => {
    if (!accountId) return;
    setLoading(true);
    try {
      const [medalItems, frameItems] = await Promise.all([
        fetchWechatMiniMedals(accountId),
        fetchWechatMiniFrames(accountId),
      ]);
      setMedals(medalItems);
      setFrames(frameItems);
    } catch (error) {
      message.error(error instanceof Error ? error.message : "加载勋章与头像框失败");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void load();
  }, [accountId]);

  const enabledMedals = useMemo(() => medals.filter((item) => item.enabled), [medals]);

  const ruleLabel = (type: WechatMiniMedalRuleType) =>
    RULE_OPTIONS.find((item) => item.value === type)?.label || type;

  const openCreateMedal = () => {
    setEditingMedal(null);
    setMedalDraft({ ...EMPTY_MEDAL });
    setMedalModal(true);
  };

  const openEditMedal = (medal: WechatMiniMedalAdmin) => {
    setEditingMedal(medal);
    setMedalDraft({
      code: medal.code,
      name: medal.name,
      description: medal.description,
      icon: medal.icon,
      image_url: medal.image_url,
      color: medal.color,
      rule_type: medal.rule_type,
      rule_value: medal.rule_value,
      enabled: medal.enabled,
      sort_order: medal.sort_order,
    });
    setMedalModal(true);
  };

  const submitMedal = async () => {
    if (!accountId) return;
    if (!medalDraft.name.trim()) {
      message.warning("请填写勋章名称");
      return;
    }
    setSaving(true);
    try {
      if (editingMedal) {
        await updateWechatMiniMedal(accountId, editingMedal.id, {
          ...medalDraft,
          name: medalDraft.name.trim(),
        });
        message.success("勋章已更新");
      } else {
        await createWechatMiniMedal(accountId, {
          ...medalDraft,
          name: medalDraft.name.trim(),
        });
        message.success("勋章已新增");
      }
      setMedalModal(false);
      await load();
    } catch (error) {
      message.error(error instanceof Error ? error.message : "保存失败");
    } finally {
      setSaving(false);
    }
  };

  const removeMedal = (medal: WechatMiniMedalAdmin) => {
    if (!accountId) return;
    Modal.confirm({
      title: `删除勋章「${medal.name}」？`,
      content: "删除后已发放给用户的该勋章记录也会一并移除，相关头像框会改为免费领取。",
      okText: "删除",
      okButtonProps: { danger: true },
      cancelText: "取消",
      onOk: async () => {
        try {
          await deleteWechatMiniMedal(accountId, medal.id);
          message.success("勋章已删除");
          await load();
        } catch (error) {
          message.error(error instanceof Error ? error.message : "删除失败");
        }
      },
    });
  };

  const searchUsers = (keyword: string) => {
    if (!accountId) return;
    window.clearTimeout(searchTimer.current);
    searchTimer.current = window.setTimeout(async () => {
      setUserLoading(true);
      try {
        const result = await fetchWechatMiniAccountUsers(accountId, {
          keyword,
          page: 1,
          page_size: 20,
        });
        setUserOptions(result.items || []);
      } catch {
        setUserOptions([]);
      } finally {
        setUserLoading(false);
      }
    }, 300);
  };

  const openGrant = (medal: WechatMiniMedalAdmin) => {
    setGrantTarget(medal);
    setGrantUserId(undefined);
    void searchUsers("");
  };

  const submitGrant = async () => {
    if (!accountId || !grantTarget || !grantUserId) {
      message.warning("请选择要授予的用户");
      return;
    }
    setSaving(true);
    try {
      await grantWechatMiniMedal(accountId, grantTarget.id, grantUserId);
      message.success("勋章已授予");
      setGrantTarget(null);
      await load();
    } catch (error) {
      message.error(error instanceof Error ? error.message : "授予失败");
    } finally {
      setSaving(false);
    }
  };

  const openCreateFrame = () => {
    setEditingFrame(null);
    setFrameDraft({ ...EMPTY_FRAME });
    setFrameStyleHint("");
    setFrameImageGeometry(null);
    setFrameModal(true);
  };

  const openEditFrame = (frame: WechatMiniFrameAdmin) => {
    setEditingFrame(frame);
    setFrameDraft({
      code: frame.code,
      name: frame.name,
      kind: frame.kind,
      css_class: frame.css_class || "frame-classic",
      image_url: frame.image_url,
      style: frame.style
        ? {
            ...DEFAULT_FRAME_STYLE,
            ...frame.style,
            colors: Array.isArray(frame.style.colors) ? [...frame.style.colors] : [...DEFAULT_FRAME_STYLE.colors],
          }
        : null,
      price_points: frame.price_points,
      unlock_type: frame.unlock_type,
      unlock_medal_id: frame.unlock_medal_id,
      enabled: frame.enabled,
      sort_order: frame.sort_order,
    });
    setFrameStyleHint("");
    setFrameImageGeometry(frame.image_geometry || null);
    setFrameModal(true);
  };

  const styleUpload = (apply: (url: string) => void, label: string): UploadProps => ({
    accept: "image/png,image/webp",
    showUploadList: false,
    beforeUpload: async (file) => {
      if (!accountId) return false;
      setUploading(true);
      try {
        const result = await uploadWechatMiniStyleAsset(accountId, file as File);
        apply(result.url);
        message.success(`${label}图片已上传`);
      } catch (error) {
        message.error(error instanceof Error ? error.message : "上传失败");
      } finally {
        setUploading(false);
      }
      return false;
    },
  });

  const submitFrame = async () => {
    if (!accountId) return;
    if (!frameDraft.name.trim()) {
      message.warning("请填写头像框名称");
      return;
    }
    if (frameDraft.kind === "css") {
      if (frameDraft.style) {
        const colors = frameDraft.style.colors || [];
        if (!colors[0] || !HEX_COLOR_RE.test(String(colors[0]))) {
          message.warning("请设置有效的主色（#RRGGBB）");
          return;
        }
        if (frameDraft.style.mode === "gradient" && (!colors[1] || !HEX_COLOR_RE.test(String(colors[1])))) {
          message.warning("请设置有效的渐变第二色（#RRGGBB）");
          return;
        }
        if (String(frameDraft.style.glow || "").trim() && !HEX_COLOR_RE.test(String(frameDraft.style.glow))) {
          message.warning("光晕颜色格式应为 #RRGGBB 或留空");
          return;
        }
        if (String(frameDraft.style.emblem_color || "").trim() && !HEX_COLOR_RE.test(String(frameDraft.style.emblem_color))) {
          message.warning("图标颜色格式应为 #RRGGBB");
          return;
        }
        if (String(frameDraft.style.emblem_bg || "").trim() && !HEX_COLOR_RE.test(String(frameDraft.style.emblem_bg))) {
          message.warning("图标底色格式应为 #RRGGBB 或留空");
          return;
        }
      } else if (!String(frameDraft.css_class || "").trim()) {
        message.warning("请填写样式类名或改用参数样式");
        return;
      }
    }
    if (frameDraft.kind === "image" && !String(frameDraft.image_url || "").trim()) {
      message.warning("请上传头像框图片");
      return;
    }
    if (frameDraft.unlock_type === "medal" && !frameDraft.unlock_medal_id) {
      message.warning("请选择解锁所需勋章");
      return;
    }
    setSaving(true);
    try {
      const stylePayload =
        frameDraft.kind === "css" && frameDraft.style
          ? {
              mode: frameDraft.style.mode === "gradient" ? ("gradient" as const) : ("solid" as const),
              colors: (frameDraft.style.mode === "gradient"
                ? [frameDraft.style.colors[0], frameDraft.style.colors[1]]
                : [frameDraft.style.colors[0]]
              ).map((item) => String(item || "").trim().toLowerCase()),
              angle: Number(frameDraft.style.angle ?? 135),
              width: Number(frameDraft.style.width ?? 6),
              glow: String(frameDraft.style.glow || "").trim().toLowerCase(),
              glow_blur: Number(frameDraft.style.glow_blur ?? 24),
              glow_alpha: Number(frameDraft.style.glow_alpha ?? 55),
              dashed: Boolean(frameDraft.style.dashed),
              anim: frameDraft.style.anim || "none",
              anim_speed: Number(frameDraft.style.anim_speed ?? 6),
              emblem: String(frameDraft.style.emblem || "").trim().slice(0, 12),
              emblem_pos: frameDraft.style.emblem_pos || "bottom-right",
              emblem_size: Number(frameDraft.style.emblem_size ?? 36),
              emblem_color: String(frameDraft.style.emblem_color || "#ffffff").trim().toLowerCase(),
              emblem_bg: String(frameDraft.style.emblem_bg || "").trim().toLowerCase(),
            }
          : null;
      const payload: WechatMiniFrameInput = {
        ...frameDraft,
        name: frameDraft.name.trim(),
        css_class: frameDraft.kind === "css" && !stylePayload ? frameDraft.css_class : "",
        image_url: frameDraft.kind === "image" ? frameDraft.image_url : "",
        style: stylePayload,
        price_points: frameDraft.unlock_type === "points" ? frameDraft.price_points : 0,
        unlock_medal_id:
          frameDraft.unlock_type === "medal" ? frameDraft.unlock_medal_id : 0,
      };
      if (editingFrame) {
        await updateWechatMiniFrame(accountId, editingFrame.id, payload);
        message.success("头像框已更新");
      } else {
        await createWechatMiniFrame(accountId, payload);
        message.success("头像框已新增");
      }
      setFrameModal(false);
      await load();
    } catch (error) {
      message.error(error instanceof Error ? error.message : "保存失败");
    } finally {
      setSaving(false);
    }
  };

  const removeFrame = (frame: WechatMiniFrameAdmin) => {
    if (!accountId) return;
    Modal.confirm({
      title: `删除头像框「${frame.name}」？`,
      content: "删除后已拥有该头像框的用户会自动恢复为无头像框状态。",
      okText: "删除",
      okButtonProps: { danger: true },
      cancelText: "取消",
      onOk: async () => {
        try {
          await deleteWechatMiniFrame(accountId, frame.id);
          message.success("头像框已删除");
          await load();
        } catch (error) {
          message.error(error instanceof Error ? error.message : "删除失败");
        }
      },
    });
  };

  const patchMedal = (key: keyof WechatMiniMedalInput, value: unknown) => {
    setMedalDraft((prev) => ({ ...prev, [key]: value }));
  };

  const patchFrame = (key: keyof WechatMiniFrameInput, value: unknown) => {
    setFrameDraft((prev) => ({ ...prev, [key]: value }));
  };

  const patchFrameStyle = (patch: Partial<WechatMiniFrameStyle>) => {
    setFrameDraft((prev) => {
      const base = prev.style || { ...DEFAULT_FRAME_STYLE, colors: [...DEFAULT_FRAME_STYLE.colors] };
      return { ...prev, style: { ...DEFAULT_FRAME_STYLE, ...base, ...patch } };
    });
  };

  const patchFrameStyleColor = (index: number, value: string) => {
    setFrameDraft((prev) => {
      const base = prev.style || { ...DEFAULT_FRAME_STYLE, colors: [...DEFAULT_FRAME_STYLE.colors] };
      const colors = Array.isArray(base.colors) ? [...base.colors] : [];
      while (colors.length < 2) colors.push(colors[0] || "");
      colors[index] = value;
      return { ...prev, style: { ...DEFAULT_FRAME_STYLE, ...base, colors } };
    });
  };

  const aiGenerateFrameStyle = async () => {
    if (!accountId) return;
    if (!frameDraft.name.trim()) {
      message.warning("请先填写头像框名称");
      return;
    }
    setAiStyleLoading(true);
    try {
      const result = await generateWechatMiniFrameStyle(accountId, {
        name: frameDraft.name.trim(),
        hint: frameStyleHint.trim(),
      });
      if (!result.style) {
        message.error("AI 未返回有效样式参数，请重试");
        return;
      }
      const style = result.style;
      setFrameDraft((prev) => ({
        ...prev,
        kind: "css",
        css_class: "",
        style: {
          ...DEFAULT_FRAME_STYLE,
          ...style,
          colors: Array.isArray(style.colors) && style.colors.length ? [...style.colors] : [DEFAULT_FRAME_STYLE.colors[0]],
        },
      }));
      message.success("已生成样式参数，可继续微调后保存");
    } catch (error) {
      message.error(error instanceof Error && error.message ? error.message : "AI 生成失败");
    } finally {
      setAiStyleLoading(false);
    }
  };

  const aiGenerateFrameImage = async () => {
    if (!accountId) return;
    if (!frameDraft.name.trim()) {
      message.warning("请先填写头像框名称");
      return;
    }
    setAiImageLoading(true);
    try {
      const result = await generateWechatMiniFrameImage(accountId, {
        name: frameDraft.name.trim(),
        hint: frameStyleHint.trim(),
      });
      if (!result.image_url) {
        message.error("AI 未返回有效头像框图片，请重试");
        return;
      }
      setFrameDraft((prev) => ({
        ...prev,
        kind: "image",
        image_url: result.image_url,
      }));
      setFrameImageGeometry(result.geometry || null);
      message.success("AI 头像框图片已生成，确认后点击保存");
    } catch (error) {
      message.error(error instanceof Error && error.message ? error.message : "AI 生成图片框失败");
    } finally {
      setAiImageLoading(false);
    }
  };

  const medalTable = (
    <Table
      rowKey="id"
      loading={loading}
      dataSource={medals}
      pagination={false}
      locale={{ emptyText: <Empty description="还没有勋章，点击右上角新增" /> }}
      columns={[
        {
          title: "勋章",
          dataIndex: "name",
          render: (_: string, row) => (
            <Space size={10}>
              {row.image_url ? (
                <img
                  src={row.image_url}
                  alt={row.name}
                  style={{ width: 36, height: 36, objectFit: "contain" }}
                />
              ) : (
                <span
                  style={{
                    display: "inline-flex",
                    width: 34,
                    height: 34,
                    borderRadius: "50%",
                    alignItems: "center",
                    justifyContent: "center",
                    background: `${row.color}22`,
                    color: row.color,
                    fontWeight: 600,
                  }}
                >
                  {row.name.slice(0, 1)}
                </span>
              )}
              <Space direction="vertical" size={0}>
                <Space size={6}>
                  <Text strong>{row.name}</Text>
                  {!row.enabled && <Tag>已停用</Tag>}
                </Space>
                <Text type="secondary" style={{ fontSize: 12 }}>
                  {row.description || "—"}
                </Text>
              </Space>
            </Space>
          ),
        },
        { title: "标识", dataIndex: "code", width: 140 },
        {
          title: "解锁规则",
          dataIndex: "rule_type",
          width: 240,
          render: (value: WechatMiniMedalRuleType, row) => (
            <Space size={6}>
              <Tag color="blue">{ruleLabel(value)}</Tag>
              {value !== "manual" && <Text>{row.rule_value}</Text>}
            </Space>
          ),
        },
        {
          title: "已获得",
          dataIndex: "granted_count",
          width: 100,
          render: (value: number) => `${value} 人`,
        },
        { title: "排序", dataIndex: "sort_order", width: 80 },
        {
          title: "操作",
          width: 230,
          render: (_: unknown, row) => (
            <Space size={4}>
              <Button
                size="small"
                icon={<GiftOutlined />}
                onClick={() => openGrant(row)}
              >
                授予
              </Button>
              <Button size="small" icon={<EditOutlined />} onClick={() => openEditMedal(row)}>
                编辑
              </Button>
              <Button
                size="small"
                danger
                icon={<DeleteOutlined />}
                onClick={() => removeMedal(row)}
              />
            </Space>
          ),
        },
      ]}
    />
  );

  const frameTable = (
    <Table
      rowKey="id"
      loading={loading}
      dataSource={frames}
      pagination={false}
      locale={{ emptyText: <Empty description="还没有头像框，点击右上角新增" /> }}
      columns={[
        {
          title: "预览",
          dataIndex: "name",
          width: 90,
          render: (_: string, row) => <FramePreview frame={row} />,
        },
        {
          title: "名称",
          dataIndex: "name",
          render: (name: string, row) => (
            <Space size={6}>
              <Text strong>{name}</Text>
              {!row.enabled && <Tag>已停用</Tag>}
              <Tag color={row.kind === "css" ? (row.style ? "blue" : "default") : "purple"}>
                {row.kind === "css" ? (row.style ? "参数样式" : "内置样式") : "上传图片"}
              </Tag>
            </Space>
          ),
        },
        { title: "标识", dataIndex: "code", width: 140 },
        {
          title: "解锁方式",
          dataIndex: "unlock_type",
          width: 220,
          render: (value: WechatMiniFrameUnlockType, row) => {
            if (value === "points") return <Tag color="gold">{row.price_points} 积分</Tag>;
            if (value === "medal") return <Tag color="green">勋章「{row.unlock_medal_name}」</Tag>;
            return <Tag>免费</Tag>;
          },
        },
        {
          title: "已拥有",
          dataIndex: "owned_count",
          width: 100,
          render: (value: number) => `${value} 人`,
        },
        { title: "排序", dataIndex: "sort_order", width: 80 },
        {
          title: "操作",
          width: 170,
          render: (_: unknown, row) => (
            <Space size={4}>
              <Button size="small" icon={<EditOutlined />} onClick={() => openEditFrame(row)}>
                编辑
              </Button>
              <Button
                size="small"
                danger
                icon={<DeleteOutlined />}
                onClick={() => removeFrame(row)}
              />
            </Space>
          ),
        },
      ]}
    />
  );

  return (
    <Space direction="vertical" size={16} style={{ width: "100%" }}>
      <PageHeader
        eyebrow="小程序成长"
        title="勋章与头像框"
        description="配置用户达成的勋章、头像框解锁方式与样式，支持后台手动授予"
        action={
          <Space>
            <Select
              style={{ width: 200 }}
              value={accountId}
              options={accounts.map((item) => ({ value: item.id, label: item.name }))}
              onChange={setAccountId}
              placeholder="选择小程序"
            />
            <Button icon={<ReloadOutlined />} onClick={() => void load()}>
              刷新
            </Button>
            <Button
              type="primary"
              icon={<PlusOutlined />}
              onClick={tab === "medals" ? openCreateMedal : openCreateFrame}
            >
              {tab === "medals" ? "新增勋章" : "新增头像框"}
            </Button>
          </Space>
        }
      />
      <Card>
        <Tabs
          activeKey={tab}
          onChange={setTab}
          items={[
            { key: "medals", label: `勋章（${medals.length}）`, children: medalTable },
            { key: "frames", label: `头像框（${frames.length}）`, children: frameTable },
          ]}
        />
      </Card>

      <Modal
        title={editingMedal ? "编辑勋章" : "新增勋章"}
        open={medalModal}
        onCancel={() => setMedalModal(false)}
        onOk={() => void submitMedal()}
        confirmLoading={saving}
        okText="保存"
        cancelText="取消"
        destroyOnHidden
      >
        <Space direction="vertical" size={12} style={{ width: "100%" }}>
          <div>
            <Text type="secondary">勋章名称</Text>
            <Input
              value={medalDraft.name}
              maxLength={32}
              onChange={(event) => patchMedal("name", event.target.value)}
              placeholder="例如：签到新星"
            />
          </div>
          <div>
            <Text type="secondary">标识（留空自动生成）</Text>
            <Input
              value={medalDraft.code}
              onChange={(event) => patchMedal("code", event.target.value)}
              placeholder="仅小写字母、数字、下划线与连字符"
              disabled={Boolean(editingMedal)}
            />
          </div>
          <div>
            <Text type="secondary">描述</Text>
            <Input.TextArea
              value={medalDraft.description}
              maxLength={128}
              rows={2}
              onChange={(event) => patchMedal("description", event.target.value)}
            />
          </div>
          <div>
            <Text type="secondary">勋章图片（可选，PNG/WebP，最长边≤512，≤2MB）</Text>
            <Space size={12} align="center">
              <Upload {...styleUpload((url) => patchMedal("image_url", url), "勋章")}>
                <Button icon={<UploadOutlined />} loading={uploading}>
                  上传图片
                </Button>
              </Upload>
              {medalDraft.image_url && (
                <img
                  src={medalDraft.image_url}
                  alt="勋章"
                  style={{ width: 48, height: 48, objectFit: "contain" }}
                />
              )}
              {medalDraft.image_url && (
                <Button size="small" onClick={() => patchMedal("image_url", "")}>
                  移除
                </Button>
              )}
            </Space>
            <Text type="secondary" style={{ fontSize: 12 }}>
              上传后勋章墙展示整枚图片，留空则使用图标 + 主题色
            </Text>
          </div>
          <Space size={12} style={{ width: "100%" }}>
            <div style={{ flex: 1 }}>
              <Text type="secondary">图标</Text>
              <Select
                style={{ width: "100%" }}
                value={medalDraft.icon}
                options={ICON_OPTIONS}
                onChange={(value) => patchMedal("icon", value)}
              />
            </div>
            <div style={{ flex: 1 }}>
              <Text type="secondary">主题色</Text>
              <div style={{ display: "flex", gap: 8 }}>
                <Input
                  type="color"
                  style={{ width: 48, padding: 2 }}
                  value={medalDraft.color}
                  onChange={(event) => patchMedal("color", event.target.value)}
                />
                <Input
                  value={medalDraft.color}
                  onChange={(event) => patchMedal("color", event.target.value)}
                />
              </div>
            </div>
          </Space>
          <div>
            <Text type="secondary">解锁规则</Text>
            <Select
              style={{ width: "100%" }}
              value={medalDraft.rule_type}
              options={RULE_OPTIONS.map((item) => ({ value: item.value, label: item.label }))}
              onChange={(value) => patchMedal("rule_type", value)}
            />
            <Text type="secondary" style={{ fontSize: 12 }}>
              {RULE_OPTIONS.find((item) => item.value === medalDraft.rule_type)?.hint}
            </Text>
          </div>
          {medalDraft.rule_type !== "manual" && (
            <div>
              <Text type="secondary">达成阈值</Text>
              <InputNumber
                style={{ width: "100%" }}
                min={0}
                value={medalDraft.rule_value}
                onChange={(value) => patchMedal("rule_value", Number(value || 0))}
              />
            </div>
          )}
          <Space size={24}>
            <Space size={8}>
              <Text type="secondary">启用</Text>
              <Switch
                checked={medalDraft.enabled}
                onChange={(value) => patchMedal("enabled", value)}
              />
            </Space>
            <Space size={8}>
              <Text type="secondary">排序</Text>
              <InputNumber
                min={0}
                value={medalDraft.sort_order}
                onChange={(value) => patchMedal("sort_order", Number(value || 0))}
              />
            </Space>
          </Space>
        </Space>
      </Modal>

      <Modal
        title="手动授予勋章"
        open={Boolean(grantTarget)}
        onCancel={() => setGrantTarget(null)}
        onOk={() => void submitGrant()}
        confirmLoading={saving}
        okText="授予"
        cancelText="取消"
        destroyOnHidden
      >
        <Space direction="vertical" size={12} style={{ width: "100%" }}>
          <Text>
            勋章：<Text strong>{grantTarget?.name}</Text>
          </Text>
          <div>
            <Text type="secondary">选择用户（按昵称或 UID 搜索）</Text>
            <Select
              style={{ width: "100%" }}
              showSearch
              filterOption={false}
              loading={userLoading}
              value={grantUserId}
              onSearch={searchUsers}
              onChange={(value) => setGrantUserId(value)}
              placeholder="输入昵称或 UID 搜索"
              notFoundContent={userLoading ? "搜索中…" : "没有匹配的用户"}
              options={userOptions.map((item) => ({
                value: item.id,
                label: `${item.nickname || item.uid || `用户 ${item.id}`}${
                  item.uid ? `（${item.uid}）` : ""
                }`,
              }))}
            />
          </div>
        </Space>
      </Modal>

      <Modal
        title={editingFrame ? "编辑头像框" : "新增头像框"}
        open={frameModal}
        onCancel={() => setFrameModal(false)}
        onOk={() => void submitFrame()}
        confirmLoading={saving}
        okText="保存"
        cancelText="取消"
        destroyOnHidden
        width={560}
      >
        <Space direction="vertical" size={12} style={{ width: "100%" }}>
          <div
            style={{
              display: "flex",
              alignItems: "center",
              gap: 20,
              padding: "14px 16px",
              borderRadius: 12,
              border: "1px solid rgba(148, 163, 184, 0.25)",
              background: "radial-gradient(circle at 50% 40%, #1c2433 0%, #10151f 100%)",
            }}
          >
            <div style={{ width: 240, height: 240, display: "flex", alignItems: "center", justifyContent: "center", flexShrink: 0 }}>
              <FrameVisualPreview
                kind={frameDraft.kind}
                cssClass={frameDraft.css_class}
                imageUrl={frameDraft.image_url}
                style={frameDraft.style}
                geometry={frameImageGeometry}
                size={120}
                animate
              />
            </div>
            <div style={{ flex: 1, minWidth: 0, color: "#cbd5e1" }}>
              <Text strong style={{ color: "#e2e8f0" }}>实时预览</Text>
              <div style={{ marginTop: 6, fontSize: 12, lineHeight: 1.8, color: "#9aa4b8" }}>
                <div>
                  样式：{frameDraft.kind === "image"
                    ? "上传图片"
                    : frameDraft.style
                      ? frameDraft.style.mode === "gradient"
                        ? "参数样式 · 渐变环"
                        : "参数样式 · 纯色环"
                      : "内置 class"}
                </div>
                {frameDraft.kind === "css" && frameDraft.style ? (
                  <>
                    <div>
                      环宽 {frameDraft.style.width}rpx · 光晕 {frameDraft.style.glow ? `${frameDraft.style.glow_blur}rpx` : "无"}
                    </div>
                    <div>
                      动画：{frameDraft.style.anim && frameDraft.style.anim !== "none"
                        ? `${({ spin: "旋转", pulse: "呼吸", spin_pulse: "旋转+呼吸" } as Record<string, string>)[frameDraft.style.anim] || frameDraft.style.anim} / ${frameDraft.style.anim_speed}s`
                        : "无"}
                      {frameDraft.style.emblem ? ` · 图标「${frameDraft.style.emblem}」` : ""}
                    </div>
                  </>
                ) : null}
                <div style={{ marginTop: 4, opacity: 0.85 }}>修改下方参数会实时反映到预览（含动效与图标位置）。</div>
              </div>
            </div>
          </div>
          <div>
            <Text type="secondary">头像框名称</Text>
            <Input
              value={frameDraft.name}
              maxLength={32}
              onChange={(event) => patchFrame("name", event.target.value)}
              placeholder="例如：鎏金"
            />
          </div>
          <div>
            <Text type="secondary">标识（留空自动生成）</Text>
            <Input
              value={frameDraft.code}
              onChange={(event) => patchFrame("code", event.target.value)}
              disabled={Boolean(editingFrame)}
            />
          </div>
          <div>
            <Text type="secondary">样式来源</Text>
            <Select
              style={{ width: "100%" }}
              value={frameDraft.kind}
              options={[
                { value: "css", label: "CSS 样式（无需图片）" },
                { value: "image", label: "上传图片" },
              ]}
              onChange={(value: WechatMiniFrameKind) => patchFrame("kind", value)}
            />
          </div>
          {frameDraft.kind === "css" ? (
            <div>
              <Text type="secondary">样式方式</Text>
              <Segmented
                block
                style={{ marginTop: 6 }}
                value={frameDraft.style ? "params" : "preset"}
                onChange={(value) =>
                  patchFrame(
                    "style",
                    value === "params"
                      ? { ...DEFAULT_FRAME_STYLE, colors: [...DEFAULT_FRAME_STYLE.colors] }
                      : null
                  )
                }
                options={[
                  { label: "内置 class", value: "preset" },
                  { label: "参数样式（颜色/渐变/光晕）", value: "params" },
                ]}
              />
              {frameDraft.style ? (
                <div style={{ marginTop: 10 }}>
                  <Space wrap size={8} style={{ marginBottom: 8 }}>
                    <Button
                      size="small"
                      icon={<ThunderboltOutlined />}
                      loading={aiStyleLoading}
                      onClick={() => void aiGenerateFrameStyle()}
                    >
                      AI 生成参数
                    </Button>
                    <Input
                      size="small"
                      value={frameStyleHint}
                      onChange={(event) => setFrameStyleHint(event.target.value)}
                      placeholder="AI 描述（可选，如 鎏金流光 / 赛博霓虹）"
                      style={{ width: 240 }}
                    />
                  </Space>
                  <Space direction="vertical" size={10} style={{ width: "100%" }}>
                    <Space size={8} align="center">
                      <Text type="secondary">样式类型</Text>
                      <Segmented
                        value={frameDraft.style.mode}
                        onChange={(value) => patchFrameStyle({ mode: value as "solid" | "gradient" })}
                        options={[
                          { label: "纯色环", value: "solid" },
                          { label: "渐变环", value: "gradient" },
                        ]}
                      />
                    </Space>
                    <Space wrap size={8} align="center">
                      <Text type="secondary">主色</Text>
                      <input
                        type="color"
                        value={HEX_COLOR_RE.test(frameDraft.style.colors[0] || "") ? frameDraft.style.colors[0] : "#f6b23f"}
                        onChange={(event) => patchFrameStyleColor(0, event.target.value)}
                        style={{ width: 34, height: 28, padding: 0, border: "none", background: "none" }}
                      />
                      <Input
                        size="small"
                        value={frameDraft.style.colors[0] || ""}
                        onChange={(event) => patchFrameStyleColor(0, event.target.value)}
                        placeholder="#f6b23f"
                        maxLength={7}
                        style={{ width: 96 }}
                      />
                      {frameDraft.style.mode === "gradient" && (
                        <>
                          <Text type="secondary">第二色</Text>
                          <input
                            type="color"
                            value={HEX_COLOR_RE.test(frameDraft.style.colors[1] || "") ? frameDraft.style.colors[1] : "#fff1c1"}
                            onChange={(event) => patchFrameStyleColor(1, event.target.value)}
                            style={{ width: 34, height: 28, padding: 0, border: "none", background: "none" }}
                          />
                          <Input
                            size="small"
                            value={frameDraft.style.colors[1] || ""}
                            onChange={(event) => patchFrameStyleColor(1, event.target.value)}
                            placeholder="#fff1c1"
                            maxLength={7}
                            style={{ width: 96 }}
                          />
                        </>
                      )}
                    </Space>
                    <Space wrap size={8} align="center">
                      {frameDraft.style.mode === "gradient" && (
                        <>
                          <Text type="secondary">角度</Text>
                          <InputNumber
                            size="small"
                            min={0}
                            max={360}
                            value={frameDraft.style.angle}
                            onChange={(value) => patchFrameStyle({ angle: Number(value ?? 135) })}
                            style={{ width: 84 }}
                          />
                        </>
                      )}
                      <Text type="secondary">环宽(rpx)</Text>
                      <InputNumber
                        size="small"
                        min={2}
                        max={20}
                        value={frameDraft.style.width}
                        onChange={(value) => patchFrameStyle({ width: Number(value ?? 6) })}
                        style={{ width: 84 }}
                      />
                      {frameDraft.style.mode === "solid" && (
                        <>
                          <Text type="secondary">虚线</Text>
                          <Switch
                            size="small"
                            checked={Boolean(frameDraft.style.dashed)}
                            onChange={(checked) => patchFrameStyle({ dashed: checked })}
                          />
                        </>
                      )}
                    </Space>
                    <Space wrap size={8} align="center">
                      <Text type="secondary">光晕色</Text>
                      <input
                        type="color"
                        value={HEX_COLOR_RE.test(frameDraft.style.glow || "") ? frameDraft.style.glow : "#f6b23f"}
                        onChange={(event) => patchFrameStyle({ glow: event.target.value })}
                        style={{ width: 34, height: 28, padding: 0, border: "none", background: "none" }}
                      />
                      <Input
                        size="small"
                        value={frameDraft.style.glow || ""}
                        onChange={(event) => patchFrameStyle({ glow: event.target.value })}
                        placeholder="留空=无光晕"
                        maxLength={7}
                        style={{ width: 110 }}
                      />
                      <Text type="secondary">模糊(rpx)</Text>
                      <InputNumber
                        size="small"
                        min={0}
                        max={80}
                        value={frameDraft.style.glow_blur}
                        onChange={(value) => patchFrameStyle({ glow_blur: Number(value ?? 24) })}
                        style={{ width: 84 }}
                      />
                      <Text type="secondary">透明度(%)</Text>
                      <InputNumber
                        size="small"
                        min={0}
                        max={100}
                        value={frameDraft.style.glow_alpha}
                        onChange={(value) => patchFrameStyle({ glow_alpha: Number(value ?? 55) })}
                        style={{ width: 84 }}
                      />
                    </Space>
                    <Space wrap size={8} align="center">
                      <Text type="secondary">动画</Text>
                      <Segmented
                        size="small"
                        value={frameDraft.style.anim || "none"}
                        onChange={(value) => patchFrameStyle({ anim: value as WechatMiniFrameStyle["anim"] })}
                        options={[
                          { label: "无", value: "none" },
                          { label: "旋转", value: "spin" },
                          { label: "呼吸", value: "pulse" },
                          { label: "旋转+呼吸", value: "spin_pulse" },
                        ]}
                      />
                      <Text type="secondary">周期(s)</Text>
                      <InputNumber
                        size="small"
                        min={1}
                        max={20}
                        value={frameDraft.style.anim_speed}
                        onChange={(value) => patchFrameStyle({ anim_speed: Number(value ?? 6) })}
                        style={{ width: 80 }}
                      />
                    </Space>
                    <Space wrap size={8} align="center">
                      <Text type="secondary">图标/文字</Text>
                      <Input
                        size="small"
                        value={frameDraft.style.emblem || ""}
                        onChange={(event) => patchFrameStyle({ emblem: event.target.value })}
                        placeholder="emoji 或单字，如 ✦ / ❀ / 墨"
                        maxLength={12}
                        style={{ width: 160 }}
                      />
                      <Text type="secondary">位置</Text>
                      <Select
                        size="small"
                        style={{ width: 110 }}
                        value={frameDraft.style.emblem_pos || "bottom-right"}
                        options={EMBLEM_POSITION_OPTIONS}
                        onChange={(value) => patchFrameStyle({ emblem_pos: String(value || "bottom-right") })}
                      />
                      <Text type="secondary">大小(rpx)</Text>
                      <InputNumber
                        size="small"
                        min={20}
                        max={60}
                        value={frameDraft.style.emblem_size}
                        onChange={(value) => patchFrameStyle({ emblem_size: Number(value ?? 36) })}
                        style={{ width: 80 }}
                      />
                    </Space>
                    <Space wrap size={8} align="center">
                      <Text type="secondary">图标颜色</Text>
                      <input
                        type="color"
                        value={HEX_COLOR_RE.test(frameDraft.style.emblem_color || "") ? frameDraft.style.emblem_color : "#ffffff"}
                        onChange={(event) => patchFrameStyle({ emblem_color: event.target.value })}
                        style={{ width: 34, height: 28, padding: 0, border: "none", background: "none" }}
                      />
                      <Input
                        size="small"
                        value={frameDraft.style.emblem_color || ""}
                        onChange={(event) => patchFrameStyle({ emblem_color: event.target.value })}
                        placeholder="#ffffff"
                        maxLength={7}
                        style={{ width: 100 }}
                      />
                      <Text type="secondary">图标底色</Text>
                      <input
                        type="color"
                        value={HEX_COLOR_RE.test(frameDraft.style.emblem_bg || "") ? frameDraft.style.emblem_bg : "#1878f3"}
                        onChange={(event) => patchFrameStyle({ emblem_bg: event.target.value })}
                        style={{ width: 34, height: 28, padding: 0, border: "none", background: "none" }}
                      />
                      <Input
                        size="small"
                        value={frameDraft.style.emblem_bg || ""}
                        onChange={(event) => patchFrameStyle({ emblem_bg: event.target.value })}
                        placeholder="留空=无底色"
                        maxLength={7}
                        style={{ width: 110 }}
                      />
                    </Space>
                    <Text type="secondary" style={{ fontSize: 12 }}>
                      参数样式由小程序内联样式渲染，只生成颜色、渐变、光晕与徽章文字，不能画出具象图案；需要「上方飞龙、下方海水」这类图案请把样式来源切到「上传图片」使用 AI 生成图片框。用户端需 3.0.5+ 支持参数样式。
                    </Text>
                  </Space>
                </div>
              ) : (
                <div style={{ marginTop: 8 }}>
                  <Text type="secondary">内置样式</Text>
                  <AutoComplete
                    style={{ width: "100%" }}
                    value={frameDraft.css_class}
                    options={CSS_PRESET.map((item) => ({ value: item.value }))}
                    onChange={(value) => patchFrame("css_class", value)}
                    placeholder="frame-xxx"
                  />
                  <Text type="secondary" style={{ fontSize: 12 }}>
                    可填任意 frame-* 类名，需在小程序 wxss 中已存在，随版本发布生效
                  </Text>
                </div>
              )}
            </div>
          ) : (
            <div>
              <Text type="secondary">头像框图片（正方形透明 PNG，中心圆形镂空）</Text>
              <div style={{ marginTop: 8, marginBottom: 8 }}>
                <Space wrap size={8}>
                  <Button
                    size="small"
                    icon={<ThunderboltOutlined />}
                    loading={aiImageLoading}
                    onClick={() => void aiGenerateFrameImage()}
                  >
                    AI 生成图片框
                  </Button>
                  <Input
                    size="small"
                    value={frameStyleHint}
                    onChange={(event) => setFrameStyleHint(event.target.value)}
                    placeholder="描述画面（如：上方是飞龙 下方是海水）"
                    style={{ width: 300 }}
                  />
                </Space>
                <Text type="secondary" style={{ fontSize: 12, display: "block", marginTop: 6 }}>
                  用图片模型按名称/描述生成图案（约 10-40 秒），自动抠掉背景并识别中间透明圆，生成后可直接保存或改用下方手动上传。
                </Text>
              </div>
              <Space size={12} align="center">
                <Upload
                  {...styleUpload((url) => {
                    patchFrame("image_url", url);
                    setFrameImageGeometry(null);
                  }, "头像框")}
                >
                  <Button icon={<UploadOutlined />} loading={uploading}>
                    上传图片
                  </Button>
                </Upload>
                {frameDraft.image_url && (
                  <img
                    src={frameDraft.image_url}
                    alt="头像框"
                    style={{ width: 48, height: 48, objectFit: "contain" }}
                  />
                )}
              </Space>
            </div>
          )}
          <div>
            <Text type="secondary">解锁方式</Text>
            <Select
              style={{ width: "100%" }}
              value={frameDraft.unlock_type}
              options={UNLOCK_OPTIONS}
              onChange={(value: WechatMiniFrameUnlockType) => patchFrame("unlock_type", value)}
            />
          </div>
          {frameDraft.unlock_type === "points" && (
            <div>
              <Text type="secondary">所需积分</Text>
              <InputNumber
                style={{ width: "100%" }}
                min={0}
                value={frameDraft.price_points}
                onChange={(value) => patchFrame("price_points", Number(value || 0))}
              />
            </div>
          )}
          {frameDraft.unlock_type === "medal" && (
            <div>
              <Text type="secondary">解锁所需勋章</Text>
              <Select
                style={{ width: "100%" }}
                value={frameDraft.unlock_medal_id || undefined}
                options={enabledMedals.map((item) => ({ value: item.id, label: item.name }))}
                onChange={(value) => patchFrame("unlock_medal_id", value)}
                placeholder="请选择勋章"
              />
            </div>
          )}
          <Space size={24}>
            <Space size={8}>
              <Text type="secondary">启用</Text>
              <Switch
                checked={frameDraft.enabled}
                onChange={(value) => patchFrame("enabled", value)}
              />
            </Space>
            <Space size={8}>
              <Text type="secondary">排序</Text>
              <InputNumber
                min={0}
                value={frameDraft.sort_order}
                onChange={(value) => patchFrame("sort_order", Number(value || 0))}
              />
            </Space>
          </Space>
        </Space>
      </Modal>
    </Space>
  );
}
