import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { LayoutOutlined } from "@ant-design/icons";
import {
  Alert,
  Button,
  Card,
  Col,
  Input,
  InputNumber,
  message,
  Row,
  Space,
  Spin,
  Switch,
  Tag,
  Typography,
} from "antd";

import { fetchAppReleases, updateAppRelease } from "../../lib/api";
import { AppOpsPanel } from "../../components/app/app-ops-panel";
import type { AppReleaseItem } from "../../lib/api";

const { Text, Paragraph } = Typography;

function defaultUrl(channel: "user" | "admin"): string {
  return channel === "user"
    ? "https://xhs-down.wo58.cn/dl/gallery-1.0.6.apk"
    : "https://xhs-down.wo58.cn/dl/quicksave-2.0.97.apk";
}

function ReleaseCard({
  item,
  onSave,
  saving,
}: {
  item: AppReleaseItem;
  onSave: (channel: "user" | "admin", patch: Partial<AppReleaseItem>) => Promise<void>;
  saving: boolean;
}) {
  const [form, setForm] = useState<AppReleaseItem>(item);

  useEffect(() => {
    setForm(item);
  }, [item]);

  const set = <K extends keyof AppReleaseItem>(key: K, value: AppReleaseItem[K]) => {
    setForm((prev) => ({ ...prev, [key]: value }));
  };

  return (
    <Card
      title={
        <Space>
          <span>{item.label}</span>
          <Tag color={item.channel === "user" ? "blue" : "purple"}>{item.package}</Tag>
          {item.exists ? <Tag color="green">已发布</Tag> : <Tag>未找到文件</Tag>}
        </Space>
      }
      extra={
        <Button
          type="primary"
          size="small"
          loading={saving}
          onClick={() =>
            onSave(item.channel, {
              versionName: form.versionName,
              versionCode: form.versionCode,
              url: form.url,
              notes: form.notes,
              md5: form.md5,
              size: form.size,
              force: form.force,
            })
          }
        >
          保存
        </Button>
      }
    >
      <Space direction="vertical" size={12} style={{ width: "100%" }}>
        <Row gutter={12}>
          <Col span={12}>
            <Text type="secondary">版本号</Text>
            <Input
              value={form.versionName}
              onChange={(e) => set("versionName", e.target.value)}
              placeholder="如 1.0.2"
            />
          </Col>
          <Col span={12}>
            <Text type="secondary">versionCode</Text>
            <InputNumber
              style={{ width: "100%" }}
              min={1}
              value={form.versionCode || undefined}
              onChange={(v) => set("versionCode", Number(v || 0))}
            />
          </Col>
        </Row>
        <div>
          <Text type="secondary">下载地址</Text>
          <Input
            value={form.url}
            onChange={(e) => set("url", e.target.value)}
            placeholder={defaultUrl(item.channel)}
          />
        </div>
        <div>
          <Text type="secondary">更新说明</Text>
          <Input.TextArea
            rows={3}
            value={form.notes}
            onChange={(e) => set("notes", e.target.value)}
            placeholder="展示给用户的更新文案"
          />
        </div>
        <Row gutter={12}>
          <Col span={14}>
            <Text type="secondary">MD5（可选）</Text>
            <Input value={form.md5} onChange={(e) => set("md5", e.target.value)} />
          </Col>
          <Col span={10}>
            <Text type="secondary">包体字节数（可选）</Text>
            <InputNumber
              style={{ width: "100%" }}
              min={0}
              value={form.size || undefined}
              onChange={(v) => set("size", Number(v || 0))}
            />
          </Col>
        </Row>
        <Space>
          <Text type="secondary">强制更新</Text>
          <Switch checked={form.force} onChange={(v) => set("force", v)} />
          <Text type="secondary" style={{ fontSize: 12 }}>
            开启后客户端不可跳过升级弹窗
          </Text>
        </Space>
        <Paragraph type="secondary" style={{ fontSize: 12, marginBottom: 0 }}>
          发布时间：{form.publishedAt || "-"}
          {form.path ? ` · 文件：${form.path}` : ""}
        </Paragraph>
      </Space>
    </Card>
  );
}

export function AppManagePanel() {
  const navigate = useNavigate();
  const [items, setItems] = useState<AppReleaseItem[]>([]);
  const [dlDir, setDlDir] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [savingChannel, setSavingChannel] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await fetchAppReleases();
      setItems(data.items || []);
      setDlDir(data.dl_dir || "");
    } catch (e) {
      setError(e instanceof Error ? e.message : "加载失败");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const save = useCallback(
    async (channel: "user" | "admin", patch: Partial<AppReleaseItem>) => {
      if (!patch.versionName || !patch.versionCode || !patch.url) {
        message.warning("请填写版本号、versionCode 与下载地址");
        return;
      }
      setSavingChannel(channel);
      try {
        await updateAppRelease(channel, {
          versionName: String(patch.versionName),
          versionCode: Number(patch.versionCode),
          url: String(patch.url),
          notes: patch.notes || "",
          md5: patch.md5 || "",
          size: Number(patch.size || 0),
          force: Boolean(patch.force),
        });
        message.success("发布元数据已保存");
        await load();
      } catch (e) {
        message.error(e instanceof Error ? e.message : "保存失败");
      } finally {
        setSavingChannel(null);
      }
    },
    [load],
  );

  if (loading) {
    return (
      <Space style={{ width: "100%", justifyContent: "center", padding: 48 }}>
        <Spin />
      </Space>
    );
  }

  return (
    <Space direction="vertical" size={16} style={{ width: "100%" }}>
      {error && <Alert type="error" showIcon message={error} />}
      <Alert
        type="info"
        showIcon
        message="APP 管理"
        description={`维护用户端与管理端的检查更新元数据（写入 ${dlDir || "dl 目录"}）。客户端分别读取 gallery-version.json 与 version.json。统计分析见「APP 统计」。`}
      />
      <Card
        title={
          <Space>
            <LayoutOutlined />
            <span>App 首页装修</span>
          </Space>
        }
        extra={
          <Button type="primary" onClick={() => navigate("/app/decoration")}>
            打开装修
          </Button>
        }
      >
        <Paragraph type="secondary" style={{ marginBottom: 0 }}>
          在这里装修 App 首页（页面标识 app_home），首次打开会自动创建；保存并发布后 App 启动即加载最新配置。
        </Paragraph>
      </Card>
      <Row gutter={[16, 16]}>
        {items.map((item) => (
          <Col xs={24} lg={12} key={item.channel}>
            <ReleaseCard
              item={item}
              onSave={save}
              saving={savingChannel === item.channel}
            />
          </Col>
        ))}
      </Row>
      <AppOpsPanel />
      {!items.length && <Alert type="warning" showIcon message="未获取到发布渠道" />}
    </Space>
  );
}
