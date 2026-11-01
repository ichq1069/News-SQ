import {
  DownloadOutlined,
  LinkOutlined,
  PictureOutlined,
  RobotOutlined,
  PhoneOutlined,
} from "@ant-design/icons";
import {
  Alert,
  Button,
  Card,
  Col,
  Divider,
  Input,
  InputNumber,
  message,
  Row,
  Segmented,
  Select,
  Slider,
  Space,
  Switch,
  Typography,
  Upload,
} from "antd";
import type { UploadFile } from "antd";
import { useCallback, useEffect, useRef, useState } from "react";

import { PageHeader } from "../../../components/layout/app-shell";
import {
  DATE_STYLES,
  DEVICE_LIST,
  MODES,
  PHOTO_TEMPLATES,
  TIME_STYLES,
  createDefaultConfig,
  designSize,
  isPhotoDevice,
  render,
  sampleColor,
} from "../../../lib/mockup/engine";
import type { MockupConfig } from "../../../lib/mockup/engine";

const { Text } = Typography;

function loadImage(src: string): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.crossOrigin = "anonymous";
    img.onload = () => resolve(img);
    img.onerror = () => reject(new Error(src));
    img.src = src;
  });
}

function loadImageWithFallback(url: string): Promise<HTMLImageElement> {
  return loadImage(url);
}

