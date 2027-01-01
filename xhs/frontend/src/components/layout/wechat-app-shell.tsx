import { useEffect, useState } from "react";
import { Layout, Menu, Space, Tag, Typography, Button, Drawer } from "antd";
import type { MenuProps } from "antd";
import {
  ArrowLeftOutlined,
  BarChartOutlined,
  BgColorsOutlined,
  PieChartOutlined,
  CheckSquareOutlined,
  DashboardOutlined,
  DownloadOutlined,
  BellOutlined,
  IdcardOutlined,
  FileTextOutlined,
  GiftOutlined,
  InboxOutlined,
  MessageOutlined,
  MenuOutlined,
  MobileOutlined,
  PictureOutlined,
  QrcodeOutlined,
  ThunderboltOutlined,
  ReloadOutlined,
  LayoutOutlined,
  LinkOutlined,
  LineChartOutlined,
  SafetyCertificateOutlined,
  TagsOutlined,
  TeamOutlined,
  WechatOutlined,
} from "@ant-design/icons";
import { Outlet, useLocation, useNavigate } from "react-router-dom";

import { useThemeMode } from "../../app/providers";
import { useIsMobile } from "../../hooks/use-is-mobile";

const { Sider, Header, Content } = Layout;
const { Text, Title } = Typography;

const menuItems: MenuProps["items"] = [
  { key: "/wechat", icon: <DashboardOutlined />, label: "工作台" },
  { key: "/wechat/bindings", icon: <LinkOutlined />, label: "相册专属链接" },
  {
    type: "submenu",
    key: "sub-mini",
    icon: <MobileOutlined />,
    label: "小程序",
    children: [
      { key: "/wechat/miniprogram", icon: <MobileOutlined />, label: "小程序总览" },
      { key: "/wechat/mini-pages", icon: <LayoutOutlined />, label: "小程序装修" },
      { key: "/wechat/mini-style", icon: <GiftOutlined />, label: "勋章与头像框" },
      { key: "/wechat/mini-profile", icon: <IdcardOutlined />, label: "资料字段" },
      { key: "/wechat/mini-ui", icon: <BgColorsOutlined />, label: "界面配置" },
      { key: "/wechat/pickup", icon: <InboxOutlined />, label: "在线取件" },
      { key: "/wechat/mini-notices", icon: <BellOutlined />, label: "站内通知" },
      { key: "/wechat/broken-images", icon: <PictureOutlined />, label: "失效图片" },
    ],
  },
  {
    type: "submenu",
    key: "sub-growth",
    icon: <ThunderboltOutlined />,
    label: "增长运营",
    children: [
      { key: "/wechat/mini-growth", icon: <TeamOutlined />, label: "用户组与积分" },
      { key: "/wechat/leaderboard", icon: <BarChartOutlined />, label: "用户排行榜" },
      { key: "/wechat/mini-segments", icon: <PieChartOutlined />, label: "用户分群运营" },
      { key: "/wechat/mini-ops", icon: <ThunderboltOutlined />, label: "自动运营" },
      { key: "/wechat/mini-activities", icon: <GiftOutlined />, label: "活动管理" },
      { key: "/wechat/mini-tasks", icon: <CheckSquareOutlined />, label: "任务策略" },
    ],
  },
  {
    type: "submenu",
    key: "sub-mp",
    icon: <WechatOutlined />,
    label: "公众号",
    children: [
      { key: "/wechat/accounts", icon: <SafetyCertificateOutlined />, label: "账号绑定" },
      { key: "/wechat/qrcodes", icon: <QrcodeOutlined />, label: "渠道二维码" },
      { key: "/wechat/drafts", icon: <FileTextOutlined />, label: "公众号草稿" },
      { key: "/wechat/title-ab", icon: <FileTextOutlined />, label: "标题 A/B 实验" },
      { key: "/wechat/gallery", icon: <PictureOutlined />, label: "公众号图库" },
      { key: "/wechat/keywords", icon: <TagsOutlined />, label: "关键词回复" },
      { key: "/wechat/messages", icon: <MessageOutlined />, label: "消息中心" },
    ],
  },
  {
    type: "submenu",
    key: "sub-data",
    icon: <LineChartOutlined />,
    label: "用户与数据",
    children: [
      { key: "/wechat/users", icon: <TeamOutlined />, label: "观众档案" },
      { key: "/wechat/notifications", icon: <BellOutlined />, label: "通知中心" },
      { key: "/wechat/stats", icon: <LineChartOutlined />, label: "统一统计" },
      { key: "/wechat/daily-report", icon: <LineChartOutlined />, label: "公众号日报" },
      { key: "/wechat/downloads", icon: <DownloadOutlined />, label: "原图下载" },
    ],
  },
];

