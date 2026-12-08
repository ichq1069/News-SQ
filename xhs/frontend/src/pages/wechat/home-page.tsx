import { Button, Card, Col, Row, Space, Statistic, Tag, Typography } from "antd";
import {
  BarChartOutlined,
  BellOutlined,
  DownloadOutlined,
  FileTextOutlined,
  LinkOutlined,
  MobileOutlined,
  PictureOutlined,
  QrcodeOutlined,
  SafetyCertificateOutlined,
  TagsOutlined,
  TeamOutlined,
  ToolOutlined,
} from "@ant-design/icons";
import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";

import {
  fetchWechatAccounts,
  fetchWechatAlbumBindings,
  fetchWechatNotifications,
  fetchWechatQrcodes,
  fetchWechatUsers,
} from "../../lib/api";

const { Title, Text, Paragraph } = Typography;

type Summary = {
  accounts: number;
  miniAccounts: number;
  users: number;
  shared: number;
  qrcodes: number;
  bindings: number;
  notifications: number;
};

const modules = [
  { path: "/wechat/accounts", title: "账号绑定", desc: "服务号、订阅号与小程序账号", icon: <SafetyCertificateOutlined />, color: "#1677ff" },
  { path: "/wechat/miniprogram", title: "小程序", desc: "用户、解锁记录、订阅消息与代码管理", icon: <MobileOutlined />, color: "#52c41a" },
  { path: "/wechat/path-generator", title: "路径生成器", desc: "按页面与参数生成小程序路径", icon: <ToolOutlined />, color: "#722ed1" },
  { path: "/wechat/stats", title: "统一统计", desc: "微信、SQ、STB 三端指标与趋势", icon: <BarChartOutlined />, color: "#1677ff" },
  { path: "/wechat/downloads", title: "原图下载", desc: "按相册与图片查看原图下载记录", icon: <DownloadOutlined />, color: "#08979c" },
  { path: "/wechat/users", title: "观众档案", desc: "按统一 UID 查看跨端身份与记录", icon: <TeamOutlined />, color: "#22c55e" },
  { path: "/wechat/notifications", title: "通知中心", desc: "模板、授权与发送记录", icon: <BellOutlined />, color: "#fa8c16" },
  { path: "/wechat/qrcodes", title: "渠道二维码", desc: "渠道归因、欢迎语与相册直达", icon: <QrcodeOutlined />, color: "#13c2c2" },
  { path: "/wechat/bindings", title: "相册专属链接", desc: "公众号与相册绑定及访问链接", icon: <LinkOutlined />, color: "#eb2f96" },
  { path: "/wechat/drafts", title: "公众号草稿", desc: "图文内容组织与发布", icon: <FileTextOutlined />, color: "#2f54eb" },
  { path: "/wechat/gallery", title: "公众号图库", desc: "微信图片素材管理", icon: <PictureOutlined />, color: "#a0d911" },
  { path: "/wechat/keywords", title: "关键词回复", desc: "粉丝消息自动回复规则", icon: <TagsOutlined />, color: "#fa541c" },
];

export function WechatHomePage() {
  const navigate = useNavigate();
  const [summary, setSummary] = useState<Summary>({
    accounts: 0,
    miniAccounts: 0,
    users: 0,
    shared: 0,
    qrcodes: 0,
    bindings: 0,
    notifications: 0,
  });

  useEffect(() => {
    const load = async () => {
      const [accounts, users, qrcodes, bindings, notifications] = await Promise.allSettled([
        fetchWechatAccounts({ include_mini: true }),
        fetchWechatUsers({ page_size: 1 }),
        fetchWechatQrcodes({}),
        fetchWechatAlbumBindings(),
        fetchWechatNotifications({ page_size: 1 }),
      ]);
      setSummary({
        accounts: accounts.status === "fulfilled" ? accounts.value.items.length : 0,
        miniAccounts: accounts.status === "fulfilled" ? accounts.value.items.filter((item) => item.account_type === "mini").length : 0,
        users: users.status === "fulfilled" ? users.value.summary.total : 0,
        shared: users.status === "fulfilled" ? users.value.summary.shared : 0,
        qrcodes: qrcodes.status === "fulfilled" ? qrcodes.value.items.length : 0,
        bindings: bindings.status === "fulfilled" ? bindings.value.items.length : 0,
        notifications: notifications.status === "fulfilled" ? notifications.value.total : 0,
      });
    };
    void load();
  }, []);

  return (
    <Space direction="vertical" size={20} style={{ width: "100%" }}>
      <Card
        style={{
          background: "linear-gradient(135deg, #0d2a19 0%, #14532d 55%, #16a34a 100%)",
          border: 0,
        }}
      >
        <Space direction="vertical" size={6}>
          <Tag color="rgba(255,255,255,0.18)" style={{ color: "#dcfce7", border: 0 }}>微信服务工作台</Tag>
          <Title level={3} style={{ color: "#fff", margin: 0 }}>内容、粉丝与多端用户统一管理</Title>
          <Paragraph style={{ color: "rgba(255,255,255,0.75)", marginBottom: 0 }}>
            账号、相册链接、渠道二维码、订阅通知和小程序能力集中在这里，常用入口按业务分组。
          </Paragraph>
        </Space>
      </Card>

      <Row gutter={[16, 16]}>
        <Col xs={12} md={6}><Card><Statistic title="已绑定账号" value={summary.accounts} suffix={<Text type="secondary" style={{ fontSize: 12 }}>含小程序 {summary.miniAccounts}</Text>} /></Card></Col>
        <Col xs={12} md={6}><Card><Statistic title="统一用户" value={summary.users} suffix={<Text type="secondary" style={{ fontSize: 12 }}>双端 {summary.shared}</Text>} /></Card></Col>
        <Col xs={12} md={6}><Card><Statistic title="渠道二维码" value={summary.qrcodes} /></Card></Col>
        <Col xs={12} md={6}><Card><Statistic title="发送记录" value={summary.notifications} /></Card></Col>
      </Row>

      <Card title="功能模块" extra={<Text type="secondary">共 {modules.length} 个模块</Text>}>
        <Row gutter={[16, 16]}>
          {modules.map((item) => (
            <Col xs={24} sm={12} lg={8} key={item.path}>
              <Card hoverable onClick={() => navigate(item.path)} style={{ height: "100%" }}>
                <Space align="start" size={14}>
                  <div
                    style={{
                      width: 42,
                      height: 42,
                      borderRadius: 12,
                      display: "grid",
                      placeItems: "center",
                      color: item.color,
                      background: `${item.color}18`,
                      fontSize: 20,
                    }}
                  >
                    {item.icon}
                  </div>
                  <Space direction="vertical" size={2}>
                    <Text strong>{item.title}</Text>
                    <Text type="secondary" style={{ fontSize: 12 }}>{item.desc}</Text>
                  </Space>
                </Space>
              </Card>
            </Col>
          ))}
        </Row>
      </Card>
    </Space>
  );
}
