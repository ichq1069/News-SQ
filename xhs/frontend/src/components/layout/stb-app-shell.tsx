import {
  AppstoreOutlined,
  BookOutlined,
  CloudUploadOutlined,
  DashboardOutlined,
  DatabaseOutlined,
  ExportOutlined,
  FileTextOutlined,
  ImportOutlined,
  LinkOutlined,
  LogoutOutlined,
  MenuFoldOutlined,
  MenuUnfoldOutlined,
  BulbOutlined,
  FileImageOutlined,
  PictureOutlined,
  QrcodeOutlined,
  RobotOutlined,
  SafetyOutlined,
  SettingOutlined,
  UserOutlined,
  TeamOutlined,
} from "@ant-design/icons";
import { Avatar, Button, Layout, Menu, Space, Typography } from "antd";
import type { MenuProps } from "antd";
import { useState } from "react";
import { Outlet, useLocation, useNavigate } from "react-router-dom";

import { useAuth } from "../../hooks/use-auth";

const { Sider, Content } = Layout;
const { Text } = Typography;

const LEGACY_URL = "/stb/site";

const mainNavItems: MenuProps["items"] = [
  { key: "/stb", icon: <AppstoreOutlined />, label: "总览与相册" },
  { key: "/stb/upload", icon: <CloudUploadOutlined />, label: "上传中心" },
  { key: "/stb/images", icon: <PictureOutlined />, label: "图片管理" },
  { key: "/stb/gallery", icon: <FileImageOutlined />, label: "图片广场" },
  { key: "/stb/albums", icon: <AppstoreOutlined />, label: "相册管理" },
  {
    key: "grp-stb-ext",
    label: "运营与扩展",
    children: [
      { key: "/stb/dashboard", icon: <DashboardOutlined />, label: "运营概览" },
      { key: "/stb/feed", icon: <BulbOutlined />, label: "我的动态" },
      { key: "/stb/invite", icon: <SafetyOutlined />, label: "邀请码" },
      { key: "/stb/links", icon: <LinkOutlined />, label: "链接库" },
      { key: "/stb/xhsimport", icon: <ImportOutlined />, label: "小红书导入" },
      { key: "/stb/agents", icon: <RobotOutlined />, label: "智能体与模型" },
      { key: "/stb/minichannels", icon: <QrcodeOutlined />, label: "渠道码" },
      { key: "legacy", icon: <ExportOutlined />, label: "STB 公开站" },
    ],
  },
  {
    key: "grp-stb-sys",
    label: "系统与文档",
    children: [
      { key: "/stb/docs", icon: <BookOutlined />, label: "API 文档" },
      { key: "/stb/users", icon: <TeamOutlined />, label: "用户" },
      { key: "/stb/storage", icon: <DatabaseOutlined />, label: "存储与 CDN" },
      { key: "/stb/config", icon: <SettingOutlined />, label: "站点配置" },
      { key: "/stb/settings", icon: <UserOutlined />, label: "账号设置" },
      { key: "/stb/logs", icon: <FileTextOutlined />, label: "上传日志" },
    ],
  },
];

const footerNavItems: MenuProps["items"] = [
  { key: "/platform-select", icon: <UserOutlined />, label: "返回工作台" },
];

