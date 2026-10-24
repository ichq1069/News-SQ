import { useEffect, useState } from "react";
import { Alert, Button, Card, InputNumber, Space, Switch, Typography, message } from "antd";

import { fetchThumbSettings, updateThumbSettings } from "../../lib/api";
import type { ThumbSettings } from "../../lib/api";
import { setThumbSettings } from "../../lib/media";

const { Paragraph, Text } = Typography;

const DEFAULT_SETTINGS: ThumbSettings = {
  enabled: true,
  smallWidth: 160,
  selectWidth: 240,
  listWidth: 480,
  coverWidth: 640,
  detailWidth: 960,
  largeWidth: 1600,
  quality: 80,
};

const WIDTH_FIELDS: Array<{ key: keyof ThumbSettings; label: string; hint: string; min: number; max: number }> = [
  { key: "smallWidth", label: "后台小图宽度", hint: "后台表格、审核弹窗", min: 64, max: 640 },
  { key: "selectWidth", label: "选择器宽度", hint: "相册选图、图片条", min: 96, max: 640 },
  { key: "listWidth", label: "列表宽度", hint: "笔记网格、素材列表", min: 96, max: 1280 },
  { key: "coverWidth", label: "封面宽度", hint: "笔记封面、卡片大图", min: 96, max: 1600 },
  { key: "detailWidth", label: "详情宽度", hint: "详情预览主图", min: 160, max: 1920 },
  { key: "largeWidth", label: "大图宽度", hint: "灯箱/原图预览", min: 320, max: 1920 },
];

export function ThumbSettingsPanel() {
  const [settings, setSettings] = useState<ThumbSettings>(DEFAULT_SETTINGS);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    setLoading(true);
    fetchThumbSettings()
      .then((data) => {
        if (!alive) return;
        setSettings({ ...DEFAULT_SETTINGS, ...data });
        setError(null);
      })
      .catch(() => alive && setError("缩略图设置加载失败。"))
      .finally(() => alive && setLoading(false));
    return () => {
      alive = false;
    };
  }, []);

  const patch = <K extends keyof ThumbSettings>(key: K, value: ThumbSettings[K]) => {
    setSettings((current) => ({ ...current, [key]: value }));
  };

  const save = async () => {
    setSaving(true);
    try {
      const data = await updateThumbSettings(settings);
      setSettings({ ...DEFAULT_SETTINGS, ...data });
      setThumbSettings(data as unknown as Record<string, unknown>);
      message.success("缩略图设置已保存，刷新页面后按新尺寸出图。");
    } catch {
      message.error("保存失败，请检查数值范围。");
    } finally {
      setSaving(false);
    }
  };

  return (
    <Card loading={loading} title="缩略图设置">
      <Space direction="vertical" size={16} style={{ width: "100%" }}>
        {error && <Alert type="error" showIcon message={error} />}
        <Paragraph type="secondary" style={{ margin: 0 }}>
          仅影响页面展示时生成的压缩图，原图、数据库记录与转存相册始终保留原图；GIF/SVG 保持原样。
        </Paragraph>
        <Space size={12} align="center">
          <Text>启用展示缩略图</Text>
          <Switch checked={settings.enabled} onChange={(value) => patch("enabled", value)} />
          <Text type="secondary">关闭后所有页面直接加载原图，流量与加载时间会明显增加</Text>
        </Space>
        {WIDTH_FIELDS.map((field) => (
          <Space key={field.key} size={12} align="center">
            <Text style={{ display: "inline-block", width: 120 }}>{field.label}</Text>
            <InputNumber
              min={field.min}
              max={field.max}
              value={Number(settings[field.key])}
              onChange={(value) => patch(field.key, (value ?? field.min) as never)}
            />
            <Text type="secondary">像素，用于{field.hint}</Text>
          </Space>
        ))}
        <Space size={12} align="center">
          <Text style={{ display: "inline-block", width: 120 }}>输出质量</Text>
          <InputNumber min={50} max={85} value={settings.quality} onChange={(value) => patch("quality", value ?? 80)} />
          <Text type="secondary">JPEG 质量 50-85，数值越低体积越小</Text>
        </Space>
        <Button type="primary" loading={saving} onClick={save}>
          保存设置
        </Button>
      </Space>
    </Card>
  );
}
