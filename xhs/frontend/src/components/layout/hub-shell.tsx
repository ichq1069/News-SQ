import { Button, Layout, Menu, Space, Typography } from "antd";
import type { MenuProps } from "antd";
import { useLocation, useNavigate, Outlet } from "react-router-dom";
import {
  DatabaseOutlined,
  DeleteOutlined,
  CrownOutlined,
  FileTextOutlined,
  HomeOutlined,
  MenuFoldOutlined,
  MenuUnfoldOutlined,
  RobotOutlined,
  ScheduleOutlined,
  SettingOutlined,
} from "@ant-design/icons";
import { useState } from "react";

import { useAuth } from "../../hooks/use-auth";
import { filterNavItems } from "../../lib/menu-prefs";

const { Sider, Content, Header } = Layout;
const { Text } = Typography;

const baseNavItems: MenuProps["items"] = [
  { key: "/hub", icon: <DatabaseOutlined />, label: "统管平台" },
  { key: "/hub/tasks", icon: <ScheduleOutlined />, label: "任务中心（聚合）" },
  { key: "/hub/trash", icon: <DeleteOutlined />, label: "回收站" },
  { key: "/hub/models", icon: <RobotOutlined />, label: "模型配置" },
  { key: "/hub/logs", icon: <FileTextOutlined />, label: "操作日志" },
  { key: "/hub/settings", icon: <SettingOutlined />, label: "设置" },
];

const adminNavItem: NonNullable<MenuProps["items"]>[number] = {
  key: "/hub/admin",
  icon: <CrownOutlined />,
  label: "总管理后台",
};

export function HubShell() {
  const auth = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [collapsed, setCollapsed] = useState(false);

  const selectedKeys = [location.pathname];
  const handleMenuClick: MenuProps["onClick"] = ({ key }) => navigate(key);
  const navItems = (auth.user?.role ?? "user") === "admin" ? [...(baseNavItems ?? []), adminNavItem] : baseNavItems;

  return (
    <Layout style={{ minHeight: "100vh" }}>
      <Sider
        collapsible
        collapsed={collapsed}
        trigger={null}
        theme="dark"
        width={200}
        style={{ borderRight: "1px solid rgba(255,255,255,0.08)" }}
      >
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", padding: "16px 12px" }}>
          {!collapsed && (
            <span style={{ fontWeight: 600, fontSize: 14, color: "rgba(255,255,255,.85)" }}>社群 SQ · 统管</span>
          )}
          <Button
            type="text"
            icon={collapsed ? <MenuUnfoldOutlined /> : <MenuFoldOutlined />}
            onClick={() => setCollapsed((c) => !c)}
            style={{ color: "rgba(255,255,255,0.65)" }}
          />
        </div>
        <Menu theme="dark" mode="inline" selectedKeys={selectedKeys} onClick={handleMenuClick} items={filterNavItems(navItems, "hub")} style={{ borderRight: 0 }} />
        <div style={{ padding: 12 }}>
          <Button block icon={<HomeOutlined />} onClick={() => navigate("/platform-select")} style={{ marginBottom: 8 }}>
            平台切换
          </Button>
          <Button block danger type="text" onClick={() => void auth.logout()} style={{ color: "rgba(255,255,255,0.45)" }}>
            退出登录
          </Button>
        </div>
      </Sider>
      <Layout>
        <Header style={{ background: "transparent", padding: "0 16px", display: "flex", alignItems: "center", justifyContent: "space-between" }}>
          <Space>
            <Text strong>社群 SQ · 统管平台</Text>
          </Space>
          <Space>
            <Button size="small" onClick={() => navigate("/platforms/xhs/dashboard")}>小红书</Button>
            <Button size="small" onClick={() => navigate("/platforms/douyin/dashboard")}>抖音</Button>
          </Space>
        </Header>
        <Content style={{ padding: 16 }}>
          <Outlet />
        </Content>
      </Layout>
    </Layout>
  );
}