export function XhsMockupPage() {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const configRef = useRef<MockupConfig>(createDefaultConfig());
  const foregroundImgRef = useRef<HTMLImageElement | null>(null);
  const [configState, setConfigState] = useState<MockupConfig>(createDefaultConfig());
  const [wallpaperImg, setWallpaperImg] = useState<HTMLImageElement | null>(null);
  const [templateImg, setTemplateImg] = useState<HTMLImageElement | null>(null);
  const [sampledColor, setSampledColor] = useState("");
  const [wallpaperSource, setWallpaperSource] = useState("");
  const [exporting, setExporting] = useState(false);
  const [urlInput, setUrlInput] = useState("");

  const config = configRef.current;

  const updateConfig = useCallback((patch: Partial<MockupConfig>) => {
    Object.assign(configRef.current, patch);
    setConfigState({ ...configRef.current });
  }, []);

  const updateNested = useCallback(
    <K extends keyof MockupConfig>(key: K, patch: Partial<MockupConfig[K]>) => {
      Object.assign(configRef.current[key], patch);
      setConfigState({ ...configRef.current });
    },
    []
  );

  const drawPreview = useCallback(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const size = designSize(configRef.current.device);
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = Math.round(size.w * dpr);
    canvas.height = Math.round(size.h * dpr);
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    render(
      ctx,
      configRef.current,
      { wallpaper: wallpaperImg, foreground: foregroundImgRef.current, template: templateImg },
      { w: canvas.width, h: canvas.height },
      undefined,
      sampledColor || undefined
    );
  }, [wallpaperImg, templateImg, sampledColor]);

  useEffect(() => {
    drawPreview();
  }, [drawPreview, configState]);

  useEffect(() => {
    if (!isPhotoDevice(config.device)) {
      setTemplateImg(null);
      return;
    }
    const tpl = PHOTO_TEMPLATES[config.device];
    if (!tpl) return;
    loadImage(tpl.image)
      .then(setTemplateImg)
      .catch(() => setTemplateImg(null));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [config.device]);

  const resetWallpaperTransform = () => {
    Object.assign(configRef.current.wallpaper, { scale: 1, offsetX: 0, offsetY: 0 });
    setConfigState({ ...configRef.current });
  };

  const setWallpaperUrl = async (url: string) => {
    if (!url.trim()) return;
    try {
      const img = await loadImageWithFallback(url.trim());
      resetWallpaperTransform();
      setWallpaperImg(img);
      setWallpaperSource(url.trim());
      if (configRef.current.colors.auto) {
        setSampledColor(sampleColor(img) || "");
      }
    } catch {
      message.error("壁纸加载失败");
    }
  };

  const handleUpload = (info: { file: UploadFile }) => {
    const file = info.file.originFileObj as unknown as File | undefined;
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      loadImage(String(reader.result))
        .then(img => {
          resetWallpaperTransform();
          setWallpaperImg(img);
          setWallpaperSource(`本地:${file.name}`);
          if (configRef.current.colors.auto) {
            setSampledColor(sampleColor(img) || "");
          }
        })
        .catch(() => message.error("图片读取失败"));
    };
    reader.readAsDataURL(file);
  };

  const handleForegroundUpload = (info: { file: UploadFile }) => {
    const file = info.file.originFileObj as unknown as File | undefined;
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      loadImage(String(reader.result))
        .then(img => {
          foregroundImgRef.current = img;
          Object.assign(configRef.current.lock, { foreground: true });
          setConfigState({ ...configRef.current });
        })
        .catch(() => message.error("图片读取失败"));
    };
    reader.readAsDataURL(file);
  };

  const exportCanvas = async () => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    setExporting(true);
    try {
      const scale = Number(config.export.scale) || 1;
      const size = designSize(config.device);
      const off = document.createElement("canvas");
      off.width = Math.round(size.w * scale);
      off.height = Math.round(size.h * scale);
      const ctx = off.getContext("2d");
      if (!ctx) throw new Error("no ctx");
      render(
        ctx,
        configRef.current,
        { wallpaper: wallpaperImg, foreground: foregroundImgRef.current, template: templateImg },
        { w: off.width, h: off.height },
        undefined,
        sampledColor || undefined
      );
      const blob = await new Promise<Blob | null>(r => off.toBlob(r, "image/png"));
      if (!blob) throw new Error("toBlob failed");
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${config.export.name.trim() || `mockup-${config.device}-${Date.now().toString(36)}`}.png`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
      message.success("已导出");
    } catch {
      message.error("导出失败");
    } finally {
      setExporting(false);
    }
  };

  const deviceOptions = DEVICE_LIST.map(d => ({ label: d.label, value: d.key }));
  const modeOptions = MODES.map(m => ({ label: m.label, value: m.key }));

  return (
    <div style={{ padding: 24 }}>
      <PageHeader
        eyebrow="工具"
        title="样机工坊"
        description="选择设备、上传壁纸，一键生成锁屏/桌面样机图。支持实拍手机模型。"
      />
      <Row gutter={[16, 16]}>
        <Col xs={24} lg={16}>
          <Card size="small" title="预览" extra={<Text type="secondary">{wallpaperSource || "尚未选择壁纸"}</Text>}>
            <div style={{ textAlign: "center", background: "#111", borderRadius: 8, padding: 16 }}>
              <canvas
                ref={canvasRef}
                style={{ maxWidth: "100%", maxHeight: 560, display: "inline-block" }}
              />
            </div>
          </Card>
        </Col>
        <Col xs={24} lg={8}>
          <Space direction="vertical" style={{ width: "100%" }} size={12}>
            <Card size="small" title={<Space><PhoneOutlined />设备</Space>}>
              <Select
                style={{ width: "100%" }}
                value={config.device}
                options={deviceOptions}
                onChange={v => updateConfig({ device: v })}
                showSearch
              />
              {isPhotoDevice(config.device) && (
                <Text type="secondary" style={{ fontSize: 12, display: "block", marginTop: 4 }}>
                  实拍模板 · 屏幕区域自动透视贴图
                </Text>
              )}
            </Card>

            <Card size="small" title="模式">
              <Segmented
                block
                value={config.mode}
                options={modeOptions}
                onChange={v => updateConfig({ mode: String(v) })}
              />
            </Card>

            <Card size="small" title={<Space><PictureOutlined />壁纸</Space>}>
              <Space.Compact style={{ width: "100%" }}>
                <Input
                  placeholder="图片 URL"
                  value={urlInput}
                  onChange={e => setUrlInput(e.target.value)}
                  onPressEnter={() => void setWallpaperUrl(urlInput)}
                  prefix={<LinkOutlined />}
                />
                <Button type="primary" onClick={() => void setWallpaperUrl(urlInput)}>
                  加载
                </Button>
              </Space.Compact>
              <Upload accept="image/*" showUploadList={false} beforeUpload={() => false} onChange={handleUpload}>
                <Button block style={{ marginTop: 8 }} icon={<PictureOutlined />}>
                  本地上传
                </Button>
              </Upload>
              <Divider style={{ margin: "8px 0" }} />
              <Space style={{ width: "100%" }} align="center">
                <Text style={{ fontSize: 12 }}>适配</Text>
                <Segmented
                  size="small"
                  value={config.wallpaper.fit}
                  options={[
                    { label: "铺满", value: "cover" },
                    { label: "整张", value: "contain" },
                  ]}
                  onChange={v => updateNested("wallpaper", { fit: String(v) })}
                />
              </Space>
              <div style={{ marginTop: 4 }}>
                <Text style={{ fontSize: 12 }}>缩放 {config.wallpaper.scale.toFixed(2)}</Text>
                <Slider
                  min={0.5}
                  max={2.5}
                  step={0.05}
                  value={config.wallpaper.scale}
                  onChange={v => updateNested("wallpaper", { scale: v })}
                />
              </div>
            </Card>

            <Card size="small" title={<Space><RobotOutlined />文字颜色</Space>}>
              <Space direction="vertical" style={{ width: "100%" }}>
                <Space>
                  <Switch
                    size="small"
                    checked={config.colors.auto}
                    onChange={v => updateNested("colors", { auto: v })}
                  />
                  <Text style={{ fontSize: 12 }}>自动取色</Text>
                  {config.colors.auto && sampledColor && (
                    <span style={{ width: 16, height: 16, borderRadius: 4, background: sampledColor, display: "inline-block", border: "1px solid #333" }} />
                  )}
                </Space>
                {!config.colors.auto && (
                  <Space>
                    <Switch
                      size="small"
                      checked={config.colors.customSet}
                      onChange={v => updateNested("colors", { customSet: v })}
                    />
                    <Text style={{ fontSize: 12 }}>自定义</Text>
                    <input
                      type="color"
                      value={config.colors.custom}
                      onChange={e => updateNested("colors", { custom: e.target.value })}
                      style={{ width: 28, height: 24, border: "none", cursor: "pointer" }}
                    />
                  </Space>
                )}
              </Space>
            </Card>

            {(config.mode === "lock" || config.mode === "bare") && (
              <Card size="small" title="锁屏内容">
                <Space direction="vertical" style={{ width: "100%" }} size={4}>
                  <Space>
                    <Switch
                      size="small"
                      checked={config.lock.showDate}
                      onChange={v => updateNested("lock", { showDate: v })}
                    />
                    <Text style={{ fontSize: 12 }}>显示日期</Text>
                    <Select
                      size="small"
                      style={{ width: 80 }}
                      value={config.lock.dateStyle}
                      options={DATE_STYLES.map(d => ({ label: d.label, value: d.key }))}
                      onChange={v => updateNested("lock", { dateStyle: v })}
                    />
                  </Space>
                  <Space>
                    <Text style={{ fontSize: 12 }}>时间</Text>
                    <Input
                      size="small"
                      style={{ width: 80 }}
                      placeholder="自动"
                      value={config.lock.time.text}
                      onChange={e => updateNested("lock", { time: { ...config.lock.time, text: e.target.value } })}
                    />
                    <Select
                      size="small"
                      style={{ width: 80 }}
                      value={config.lock.time.style}
                      options={TIME_STYLES.map(t => ({ label: t.label, value: t.key }))}
                      onChange={v => updateNested("lock", { time: { ...config.lock.time, style: v } })}
                    />
                    <InputNumber
                      size="small"
                      min={0.5}
                      max={1.5}
                      step={0.05}
                      value={config.lock.time.size}
                      onChange={v => updateNested("lock", { time: { ...config.lock.time, size: v ?? 1 } })}
                    />
                  </Space>
                  <Space>
                    <Text style={{ fontSize: 12 }}>小组件</Text>
                    <Input
                      size="small"
                      style={{ width: 160 }}
                      placeholder="今天也要加油"
                      value={config.lock.widgets[0]?.text || ""}
                      onChange={e =>
                        updateNested("lock", {
                          widgets: [{ text: e.target.value }],
                        })
                      }
                    />
                  </Space>
                  <Space>
                    <Switch
                      size="small"
                      checked={config.lock.foreground}
                      onChange={v => updateNested("lock", { foreground: v })}
                    />
                    <Text style={{ fontSize: 12 }}>前景图</Text>
                    <Upload accept="image/*" showUploadList={false} beforeUpload={() => false} onChange={handleForegroundUpload}>
                      <Button size="small" icon={<PictureOutlined />} />
                    </Upload>
                  </Space>
                </Space>
              </Card>
            )}

            <Card size="small" title="导出">
              <Space direction="vertical" style={{ width: "100%" }}>
                <Space>
                  <Text style={{ fontSize: 12 }}>倍率</Text>
                  <Select
                    size="small"
                    style={{ width: 80 }}
                    value={config.export.scale}
                    options={[1, 2, 3].map(s => ({ label: `${s}x`, value: s }))}
                    onChange={v => updateNested("export", { scale: v })}
                  />
                  <Input
                    size="small"
                    style={{ width: 140 }}
                    placeholder="文件名"
                    value={config.export.name}
                    onChange={e => updateNested("export", { name: e.target.value })}
                  />
                </Space>
                <Button
                  type="primary"
                  block
                  icon={<DownloadOutlined />}
                  loading={exporting}
                  onClick={() => void exportCanvas()}
                >
                  导出 PNG
                </Button>
              </Space>
            </Card>
          </Space>
        </Col>
      </Row>
      <Alert
        style={{ marginTop: 16 }}
        type="info"
        showIcon
        message="实拍模板说明"
        description="手持实拍 / 桌面斜置 / 悬浮正面 三款模板会自动将壁纸透视贴合到手机屏幕区域，适合快速出真实感样机图。"
      />
    </div>
  );
}