const parentKeyOf = (path: string): string | undefined => {
  for (const item of menuItems || []) {
    if (item && "children" in item && Array.isArray(item.children)) {
      const hit = item.children.some((child) => child && "key" in child && String(child.key) === path);
      if (hit) return String(item.key);
    }
  }
  return undefined;
};

const flatMenuKeys = (menuItems || []).flatMap((item) => {
  if (!item) return [];
  if ("children" in item && Array.isArray(item.children)) {
    return item.children
      .map((child) => (child && "key" in child ? String(child.key) : ""))
      .filter(Boolean);
  }
  return "key" in item ? [String(item.key)] : [];
});

const pageMeta: Record<string, { title: string; desc: string }> = {
  "/wechat": { title: "工作台", desc: "微信服务：公众号与小程序能力总览" },
  "/wechat/accounts": { title: "账号绑定", desc: "绑定服务号并配置消息回调" },
  "/wechat/miniprogram": { title: "小程序", desc: "小程序用户、相册解锁与订阅消息" },
  "/wechat/mini-pages": { title: "小程序装修", desc: "拖拽配置小程序首页，发布后实时生效" },
  "/wechat/mini-growth": { title: "用户组与积分", desc: "管理小程序用户档案、用户组、兑换码、签到与积分流水" },
  "/wechat/leaderboard": { title: "用户排行榜", desc: "按解锁、登录、积分与激励广告查看小程序用户排行" },
  "/wechat/mini-segments": { title: "用户分群运营", desc: "按新增、回流、活跃、沉默分群查看用户并定向发通知或订阅消息" },
  "/wechat/mini-ops": { title: "自动运营", desc: "按分群自动发放奖励，并把小程序按钮绑定到不同的订阅消息模板" },
  "/wechat/mini-activities": { title: "活动管理", desc: "配置限时活动（如元旦免广告查看公共相册），到点自动生效、到期自动结束" },
  "/wechat/mini-tasks": { title: "任务策略", desc: "配置每日任务奖励、连签加成与按用户组投放的自定义任务" },
  "/wechat/mini-style": { title: "勋章与头像框", desc: "配置成长勋章、头像框样式与解锁方式，支持后台手动授予" },
  "/wechat/mini-profile": { title: "资料字段", desc: "配置小程序设置页的自定义资料项并管理用户填写内容" },
  "/wechat/mini-ui": { title: "界面配置", desc: "配置小程序主题色、圆角与页面边距，发布后由小程序实时拉取" },
  "/wechat/pickup": { title: "在线取件", desc: "管理小程序在线取件内容，支持文件、链接、提取码及看视频/积分解锁" },
  "/wechat/mini-notices": { title: "站内通知", desc: "向小程序用户发送站内通知、弹窗与相册横幅" },
  "/wechat/broken-images": { title: "失效图片", desc: "后台定时检测各相册失效图片，并支持批量恢复与清理" },
  "/wechat/app-admin": { title: "APP 管理", desc: "配置 App 启动页图片，以及弹窗 / 页面 / 机制三种投放方式的应用内通知" },
  "/wechat/qrcodes": { title: "渠道二维码", desc: "按渠道生成带参二维码并统计关注来源" },
  "/wechat/bindings": { title: "相册专属链接", desc: "把公众号与 STB 相册绑定并按天发放访问链接" },
  "/wechat/drafts": { title: "公众号草稿", desc: "从平台图库与 STB 相册组织图文内容" },
  "/wechat/gallery": { title: "公众号图库", desc: "管理已上传到微信的图片素材" },
  "/wechat/keywords": { title: "关键词回复", desc: "配置粉丝消息的自动回复规则" },
  "/wechat/messages": { title: "消息中心", desc: "查看粉丝消息并发送客服回复" },
  "/wechat/notifications": { title: "通知中心", desc: "向粉丝或小程序用户发送订阅通知" },
  "/wechat/stats": { title: "统一统计", desc: "微信观众、SQ 内容与 STB 素材的统一指标与趋势" },
  "/wechat/daily-report": { title: "公众号日报", desc: "每日阅读/分享/涨粉数据、趋势与邮件日报推送" },
  "/wechat/title-ab": { title: "标题 A/B 实验", desc: "同内容不同标题的阅读对比、相对对照提升与胜出评选" },
  "/wechat/downloads": { title: "原图下载统计", desc: "按相册、图片、用户与用户组查看原图下载记录" },
  "/wechat/users": { title: "观众档案", desc: "按统一 UID 检索微信观众并进入跨端档案" },
};

