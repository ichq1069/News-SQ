import { Layout, Menu, Space, Tag, Typography, Button } from "antd";
import type { MenuProps } from "antd";
import { Outlet, useLocation, useNavigate } from "react-router-dom";
import {
  ApiOutlined,
  AppstoreOutlined,
  BarChartOutlined,
  CrownOutlined,
  DatabaseOutlined,
  MoonOutlined,
  SunOutlined,
  FileTextOutlined,
  InboxOutlined,
  LogoutOutlined,
  PictureOutlined,
  SettingOutlined,
  TeamOutlined,
} from "@ant-design/icons";

import { useThemeMode } from "../../app/providers";
import { useAuth } from "../../hooks/use-auth";

const { Sider, Header, Content } = Layout;
const { Text, Title } = Typography;

const menuItems: MenuProps["items"] = [
  { key: "overview", icon: <AppstoreOutlined />, label: "运营总览" },
  { key: "users", icon: <TeamOutlined />, label: "用户管理" },
  { key: "notes", icon: <FileTextOutlined />, label: "笔记内容" },
  { key: "assets", icon: <PictureOutlined />, label: "素材管理" },
  { key: "albums", icon: <AppstoreOutlined />, label: "相册管理" },
  { key: "intermediate", icon: <InboxOutlined />, label: "中间库" },
  { key: "random-image", icon: <ApiOutlined />, label: "随机图片接口" },
  { key: "app-manage", icon: <AppstoreOutlined />, label: "APP 管理" },
  { key: "app-stats", icon: <BarChartOutlined />, label: "APP 统计" },
  { key: "logs", icon: <FileTextOutlined />, label: "日志分析" },
  { key: "settings", icon: <SettingOutlined />, label: "缩略图设置" },
];

const sectionTitles: Record<string, { title: string; desc: string }> = {
  overview: { title: "运营总览", desc: "全站用户、内容与素材的整体运行状态" },
  users: { title: "用户管理", desc: "查看账号详情、调整角色与权限" },
  notes: { title: "笔记内容", desc: "跨平台笔记检索、查看与清理" },
  assets: { title: "素材管理", desc: "集中查看并清理占用空间的媒体素材" },
  albums: { title: "相册管理", desc: "管理 STB 图床相册、游客审核与重复上传" },
  intermediate: { title: "中间库", desc: "公共分享推送暂存内容与每日自动补入记录" },
  "random-image": { title: "随机图片接口", desc: "配置对外随机图片接口、返回字段与调用 Key" },
  "app-manage": { title: "APP 管理", desc: "用户端与管理端版本发布、更新说明与强制升级" },
  "app-stats": { title: "APP 统计", desc: "双端埋点概览、趋势与事件明细" },
  logs: { title: "日志分析", desc: "查看并导出 APP 最近操作与运行日志，含崩溃记录" },
  settings: { title: "缩略图设置", desc: "调整各展示位的缩略图尺寸与输出质量" },
};

export function AdminShell() {
  const auth = useAuth();
  const { mode, toggle: toggleTheme } = useThemeMode();
  const isDark = mode === "dark";
  const navigate = useNavigate();
  const location = useLocation();
  const params = new URLSearchParams(location.search);
  const active = params.get("tab") || "overview";
  const meta = sectionTitles[active] ?? sectionTitles.overview;

  return (
    <Layout style={{ minHeight: "100vh", background: isDark ? "#0a0a0a" : "#f5f7fb" }}>
      <Sider
        width={224}
        theme="dark"
        style={{
          background: "linear-gradient(180deg, #0b1020 0%, #101a33 100%)",
          borderRight: "1px solid rgba(255,255,255,0.06)",
        }}
      >
        <div style={{ padding: "22px 18px 18px" }}>
          <Space size={10} align="center">
            <div
              style={{
                width: 34,
                height: 34,
                borderRadius: 10,
                display: "grid",
                placeItems: "center",
                background: "linear-gradient(135deg, #4f8cff 0%, #7c5cff 100%)",
                boxShadow: "0 8px 20px rgba(79,140,255,0.35)",
              }}
            >
              <CrownOutlined style={{ color: "#fff", fontSize: 17 }} />
            </div>
            <div>
              <div style={{ color: "#fff", fontWeight: 700, fontSize: 15, letterSpacing: 0.3 }}>SQ ADMIN</div>
              <div style={{ color: "rgba(255,255,255,0.45)", fontSize: 11 }}>总管理后台</div>
            </div>
          </Space>
        </div>

        <Menu
          theme="dark"
          mode="inline"
          selectedKeys={[active]}
          onClick={({ key }) => navigate(`/admin?tab=${key}`)}
          items={menuItems}
          style={{ background: "transparent", borderRight: 0, padding: "0 10px" }}
        />

        <div style={{ position: "absolute", left: 0, right: 0, bottom: 0, padding: 14 }}>
          <Button
            block
            icon={<DatabaseOutlined />}
            onClick={() => navigate("/platform-select")}
            style={{ marginBottom: 8 }}
          >
            返回工作台
          </Button>
          <Button
            block
            type="text"
            icon={<LogoutOutlined />}
            onClick={() => void auth.logout()}
            style={{ color: "rgba(255,255,255,0.5)" }}
          >
            退出登录
          </Button>
        </div>
      </Sider>

      <Layout style={{ background: "transparent" }}>
        <Header
          style={{
            background: isDark ? "#141414" : "#fff",
            borderBottom: `1px solid ${isDark ? "#262626" : "#eef1f6"}`,
            padding: "0 28px",
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
          }}
        >
          <div>
            <Title level={4} style={{ margin: 0 }}>{meta.title}</Title>
            <Text type="secondary" style={{ fontSize: 12 }}>{meta.desc}</Text>
          </div>
          <Space>
            <Button
              type="text"
              icon={isDark ? <SunOutlined /> : <MoonOutlined />}
              onClick={toggleTheme}
            >
              {isDark ? "亮色" : "暗色"}
            </Button>
            <Tag color="blue" style={{ borderRadius: 999, marginInlineEnd: 0 }}>管理员</Tag>
            <Text>{auth.user?.username || "admin"}</Text>
          </Space>
        </Header>
        <Content style={{ padding: 24 }}>
          <Outlet />
        </Content>
      </Layout>
    </Layout>
  );
}
