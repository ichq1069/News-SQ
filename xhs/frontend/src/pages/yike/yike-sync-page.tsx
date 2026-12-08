import { useCallback, useEffect, useState } from "react";
import {
  Alert,
  Button,
  Card,
  Form,
  Input,
  Space,
  Switch,
  Tag,
  Typography,
  message,
} from "antd";
import {
  CloudSyncOutlined,
  ReloadOutlined,
  SaveOutlined,
} from "@ant-design/icons";
import {
  fetchYikeConfig,
  runYikeSync,
  updateYikeConfig,
} from "../../lib/api";
import type { YikeSyncConfig } from "../../types";

const { Text } = Typography;

export function YikeSyncPage() {
  const [form] = Form.useForm();
  const [cfg, setCfg] = useState<YikeSyncConfig | null>(null);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [running, setRunning] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const data = await fetchYikeConfig();
      setCfg(data);
      form.setFieldsValue({
        enabled: data.enabled,
        auto_sync: data.auto_sync,
        sync_stb: data.sync_stb,
        sync_sq: data.sync_sq,
        album_id: data.album_id,
        cookie: "",
      });
    } catch {
      message.error("加载一刻相册配置失败");
    } finally {
      setLoading(false);
    }
  }, [form]);

  useEffect(() => {
    void load();
  }, [load]);

  const save = async () => {
    const values = await form.validateFields();
    setSaving(true);
    try {
      const payload: Record<string, unknown> = {
        enabled: values.enabled,
        auto_sync: values.auto_sync,
        sync_stb: values.sync_stb,
        sync_sq: values.sync_sq,
        album_id: values.album_id,
      };
      if (values.cookie && String(values.cookie).trim()) {
        payload.cookie = String(values.cookie).trim();
      }
      const next = await updateYikeConfig(payload);
      setCfg(next);
      form.setFieldsValue({ cookie: "" });
      message.success("已保存一刻相册配置");
      void load();
    } catch (err) {
      const detail =
        (err as { response?: { data?: { detail?: string } } })?.response?.data
          ?.detail;
      if (detail) message.error(String(detail));
    } finally {
      setSaving(false);
    }
  };

  const runNow = async () => {
    setRunning(true);
    try {
      const result = await runYikeSync({ force: false, limit: 30 });
      if (result.ok) {
        message.success(
          `同步完成：成功 ${result.synced}，跳过 ${result.skipped}，失败 ${result.failed}`
        );
      } else {
        message.warning(result.last_error || "同步未完成");
      }
      void load();
    } catch (err) {
      const detail =
        (err as { response?: { data?: { detail?: string } } })?.response?.data
          ?.detail;
      message.error(String(detail || "同步失败"));
    } finally {
      setRunning(false);
    }
  };

  const counts = cfg?.counts;

  return (
    <div style={{ padding: 24, maxWidth: 880 }}>
      <Space direction="vertical" size={16} style={{ width: "100%" }}>
        <div>
          <Text strong style={{ fontSize: 18 }}>
            百度一刻相册同步
          </Text>
          <div>
            <Text type="secondary">
              STB / SQ 新图自动推送到一刻相册；Cookie 后台维护，回显仅 masked。
            </Text>
          </div>
        </div>

        {cfg?.last_error ? (
          <Alert type="warning" showIcon message="最近同步错误" description={cfg.last_error} />
        ) : null}

        <Card loading={loading} title="同步配置">
          <Form form={form} layout="vertical">
            <Space size={24} wrap>
              <Form.Item name="enabled" label="启用同步" valuePropName="checked">
                <Switch />
              </Form.Item>
              <Form.Item name="auto_sync" label="新图自动同步" valuePropName="checked">
                <Switch />
              </Form.Item>
              <Form.Item name="sync_stb" label="同步 STB" valuePropName="checked">
                <Switch />
              </Form.Item>
              <Form.Item name="sync_sq" label="同步 SQ" valuePropName="checked">
                <Switch />
              </Form.Item>
            </Space>

            <Form.Item
              name="album_id"
              label="目标相册 ID"
              rules={[{ required: true, message: "请填写相册 ID" }]}
              extra={`当前：${cfg?.album_id || "-"}`}
            >
              <Input placeholder="3633993379688873735" maxLength={64} />
            </Form.Item>

            <Form.Item
              name="cookie"
              label="Cookie"
              extra={
                cfg?.has_cookie
                  ? `已保存：${cfg.cookie_masked || "****"}（留空表示不修改）`
                  : "尚未保存 Cookie"
              }
            >
              <Input.Password
                placeholder={cfg?.has_cookie ? "留空则不修改" : "粘贴 photo.baidu.com Cookie"}
                autoComplete="off"
              />
            </Form.Item>

            <Space wrap>
              <Button type="primary" icon={<SaveOutlined />} loading={saving} onClick={save}>
                保存配置
              </Button>
              <Button
                icon={<CloudSyncOutlined />}
                loading={running}
                onClick={runNow}
                disabled={!cfg?.enabled}
              >
                立即同步
              </Button>
              <Button icon={<ReloadOutlined />} loading={loading} onClick={() => void load()}>
                刷新
              </Button>
            </Space>
          </Form>
        </Card>

        <Card title="同步状态" size="small">
          <Space size={16} wrap>
            <Tag color="green">已同步 {counts?.synced ?? 0}</Tag>
            <Tag color="blue">待同步 {counts?.pending ?? 0}</Tag>
            <Tag color="red">失败 {counts?.failed ?? 0}</Tag>
            <Text type="secondary">
              最近同步：{cfg?.last_sync_at ? cfg.last_sync_at.replace("T", " ") : "—"}
            </Text>
          </Space>
        </Card>
      </Space>
    </div>
  );
}