export function WechatAppShell() {
  const navigate = useNavigate();
  const location = useLocation();
  const { mode, toggle } = useThemeMode();
  const isDark = mode === "dark";
  const isMobile = useIsMobile();
  const [navOpen, setNavOpen] = useState(false);
  const [openKeys, setOpenKeys] = useState<string[]>(() => {
    const parent = parentKeyOf(location.pathname);
    return parent ? [parent] : [];
  });
  useEffect(() => {
    const parent = parentKeyOf(location.pathname);
    if (parent) {
      setOpenKeys((prev) => (prev.includes(parent) ? prev : [...prev, parent]));
    }
  }, [location.pathname]);
  const active = location.pathname === "/wechat"
    ? "/wechat"
    : location.pathname.startsWith("/wechat/qrcodes")
      ? "/wechat/qrcodes"
      : location.pathname.startsWith("/wechat/drafts")
        ? "/wechat/drafts"
        : location.pathname.startsWith("/wechat/bindings")
          ? "/wechat/bindings"
          : location.pathname.startsWith("/wechat/archive")
            ? "/wechat/users"
          : flatMenuKeys.find((key) => key === location.pathname) || "/wechat";
  const meta = pageMeta[active] || pageMeta["/wechat"];

  useEffect(() => {
    let currentVersion = "";
    const checkVersion = async () => {
      try {
        const response = await fetch("/api/frontend-version", { cache: "no-store" });
        if (!response.ok) return;
        const data = (await response.json()) as { version?: string };
        const version = String(data.version || "");
        if (!version) return;
        if (!currentVersion) {
          currentVersion = version;
          return;
        }
        if (version !== currentVersion) {
          currentVersion = version;
          window.location.replace(
            window.location.pathname + "?_v=" + Date.now() + window.location.hash
          );
        }
      } catch {
        // ignore
      }
    };
    void checkVersion();
    const onVisible = () => {
      if (document.visibilityState === "visible") void checkVersion();
    };
    document.addEventListener("visibilitychange", onVisible);
    window.addEventListener("focus", checkVersion);
    const timer = window.setInterval(checkVersion, 300000);
    return () => {
      document.removeEventListener("visibilitychange", onVisible);
      window.removeEventListener("focus", checkVersion);
      window.clearInterval(timer);
    };
  }, []);

  const clearCacheAndReload = () => {
    window.location.href = "/wechat/clear-cache?t=" + Date.now();
  };


  useEffect(() => {
    setNavOpen(false);
  }, [location.pathname]);

  const siderBackground = "linear-gradient(180deg, #071b10 0%, #0d2a19 100%)";
  const brandBlock = (
    <div style={{ padding: "22px 18px 18px" }}>
      <Space size={10} align="center">
        <div
          style={{
            width: 34,
            height: 34,
            borderRadius: 10,
            display: "grid",
            placeItems: "center",
            background: "linear-gradient(135deg, #16a34a 0%, #4ade80 100%)",
            boxShadow: "0 8px 20px rgba(34,197,94,0.3)",
          }}
        >
          <WechatOutlined style={{ color: "#fff", fontSize: 18 }} />
        </div>
        <div>
          <div style={{ color: "#fff", fontWeight: 700, fontSize: 15, letterSpacing: 0.3 }}>微信服务</div>
          <div style={{ color: "rgba(255,255,255,0.45)", fontSize: 11 }}>公众号与小程序运营</div>
        </div>
      </Space>
    </div>
  );
  const navMenu = (
    <Menu
      theme="dark"
      mode="inline"
      selectedKeys={[active]}
      openKeys={openKeys}
      onOpenChange={setOpenKeys}
      onClick={({ key }) => {
        navigate(key);
        setNavOpen(false);
      }}
      items={menuItems}
      style={{ background: "transparent", borderRight: 0, padding: "0 10px" }}
    />
  );
  const backButton = (
    <Button
      block
      icon={<ArrowLeftOutlined />}
      onClick={() => {
        setNavOpen(false);
        navigate("/platform-select");
      }}
    >
      返回工作台
    </Button>
  );

  return (
    <>
      <Layout style={{ minHeight: "100vh", background: isDark ? "#0a0a0a" : "#f5f7fb" }}>
        {!isMobile && (
          <Sider
            width={224}
            theme="dark"
            style={{ background: siderBackground, borderRight: "1px solid rgba(255,255,255,0.06)" }}
          >
            {brandBlock}
            {navMenu}
            <div style={{ position: "absolute", left: 0, right: 0, bottom: 0, padding: 14 }}>
              {backButton}
            </div>
          </Sider>
        )}

        <Layout style={{ background: "transparent" }}>
          <Header
            style={{
              background: isDark ? "#141414" : "#fff",
              borderBottom: `1px solid ${isDark ? "#262626" : "#eef1f6"}`,
              padding: isMobile ? "10px 12px" : "0 28px",
              minHeight: 64,
              height: "auto",
              lineHeight: 1.4,
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              gap: 8,
            }}
          >
            {isMobile && (
              <Button
                type="text"
                aria-label="打开导航"
                icon={<MenuOutlined />}
                onClick={() => setNavOpen(true)}
                style={{ color: isDark ? "#fff" : "#17171A", flexShrink: 0 }}
              />
            )}
            <div style={{ minWidth: 0, flex: 1 }}>
              <Title
                level={4}
                style={{
                  margin: 0,
                  fontSize: isMobile ? 16 : undefined,
                  whiteSpace: "nowrap",
                  overflow: "hidden",
                  textOverflow: "ellipsis",
                }}
              >
                {meta.title}
              </Title>
              {!isMobile && <Text type="secondary" style={{ fontSize: 12 }}>{meta.desc}</Text>}
            </div>
            <Space size={isMobile ? 4 : 8} style={{ flexShrink: 0 }}>
              {isMobile ? (
                <Button
                  type="text"
                  icon={<ReloadOutlined />}
                  aria-label="清除缓存并刷新"
                  onClick={clearCacheAndReload}
                />
              ) : (
                <Button type="text" icon={<ReloadOutlined />} onClick={clearCacheAndReload}>
                  清除缓存
                </Button>
              )}
              <Button type="text" onClick={toggle}>{isDark ? "亮色" : "暗色"}</Button>
              {!isMobile && (
                <Tag color="green" style={{ borderRadius: 999, marginInlineEnd: 0 }}>微信服务</Tag>
              )}
            </Space>
          </Header>
          <Content style={{ padding: isMobile ? 12 : 24 }}>
            <Outlet />
          </Content>
        </Layout>
      </Layout>

      <Drawer
        placement="left"
        width={280}
        open={navOpen}
        onClose={() => setNavOpen(false)}
        closable={false}
        styles={{
          body: {
            padding: 0,
            background: siderBackground,
            display: "flex",
            flexDirection: "column",
            height: "100%",
          },
        }}
      >
        {brandBlock}
        <div style={{ flex: 1, overflowY: "auto", paddingBottom: 8 }}>{navMenu}</div>
        <div style={{ padding: 14, borderTop: "1px solid rgba(255,255,255,0.06)" }}>{backButton}</div>
      </Drawer>
    </>
  );
}
