import {
  AppstoreOutlined,
  BarChartOutlined,
  DownloadOutlined,
  LayoutOutlined,
  LogoutOutlined,
  MenuFoldOutlined,
  MenuUnfoldOutlined,
  ReadOutlined,
  SettingOutlined,
  UserOutlined,
} from "@ant-design/icons";
import { Avatar, Button, Layout, Menu, Space, Typography } from "antd";
import type { MenuProps } from "antd";
import { useState } from "react";
import { Outlet, useLocation, useNavigate } from "react-router-dom";

import { useAuth } from "../../hooks/use-auth";

const { Sider, Content } = Layout;
const { Text } = Typography;

const mainNavItems: MenuProps["items"] = [
  { key: "/app/manage", icon: <AppstoreOutlined />, label: "APP 管理" },
  { key: "/app/decoration", icon: <LayoutOutlined />, label: "APP 装修" },
  { key: "/app/reader", icon: <ReadOutlined />, label: "在线阅读" },
  { key: "/app/settings", icon: <SettingOutlined />, label: "APP 设置" },
  { key: "/app/stats", icon: <BarChartOutlined />, label: "APP 统计" },
  { key: "/app/download", icon: <DownloadOutlined />, label: "用户端下载" },
];

const footerNavItems: MenuProps["items"] = [
  { key: "/platform-select", icon: <UserOutlined />, label: "返回工作台" },
];

export function AppModuleShell() {
  const auth = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [collapsed, setCollapsed] = useState(false);

  const handleMenuClick: MenuProps["onClick"] = ({ key }) => navigate(key);
  const selectedKeys = [location.pathname];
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
                  background: "#4f8cff",
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                  fontWeight: 800,
                  color: "#fff",
                  fontSize: 14,
                  flexShrink: 0,
                }}
              >
                A
              </div>
              {!collapsed && (
                <span style={{ fontWeight: 600, fontSize: 14, color: "rgba(255,255,255,.85)" }}>
                  社群 SQ · APP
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
              onClick={handleMenuClick}
              items={mainNavItems}
              style={{ borderRight: 0 }}
            />
          </div>

          <div style={{ flexShrink: 0, borderTop: "1px solid #303030" }}>
            <Menu
              theme="dark"
              mode="inline"
              selectedKeys={selectedKeys}
              onClick={handleMenuClick}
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
                style={{ background: "#4f8cff", flexShrink: 0, fontSize: 11 }}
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
