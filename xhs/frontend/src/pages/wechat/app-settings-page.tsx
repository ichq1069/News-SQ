import { useCallback, useEffect, useState } from "react";
import { Alert, Button, Card, Input, Space, Tag, Typography, message } from "antd";
import { ReloadOutlined, SaveOutlined } from "@ant-design/icons";

import { fetchAdminAppSettings, saveAdminAppSettings, type AppSettings } from "../../lib/api";

const { Text } = Typography;

export function AppSettingsPage() {
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [password, setPassword] = useState("");
  const [settings, setSettings] = useState<AppSettings | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const data = await fetchAdminAppSettings();
      setSettings(data);
      setPassword(data.reader_pdf_password || "");
    } catch (error) {
      message.error(error instanceof Error ? error.message : "加载 APP 设置失败");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const save = async () => {
    const value = password.trim();
    if (!value) {
      message.warning("请填写 PDF 密码");
      return;
    }
    setSaving(true);
    try {
      const data = await saveAdminAppSettings({ reader_pdf_password: value });
      setSettings(data);
      setPassword(data.reader_pdf_password || value);
      const changed = Number(data.reencrypted || 0);
      message.success(changed > 0 ? `已保存，并重新加密 ${changed} 个 PDF` : "已保存");
    } catch (error) {
      message.error(error instanceof Error ? error.message : "保存失败");
    } finally {
      setSaving(false);
    }
  };

  return (
    <Space direction="vertical" size="middle" style={{ width: "100%" }}>
      <Alert
        type="info"
        showIcon
        message="APP 模块设置"
        description="在线阅读 PDF 上传后会自动使用这里的密码加密存储，公开文件链接打开后仍为加密 PDF，没有密码无法查看；App 在线阅读时由后端使用该密码在线解密后返回给已登录用户。"
      />
      <Card title="在线阅读 PDF 加密密码" loading={loading}>
        <Space direction="vertical" size={12} style={{ width: "100%", maxWidth: 620 }}>
          <Space wrap size={8}>
            <Text strong>PDF 密码</Text>
            {!password ? (
              <Tag color="red">未设置</Tag>
            ) : settings?.using_default ? (
              <Tag color="orange">当前为默认密码</Tag>
            ) : (
              <Tag color="green">已自定义</Tag>
            )}
          </Space>
          <Input.Password
            value={password}
            maxLength={64}
            placeholder="请输入 PDF 加密密码"
            autoComplete="new-password"
            onChange={(event) => setPassword(event.target.value)}
            onPressEnter={() => void save()}
          />
          <Space wrap>
            <Button type="primary" icon={<SaveOutlined />} loading={saving} onClick={() => void save()}>
              保存设置
            </Button>
            {settings?.default_reader_pdf_password ? (
              <Button onClick={() => setPassword(settings.default_reader_pdf_password)} disabled={saving}>
                填入默认密码
              </Button>
            ) : null}
            <Button icon={<ReloadOutlined />} onClick={() => void load()} disabled={saving}>
              刷新
            </Button>
          </Space>
          <Text type="secondary" style={{ fontSize: 12 }}>
            请设置仅自己知晓的强密码。修改密码时会自动把已上传的本地 PDF 重新加密为新密码；密码留空不允许保存。外部 URL 的 PDF
            不会被重新加密，但在线解密仍使用这里的密码。
          </Text>
        </Space>
      </Card>
    </Space>
  );
}