export function StbAppShell() {
  const auth = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [collapsed, setCollapsed] = useState(false);

  const handleMainClick: MenuProps["onClick"] = ({ key }) => {
    if (key === "legacy") {
      window.open(LEGACY_URL, "_blank", "noopener,noreferrer");
      return;
    }
    navigate(key);
  };
  const handleFooterClick: MenuProps["onClick"] = ({ key }) => navigate(key);

  const selectedKeys = [location.pathname === "/stb/" ? "/stb" : location.pathname];
  const siderWidth = collapsed ? 64 : 220;

  return (
    <Layout style={{ minHeight: "100vh" }}>
      <Sider
        collapsed={collapsed}
        width={220}
        collapsedWidth={64}
        theme="dark"
        trigger={null}
        style={{
          height: "100vh",
          position: "fixed",
          left: 0,
          top: 0,
          bottom: 0,
          borderRight: "1px solid #303030",
          overflow: "hidden",
        }}
      >
        <div style={{ display: "flex", flexDirection: "column", height: "100%" }}>
          <div
            style={{
              padding: collapsed ? "14px 0" : "14px 16px",
              display: "flex",
              alignItems: "center",
              justifyContent: collapsed ? "center" : "space-between",
              borderBottom: "1px solid #303030",
              flexShrink: 0,
              cursor: "pointer",
            }}
            onClick={() => navigate("/platform-select")}
          >
            <Space align="center" size={collapsed ? 0 : 8}>
              <div
                style={{
                  width: 28,
                  height: 28,
                  borderRadius: 6,
                  background: "#0ea5e9",
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                  fontWeight: 800,
                  color: "#fff",
                  fontSize: 14,
                  flexShrink: 0,
                }}
              >
                S
              </div>
              {!collapsed && (
                <span style={{ fontWeight: 600, fontSize: 14, color: "rgba(255,255,255,.85)" }}>
                  STB 图床模块
                </span>
              )}
            </Space>
            {!collapsed && (
              <Button
                type="text"
                size="small"
                icon={<MenuFoldOutlined />}
                onClick={(e) => {
                  e.stopPropagation();
                  setCollapsed(true);
                }}
                style={{ color: "rgba(255,255,255,.35)" }}
              />
            )}
          </div>
          {collapsed && (
            <div
              style={{
                textAlign: "center",
                padding: "6px 0",
                borderBottom: "1px solid #262626",
                flexShrink: 0,
              }}
            >
              <Button
                type="text"
                size="small"
                icon={<MenuUnfoldOutlined />}
                onClick={() => setCollapsed(false)}
                style={{ color: "rgba(255,255,255,.35)" }}
              />
            </div>
          )}

          <div style={{ flex: 1, overflowY: "auto", overflowX: "hidden" }}>
            <Menu
              theme="dark"
              mode="inline"
              selectedKeys={selectedKeys}
              onClick={handleMainClick}
              items={mainNavItems}
              defaultOpenKeys={["grp-stb-ext", "grp-stb-sys"]}
              style={{ borderRight: 0 }}
            />
          </div>

          <div style={{ flexShrink: 0, borderTop: "1px solid #303030" }}>
            <Menu
              theme="dark"
              mode="inline"
              selectedKeys={selectedKeys}
              onClick={handleFooterClick}
              items={footerNavItems}
              style={{ borderRight: 0 }}
            />
            <div
              style={{
                padding: collapsed ? "8px 0" : "8px 16px",
                borderTop: "1px solid #262626",
                display: "flex",
                alignItems: "center",
                gap: 8,
                justifyContent: collapsed ? "center" : "flex-start",
              }}
            >
              <Avatar
                size={22}
                icon={<UserOutlined />}
                style={{ background: "#0ea5e9", flexShrink: 0, fontSize: 11 }}
              >
                {(auth.user?.username ?? "U")[0].toUpperCase()}
              </Avatar>
              {!collapsed && (
                <>
                  <Text
                    type="secondary"
                    ellipsis
                    style={{ fontSize: 12, flex: 1, lineHeight: "22px" }}
                  >
                    {auth.user?.username ?? "用户"}
                  </Text>
                  <Button
                    type="text"
                    icon={<LogoutOutlined />}
                    onClick={() => void auth.logout()}
                    size="small"
                    style={{ color: "rgba(255,255,255,.35)", flexShrink: 0 }}
                  />
                </>
              )}
            </div>
          </div>
        </div>
      </Sider>

      <Layout style={{ marginLeft: siderWidth, transition: "margin-left 0.2s" }}>
        <Content style={{ padding: 24, minHeight: "100vh", overflow: "auto" }}>
          <Outlet />
        </Content>
      </Layout>
    </Layout>
  );
}
