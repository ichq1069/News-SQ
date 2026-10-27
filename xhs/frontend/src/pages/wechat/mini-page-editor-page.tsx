import {
  Alert,
  Button,
  Card,
  Col,
  Drawer,
  Empty,
  Input,
  InputNumber,
  List,
  Modal,
  Row,
  Select,
  Space,
  Spin,
  Switch,
  Tag,
  Typography,
  message,
} from "antd";
import {
  ArrowLeftOutlined,
  CopyOutlined,
  DeleteOutlined,
  HolderOutlined,
  PlusOutlined,
  ReloadOutlined,
  SendOutlined,
  SaveOutlined,
  HistoryOutlined,
  MobileOutlined,
  PictureOutlined,
  UploadOutlined,
} from "@ant-design/icons";
import {
  DndContext,
  PointerSensor,
  closestCenter,
  useSensor,
  useSensors,
  type DragEndEvent,
} from "@dnd-kit/core";
import {
  SortableContext,
  arrayMove,
  useSortable,
  verticalListSortingStrategy,
} from "@dnd-kit/sortable";
import { CSS } from "@dnd-kit/utilities";
import { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";

import {
  fetchWechatAccounts,
  fetchWechatAlbumBindings,
  fetchWechatMiniPage,
  fetchWechatMiniPageAccess,
  fetchWechatMiniPages,
  fetchWechatMiniPageVersions,
  fetchWechatMiniAds,
  fetchWechatSubscribeTemplates,
  publishWechatMiniPage,
  restoreWechatMiniPageVersion,
  saveWechatMiniPage,
  saveWechatMiniPageAccess,
  uploadWechatMiniAsset,
} from "../../lib/api";
import { formatDateTime } from "../../lib/datetime";
import type {
  WechatAccount,
  WechatAlbumBinding,
  WechatMiniPageAccess,
  WechatMiniPageDoc,
  WechatMiniPageVersion,
  WechatMiniAd,
  WechatSubscribeTemplate,
} from "../../types";
import { MiniPageLinkField } from "../../components/wechat/mini-page-link-field";
import { MiniMediaPicker, type MiniMediaType } from "../../components/wechat/mini-media-picker";
import {
  DEFAULT_MINI_THEME,
  MINI_BLOCK_LABELS,
  createMiniPageBlock,
  ensureMiniPageDraft,
  type MiniPageBlock,
  type MiniPageBlockProps,
  type MiniPageBlockType,
  type MiniPageDraftConfig,
  type MiniPageImage,
} from "../../components/wechat/mini-page-blocks";

const { Title, Text, Paragraph } = Typography;

const PALETTE: { type: MiniPageBlockType; hint: string }[] = [
  { type: "banner", hint: "多图轮播" },
  { type: "image", hint: "单张图片" },
  { type: "text", hint: "标题与说明" },
  { type: "notice", hint: "醒目提示" },
  { type: "button", hint: "跳转按钮" },
  { type: "albums", hint: "动态相册" },
  { type: "grid", hint: "多图网格" },
  { type: "divider", hint: "内容分隔" },
  { type: "spacer", hint: "留白间距" },
  { type: "video", hint: "视频播放" },
  { type: "ad", hint: "Banner / 格子" },
  { type: "rich_text", hint: "HTML 内容" },
  { type: "subscribe", hint: "一次订阅授权" },
];

function ColorField({
  label,
  value,
  onChange,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
}) {
  const safe = /^#[0-9a-fA-F]{6}$/.test(value) ? value : "#ffffff";
  return (
    <Space direction="vertical" size={2} style={{ minWidth: 140 }}>
      <Text type="secondary" style={{ fontSize: 12 }}>{label}</Text>
      <Space.Compact style={{ width: 180 }}>
        <label
          style={{
            position: "relative",
            display: "block",
            width: 38,
            height: 32,
            border: "1px solid #d9d9d9",
            borderRight: 0,
            borderRadius: "6px 0 0 6px",
            background: safe,
            overflow: "hidden",
            flex: "0 0 38px",
          }}
        >
          <input
            type="color"
            value={safe}
            onChange={(event) => onChange(event.target.value)}
            style={{ position: "absolute", inset: 0, width: "100%", height: "100%", opacity: 0, cursor: "pointer" }}
          />
        </label>
        <Input value={value} onChange={(event) => onChange(event.target.value)} style={{ borderRadius: "0 6px 6px 0" }} />
      </Space.Compact>
    </Space>
  );
}

function NumberField({
  label,
  value,
  onChange,
  min = 0,
  max = 2000,
  suffix,
}: {
  label: string;
  value?: number;
  onChange: (value: number) => void;
  min?: number;
  max?: number;
  suffix?: string;
}) {
  return (
    <Space direction="vertical" size={2}>
      <Text type="secondary" style={{ fontSize: 12 }}>{label}</Text>
      <InputNumber
        min={min}
        max={max}
        value={value}
        onChange={(next) => onChange(Number(next ?? min))}
        addonAfter={suffix}
        style={{ width: 150 }}
      />
    </Space>
  );
}

function MiniAssetField({
  value,
  onChange,
  accountId,
  placeholder = "https:// 图片地址",
  mediaType = "image",
}: {
  value: string;
  onChange: (value: string) => void;
  accountId?: number;
  placeholder?: string;
  mediaType?: MiniMediaType;
}) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [uploading, setUploading] = useState(false);
  const [pickerOpen, setPickerOpen] = useState(false);
  const choose = () => {
    if (!accountId) {
      message.warning("请先选择小程序账号");
      return;
    }
    inputRef.current?.click();
  };
  const upload = async (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file || !accountId) return;
    setUploading(true);
    try {
      const data = await uploadWechatMiniAsset(accountId, file);
      onChange(data.url);
      message.success("图片已上传");
    } catch (error) {
      message.error(error instanceof Error ? error.message : "上传失败");
    } finally {
      setUploading(false);
    }
  };
  return (
    <>
      <Space.Compact style={{ width: "100%" }}>
        <Input value={value} placeholder={placeholder} onChange={(event) => onChange(event.target.value)} />
        <Button icon={<PictureOutlined />} onClick={() => setPickerOpen(true)}>内容库</Button>
        {mediaType === "image" ? (
          <Button icon={<UploadOutlined />} loading={uploading} onClick={choose}>上传</Button>
        ) : null}
        <input ref={inputRef} type="file" accept="image/jpeg,image/png,image/gif,image/webp" hidden onChange={(event) => void upload(event)} />
      </Space.Compact>
      {accountId ? (
        <MiniMediaPicker
          open={pickerOpen}
          accountId={accountId}
          mediaType={mediaType}
          onCancel={() => setPickerOpen(false)}
          onPick={onChange}
        />
      ) : null}
    </>
  );
}

let adCache: WechatMiniAd[] | null = null;
let adCachePromise: Promise<WechatMiniAd[]> | null = null;

function loadAds(): Promise<WechatMiniAd[]> {
  if (adCache) return Promise.resolve(adCache);
  if (!adCachePromise) {
    adCachePromise = fetchWechatMiniAds()
      .then((data) => {
        adCache = data.items || [];
        return adCache;
      })
      .catch(() => {
        adCachePromise = null;
        return [];
      });
  }
  return adCachePromise;
}

function MiniAdField({ value, onChange }: { value: string; onChange: (value: string) => void }) {
  const [ads, setAds] = useState<WechatMiniAd[]>(adCache || []);
  const [loading, setLoading] = useState(false);
  useEffect(() => {
    if (adCache) return;
    let cancelled = false;
    setLoading(true);
    void loadAds().then((items) => {
      if (!cancelled) setAds(items);
    }).finally(() => {
      if (!cancelled) setLoading(false);
    });
    return () => { cancelled = true; };
  }, []);
  return (
    <Space direction="vertical" size={4} style={{ width: "100%" }}>
      <Space.Compact style={{ width: "100%" }}>
        <Select
          showSearch
          allowClear
          loading={loading}
          value={value || undefined}
          onChange={(next) => onChange(next || "")}
          style={{ flex: 1 }}
          placeholder="选择后台广告位，或直接填写广告位 ID"
          optionFilterProp="label"
          options={ads
            .filter((ad) => ad.enabled && ad.kind !== "rewarded")
            .map((ad) => ({ value: ad.ad_unit_id, label: `${ad.name || ad.ad_unit_id} · ${ad.kind_label}` }))}
          notFoundContent={loading ? "加载中" : "请先在广告管理里添加广告位"}
        />
        <Input value={value} placeholder="adunit-..." onChange={(event) => onChange(event.target.value.trim())} style={{ width: 260 }} />
      </Space.Compact>
      <Text type="secondary" style={{ fontSize: 11 }}>
        广告位在「小程序 → 广告管理」维护；激励视频广告位用于相册解锁，不会出现在页面组件里。
      </Text>
    </Space>
  );
}

function ImageListEditor({
  images,
  onChange,
  max = 12,
  bindings,
  pages,
  accountId,
}: {
  images: MiniPageImage[];
  onChange: (images: MiniPageImage[]) => void;
  max?: number;
  bindings: WechatAlbumBinding[];
  pages: WechatMiniPageDoc[];
  accountId?: number;
}) {
  const update = (index: number, patch: Partial<MiniPageImage>) => {
    onChange(images.map((image, position) => (position === index ? { ...image, ...patch } : image)));
  };
  return (
    <Space direction="vertical" size={8} style={{ width: "100%" }}>
      {images.map((image, index) => (
        <Row gutter={8} key={`${image.url}-${index}`} align="middle">
          <Col flex="72px">
            {image.url ? (
              <img src={image.url} alt={`图片 ${index + 1}`} style={{ width: 64, height: 48, objectFit: "cover", borderRadius: 6, background: "#f5f5f5" }} />
            ) : (
              <div style={{ width: 64, height: 48, borderRadius: 6, background: "#f5f5f5", display: "grid", placeItems: "center", color: "#bbb", fontSize: 11 }}>无预览</div>
            )}
          </Col>
          <Col flex="auto">
            <Space direction="vertical" size={4} style={{ width: "100%" }}>
              <MiniAssetField
                value={image.url}
                accountId={accountId}
                onChange={(url) => update(index, { url })}
              />
              <MiniPageLinkField
                compact
                value={image.link}
                bindings={bindings}
                pages={pages}
                onChange={(link) => update(index, { link })}
              />
            </Space>
          </Col>
          <Col>
            <Button danger size="small" icon={<DeleteOutlined />} onClick={() => onChange(images.filter((_, position) => position !== index))} />
          </Col>
        </Row>
      ))}
      <Button
        icon={<PlusOutlined />}
        disabled={images.length >= max}
        onClick={() => onChange([...images, { url: "", link: "" }])}
      >
        添加图片
      </Button>
    </Space>
  );
}

function StackSubscribeEditor({
  props,
  templates,
  patch,
}: {
  props: MiniPageBlockProps;
  templates: WechatSubscribeTemplate[];
  patch: (next: MiniPageBlockProps) => void;
}) {
  const options = templates
    .filter((item) => item.enabled && item.channel === "mini")
    .map((item) => ({
      value: item.template_id,
      label: `${item.title || "订阅模板"} (${item.template_id.slice(0, 10)})`,
    }));
  return (
    <Space direction="vertical" size={10} style={{ width: "100%" }}>
      <Input value={props.title || ""} placeholder="标题，如：开启更新提醒" onChange={(event) => patch({ ...props, title: event.target.value })} />
      <Input.TextArea rows={2} value={props.description || ""} placeholder="说明文字" onChange={(event) => patch({ ...props, description: event.target.value })} />
      <Select
        mode="multiple"
        allowClear
        value={props.templateIds || []}
        placeholder="选择订阅消息模板（留空则使用登录返回的全部模板）"
        options={options}
        onChange={(templateIds) => patch({ ...props, templateIds })}
        notFoundContent="请先在「订阅通知」中同步模板"
      />
      <Input value={props.buttonText || ""} placeholder="按钮文字" onChange={(event) => patch({ ...props, buttonText: event.target.value })} style={{ width: 240 }} />
    </Space>
  );
}

function SortableBlockCard({
  block,
  onChange,
  onRemove,
  onDuplicate,
  bindings,
  pages,
  templates,
  accountId,
}: {
  block: MiniPageBlock;
  onChange: (props: MiniPageBlockProps) => void;
  onRemove: () => void;
  onDuplicate: () => void;
  bindings: WechatAlbumBinding[];
  pages: WechatMiniPageDoc[];
  templates: WechatSubscribeTemplate[];
  accountId?: number;
}) {
  const { attributes, listeners, setNodeRef, transform, transition, isDragging } = useSortable({ id: block.id });
  const style = {
    transform: CSS.Transform.toString(transform),
    transition,
    opacity: isDragging ? 0.6 : 1,
  };
  const props = block.props;
  const images = props.images || [];
  const patch = (next: MiniPageBlockProps) => onChange({ ...props, ...next });

  return (
    <div ref={setNodeRef} style={style}>
      <Card
        size="small"
        title={
          <Space>
            <Button type="text" size="small" icon={<HolderOutlined />} {...attributes} {...listeners} style={{ cursor: "grab" }} />
            <Tag color="green">{MINI_BLOCK_LABELS[block.type]}</Tag>
          </Space>
        }
        extra={
          <Space size={4}>
            <Button size="small" icon={<CopyOutlined />} onClick={onDuplicate} />
            <Button size="small" danger icon={<DeleteOutlined />} onClick={onRemove} />
          </Space>
        }
        style={{ marginBottom: 12 }}
      >
        {block.type === "banner" ? (
          <Space direction="vertical" size={12} style={{ width: "100%" }}>
            <ImageListEditor images={images} onChange={(next) => patch({ images: next })} max={8} bindings={bindings} pages={pages} accountId={accountId} />
            <Space wrap>
              <NumberField label="高度" value={props.height} onChange={(value) => patch({ height: value })} suffix="rpx" min={120} max={900} />
              <NumberField label="切换间隔" value={props.interval} onChange={(value) => patch({ interval: value })} suffix="ms" min={1000} max={10000} />
              <Space direction="vertical" size={2}>
                <Text type="secondary" style={{ fontSize: 12 }}>自动播放</Text>
                <Switch checked={props.autoplay !== false} onChange={(checked) => patch({ autoplay: checked })} />
              </Space>
              <Space direction="vertical" size={2}>
                <Text type="secondary" style={{ fontSize: 12 }}>循环</Text>
                <Switch checked={props.circular !== false} onChange={(checked) => patch({ circular: checked })} />
              </Space>
              <Space direction="vertical" size={2}>
                <Text type="secondary" style={{ fontSize: 12 }}>指示点</Text>
                <Switch checked={props.indicatorDots !== false} onChange={(checked) => patch({ indicatorDots: checked })} />
              </Space>
            </Space>
          </Space>
        ) : null}

        {block.type === "image" ? (
          <Space direction="vertical" size={10} style={{ width: "100%" }}>
            <MiniAssetField value={props.url || ""} accountId={accountId} onChange={(url) => patch({ url })} />
            <MiniPageLinkField value={props.link || ""} bindings={bindings} pages={pages} onChange={(link) => patch({ link })} />
            <Space wrap>
              <NumberField label="高度" value={props.height} onChange={(value) => patch({ height: value })} suffix="rpx" min={0} max={1600} />
              <NumberField label="圆角" value={props.radius} onChange={(value) => patch({ radius: value })} suffix="rpx" max={80} />
              <NumberField label="外边距" value={props.padding} onChange={(value) => patch({ padding: value })} suffix="rpx" max={120} />
              <Space direction="vertical" size={2}>
                <Text type="secondary" style={{ fontSize: 12 }}>填充方式</Text>
                <Select
                  value={props.mode || "widthFix"}
                  style={{ width: 150 }}
                  onChange={(value) => patch({ mode: value })}
                  options={[
                    { value: "widthFix", label: "按宽度自适应" },
                    { value: "aspectFill", label: "裁切填充" },
                  ]}
                />
              </Space>
            </Space>
          </Space>
        ) : null}

        {block.type === "text" ? (
          <Space direction="vertical" size={10} style={{ width: "100%" }}>
            <Input.TextArea rows={4} value={props.content || ""} onChange={(event) => patch({ content: event.target.value })} />
            <Space wrap>
              <NumberField label="字号" value={props.size} onChange={(value) => patch({ size: value })} suffix="rpx" min={20} max={80} />
              <NumberField label="上下留白" value={props.padding} onChange={(value) => patch({ padding: value })} suffix="rpx" max={120} />
              <Space direction="vertical" size={2}>
                <Text type="secondary" style={{ fontSize: 12 }}>对齐</Text>
                <Select
                  value={props.align || "left"}
                  style={{ width: 110 }}
                  onChange={(value) => patch({ align: value })}
                  options={[
                    { value: "left", label: "左对齐" },
                    { value: "center", label: "居中" },
                    { value: "right", label: "右对齐" },
                  ]}
                />
              </Space>
              <Space direction="vertical" size={2}>
                <Text type="secondary" style={{ fontSize: 12 }}>字重</Text>
                <Select
                  value={props.weight || "400"}
                  style={{ width: 100 }}
                  onChange={(value) => patch({ weight: value })}
                  options={[
                    { value: "400", label: "常规" },
                    { value: "500", label: "中等" },
                    { value: "600", label: "加粗" },
                    { value: "700", label: "特粗" },
                  ]}
                />
              </Space>
              <ColorField label="文字颜色" value={props.color || DEFAULT_MINI_THEME.text} onChange={(value) => patch({ color: value })} />
            </Space>
          </Space>
        ) : null}

        {block.type === "notice" ? (
          <Space direction="vertical" size={10} style={{ width: "100%" }}>
            <Input.TextArea rows={3} value={props.text || ""} onChange={(event) => patch({ text: event.target.value })} />
            <Space wrap>
              <NumberField label="字号" value={props.size} onChange={(value) => patch({ size: value })} suffix="rpx" min={20} max={48} />
              <ColorField label="文字颜色" value={props.color || "#ff8fa3"} onChange={(value) => patch({ color: value })} />
              <ColorField label="背景颜色" value={props.background || "#2a1519"} onChange={(value) => patch({ background: value })} />
            </Space>
          </Space>
        ) : null}

        {block.type === "button" ? (
          <Space direction="vertical" size={10} style={{ width: "100%" }}>
            <Input value={props.text || ""} placeholder="按钮文字" onChange={(event) => patch({ text: event.target.value })} />
            <MiniPageLinkField label="跳转行为" value={props.link || ""} bindings={bindings} pages={pages} onChange={(link) => patch({ link })} />
            <Space wrap>
              <NumberField label="字号" value={props.size} onChange={(value) => patch({ size: value })} suffix="rpx" min={20} max={48} />
              <NumberField label="圆角" value={props.radius} onChange={(value) => patch({ radius: value })} suffix="rpx" max={999} />
              <NumberField label="上下留白" value={props.padding} onChange={(value) => patch({ padding: value })} suffix="rpx" max={80} />
              <ColorField label="背景颜色" value={props.background || DEFAULT_MINI_THEME.primary} onChange={(value) => patch({ background: value })} />
              <ColorField label="文字颜色" value={props.color || "#ffffff"} onChange={(value) => patch({ color: value })} />
            </Space>
          </Space>
        ) : null}

        {block.type === "albums" ? (
          <Space wrap>
            <Space direction="vertical" size={2}>
              <Text type="secondary" style={{ fontSize: 12 }}>标题</Text>
              <Input value={props.title || ""} placeholder="留空则不显示标题" onChange={(event) => patch({ title: event.target.value })} style={{ width: 240 }} />
            </Space>
            <NumberField label="标题字号" value={props.titleSize ?? 34} onChange={(value) => patch({ titleSize: value })} suffix="rpx" min={20} max={60} />
            <ColorField label="标题颜色" value={props.titleColor || DEFAULT_MINI_THEME.text} onChange={(value) => patch({ titleColor: value })} />
          </Space>
        ) : null}

        {block.type === "grid" ? (
          <Space direction="vertical" size={10} style={{ width: "100%" }}>
            <ImageListEditor images={images} onChange={(next) => patch({ images: next })} max={12} bindings={bindings} pages={pages} accountId={accountId} />
            <Space wrap>
              <NumberField label="列数" value={props.columns} onChange={(value) => patch({ columns: value })} min={2} max={4} />
              <NumberField label="图片高度" value={props.height} onChange={(value) => patch({ height: value })} suffix="rpx" min={80} max={600} />
              <NumberField label="间距" value={props.gap} onChange={(value) => patch({ gap: value })} suffix="rpx" max={32} />
              <NumberField label="圆角" value={props.radius} onChange={(value) => patch({ radius: value })} suffix="rpx" max={80} />
            </Space>
          </Space>
        ) : null}

        {block.type === "divider" ? (
          <Space wrap>
            <NumberField label="高度" value={props.height} onChange={(value) => patch({ height: value })} suffix="rpx" min={1} max={20} />
            <NumberField label="上下留白" value={props.margin} onChange={(value) => patch({ margin: value })} suffix="rpx" max={120} />
            <ColorField label="线条颜色" value={props.color || "#333333"} onChange={(value) => patch({ color: value })} />
          </Space>
        ) : null}

        {block.type === "spacer" ? (
          <NumberField label="高度" value={props.height} onChange={(value) => patch({ height: value })} suffix="rpx" min={8} max={400} />
        ) : null}

        {block.type === "subscribe" ? (
          <StackSubscribeEditor props={props} templates={templates} patch={patch} />
        ) : null}

        {block.type === "video" ? (
          <Space direction="vertical" size={10} style={{ width: "100%" }}>
            <MiniAssetField value={props.src || ""} accountId={accountId} mediaType="video" placeholder="视频地址 https://..." onChange={(src) => patch({ src })} />
            <MiniAssetField value={props.poster || ""} accountId={accountId} placeholder="封面图 https://..." onChange={(poster) => patch({ poster })} />
            <Space wrap>
              <NumberField label="高度" value={props.height} onChange={(value) => patch({ height: value })} suffix="rpx" min={180} max={900} />
              <NumberField label="圆角" value={props.radius} onChange={(value) => patch({ radius: value })} suffix="rpx" max={80} />
              <NumberField label="外边距" value={props.padding} onChange={(value) => patch({ padding: value })} suffix="rpx" max={120} />
            </Space>
          </Space>
        ) : null}

        {block.type === "ad" ? (
          <Space direction="vertical" size={10} style={{ width: "100%" }}>
            <MiniAdField value={props.adUnitId || ""} onChange={(adUnitId) => patch({ adUnitId })} />
            <Space wrap>
              <Space direction="vertical" size={2}>
                <Text type="secondary" style={{ fontSize: 12 }}>广告类型</Text>
                <Select
                  value={props.adType || "banner"}
                  style={{ width: 150 }}
                  onChange={(adType) => patch({ adType })}
                  options={[
                    { value: "banner", label: "Banner" },
                    { value: "grid", label: "格子广告" },
                    { value: "video", label: "视频贴片" },
                  ]}
                />
              </Space>
              <Space direction="vertical" size={2}>
                <Text type="secondary" style={{ fontSize: 12 }}>主题</Text>
                <Select
                  value={props.adTheme || ""}
                  style={{ width: 120 }}
                  onChange={(adTheme) => patch({ adTheme })}
                  options={[
                    { value: "", label: "跟随系统" },
                    { value: "light", label: "浅色" },
                    { value: "dark", label: "深色" },
                  ]}
                />
              </Space>
              <NumberField label="外边距" value={props.padding} onChange={(value) => patch({ padding: value })} suffix="rpx" max={120} />
            </Space>
          </Space>
        ) : null}

        {block.type === "rich_text" ? (
          <Space direction="vertical" size={10} style={{ width: "100%" }}>
            <Input.TextArea rows={8} value={props.html || ""} placeholder="输入 HTML，小程序 rich-text 支持基础标签" onChange={(event) => patch({ html: event.target.value })} />
            <Space wrap>
              <NumberField label="字号" value={props.size} onChange={(value) => patch({ size: value })} suffix="rpx" min={20} max={48} />
              <NumberField label="内边距" value={props.padding} onChange={(value) => patch({ padding: value })} suffix="rpx" max={120} />
              <ColorField label="文字颜色" value={props.color || DEFAULT_MINI_THEME.text} onChange={(value) => patch({ color: value })} />
            </Space>
          </Space>
        ) : null}
      </Card>
    </div>
  );
}

function rpx(value: number): number {
  return Math.max(0, Math.round(value / 2));
}

function MiniPreview({ config }: { config: MiniPageDraftConfig }) {
  const theme = { ...DEFAULT_MINI_THEME, ...(config.theme || {}) };
  const hasSubscribeBlock = config.components.some((block) => block.type === "subscribe");
  return (
    <div style={{ width: 375, margin: "0 auto", border: "10px solid #1f1f1f", borderRadius: 36, background: theme.background, color: theme.text, overflow: "hidden", boxShadow: "0 18px 48px rgba(0,0,0,0.28)" }}>
      <div style={{ height: 24, display: "flex", alignItems: "center", justifyContent: "space-between", padding: "0 18px", fontSize: 10, color: theme.text }}>
        <span>9:41</span>
        <span>●●●</span>
      </div>
      <div style={{ height: 42, display: "flex", alignItems: "center", justifyContent: "center", fontSize: 15, fontWeight: 600 }}>
        {config.title || "相册"}
      </div>
      <div style={{ height: 600, overflowY: "auto", background: theme.background }}>
        {hasSubscribeBlock ? null : (
          <div style={{ margin: 12, padding: "10px 12px", borderRadius: 8, background: theme.card }}>
            <div style={{ fontSize: 13 }}>开启通知提醒</div>
            <div style={{ fontSize: 10, color: theme.muted, marginTop: 4 }}>相册更新与访问提醒可第一时间收到</div>
            <div style={{ marginTop: 8, height: 28, borderRadius: 999, background: theme.primary, color: "#fff", display: "grid", placeItems: "center", fontSize: 12 }}>开启</div>
          </div>
        )}
        {config.components.length ? (
          config.components.map((block) => <PreviewBlock key={block.id} block={block} theme={theme} />)
        ) : (
          <div style={{ margin: 12, padding: 24, borderRadius: 8, background: theme.card, color: theme.muted, fontSize: 12, textAlign: "center" }}>页面还没有组件</div>
        )}
      </div>
    </div>
  );
}

function PreviewBlock({ block, theme }: { block: MiniPageBlock; theme: Record<string, string> }) {
  const props = block.props;

  if (block.type === "banner") {
    const image = (props.images || [])[0];
    return (
      <div>
        {image?.url ? (
          <img src={image.url} alt="轮播图" style={{ width: "100%", height: rpx(props.height || 320), objectFit: "cover", display: "block" }} />
        ) : (
          <div style={{ height: rpx(props.height || 320), background: theme.card, display: "grid", placeItems: "center", color: theme.muted, fontSize: 12 }}>轮播图</div>
        )}
      </div>
    );
  }

  if (block.type === "image") {
    return (
      <div style={{ padding: rpx(props.padding ?? 24) }}>
        {props.url ? (
          <img src={props.url} alt="单图" style={{ width: "100%", height: props.height ? rpx(props.height) : "auto", objectFit: "cover", borderRadius: rpx(props.radius ?? 16), display: "block" }} />
        ) : (
          <div style={{ height: 120, background: theme.card, borderRadius: rpx(props.radius ?? 16), display: "grid", placeItems: "center", color: theme.muted, fontSize: 12 }}>单图</div>
        )}
      </div>
    );
  }

  if (block.type === "text") {
    return (
      <div style={{ padding: `${rpx(props.padding ?? 20)}px 12px`, fontSize: rpx(props.size ?? 30), color: props.color || theme.text, textAlign: props.align || "left", fontWeight: Number(props.weight || 400), lineHeight: 1.65, whiteSpace: "pre-wrap" }}>
        {props.content || ""}
      </div>
    );
  }

  if (block.type === "notice") {
    return (
      <div style={{ margin: "0 12px 12px", padding: "11px 14px", borderRadius: 8, background: props.background || "rgba(255,45,85,0.12)", color: props.color || "#ff8fa3", fontSize: rpx(props.size ?? 26), lineHeight: 1.6, whiteSpace: "pre-wrap" }}>
        {props.text || ""}
      </div>
    );
  }

  if (block.type === "button") {
    return (
      <div style={{ padding: `${rpx(props.padding ?? 16)}px 12px` }}>
        <div style={{ height: 42, borderRadius: rpx(props.radius ?? 999), background: props.background || theme.primary, color: props.color || "#fff", display: "grid", placeItems: "center", fontSize: rpx(props.size ?? 30) }}>{props.text || "按钮"}</div>
      </div>
    );
  }

  if (block.type === "albums") {
    return (
      <div>
        {props.title ? <div style={{ padding: "12px 12px 0", fontSize: rpx(props.titleSize ?? 34), fontWeight: 600, color: props.titleColor || theme.text }}>{props.title}</div> : null}
        {[
          { name: "旅行记录", account: "爱特控", unlocked: false },
          { name: "产品展示", account: "爱特控", unlocked: true },
        ].map((album) => (
          <div key={album.name} style={{ margin: 12, padding: 16, borderRadius: 8, background: theme.card }}>
            <div style={{ fontSize: 16 }}>{album.name}</div>
            <div style={{ marginTop: 4, fontSize: 13, color: theme.muted }}>{album.account} · {album.unlocked ? "今日已解锁" : "观看广告解锁"}</div>
            <div style={{ marginTop: 8, fontSize: 13, color: theme.muted }}>{album.unlocked ? "点击打开相册" : "点击进入解锁页"}</div>
          </div>
        ))}
      </div>
    );
  }

  if (block.type === "grid") {
    const columns = Math.min(4, Math.max(2, props.columns || 3));
    return (
      <div style={{ display: "flex", flexWrap: "wrap", padding: rpx(props.padding ?? 16) }}>
        {(props.images || []).map((image, index) => (
          <div key={`${image.url}-${index}`} style={{ width: `${100 / columns}%`, padding: rpx(props.gap ?? 8) / 2, boxSizing: "border-box" }}>
            {image.url ? (
              <img src={image.url} alt={`宫格 ${index + 1}`} style={{ width: "100%", height: rpx(props.height ?? 220), objectFit: "cover", borderRadius: rpx(props.radius ?? 12), display: "block" }} />
            ) : (
              <div style={{ height: rpx(props.height ?? 220), background: theme.card, borderRadius: rpx(props.radius ?? 12), display: "grid", placeItems: "center", color: theme.muted, fontSize: 10 }}>图 {index + 1}</div>
            )}
          </div>
        ))}
      </div>
    );
  }

  if (block.type === "divider") {
    return (
      <div style={{ padding: `${rpx(props.margin ?? 20)}px 12px` }}>
        <div style={{ height: Math.max(1, rpx(props.height ?? 1)), background: props.color || "rgba(255,255,255,0.12)" }} />
      </div>
    );
  }

  if (block.type === "spacer") {
    return <div style={{ height: rpx(props.height ?? 32) }} />;
  }

  if (block.type === "video") {
    return (
      <div style={{ padding: rpx(props.padding ?? 24) }}>
        <div style={{ height: rpx(props.height ?? 420), borderRadius: rpx(props.radius ?? 16), background: "#000", color: theme.muted, display: "grid", placeItems: "center", fontSize: 12 }}>
          {props.poster ? <img src={props.poster} alt="视频封面" style={{ width: "100%", height: "100%", objectFit: "cover", borderRadius: rpx(props.radius ?? 16) }} /> : "视频"}
        </div>
      </div>
    );
  }

  if (block.type === "rich_text") {
    return (
      <div style={{ padding: rpx(props.padding ?? 24), color: props.color || theme.text, fontSize: rpx(props.size ?? 28), lineHeight: 1.75, whiteSpace: "pre-wrap" }}>
        {props.html || ""}
      </div>
    );
  }

  if (block.type === "subscribe") {
    return (
      <div style={{ margin: 12, padding: 16, borderRadius: 8, background: theme.card }}>
        <div style={{ fontSize: 15 }}>{props.title || "开启更新提醒"}</div>
        <div style={{ marginTop: 4, fontSize: 11, color: theme.muted }}>{props.description || "相册更新与访问提醒可第一时间收到"}</div>
        <div style={{ marginTop: 10, height: 34, borderRadius: 999, background: theme.primary, color: "#fff", display: "grid", placeItems: "center", fontSize: 13 }}>
          {props.buttonText || "开启通知"}
        </div>
      </div>
    );
  }

  return null;
}

export function WechatMiniPageEditorPage() {
  const navigate = useNavigate();
  const [accounts, setAccounts] = useState<WechatAccount[]>([]);
  const [accountId, setAccountId] = useState<number>();
  const [doc, setDoc] = useState<WechatMiniPageDoc | null>(null);
  const [config, setConfig] = useState<MiniPageDraftConfig>(ensureMiniPageDraft({}));
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [publishing, setPublishing] = useState(false);
  const [versions, setVersions] = useState<WechatMiniPageVersion[]>([]);
  const [versionsOpen, setVersionsOpen] = useState(false);
  const [bindings, setBindings] = useState<WechatAlbumBinding[]>([]);
  const [pageKey, setPageKey] = useState("home");
  const [pages, setPages] = useState<WechatMiniPageDoc[]>([]);
  const [templates, setTemplates] = useState<WechatSubscribeTemplate[]>([]);
  const [createOpen, setCreateOpen] = useState(false);
  const [newPageKey, setNewPageKey] = useState("");
  const [newPageTitle, setNewPageTitle] = useState("");
  const [creating, setCreating] = useState(false);
  const [accessMode, setAccessMode] = useState<"public" | "login" | "grant">("public");
  const [accessOpen, setAccessOpen] = useState(false);
  const [accessLoading, setAccessLoading] = useState(false);
  const [accessSaving, setAccessSaving] = useState(false);
  const [accessData, setAccessData] = useState<WechatMiniPageAccess | null>(null);
  const [accessKeyword, setAccessKeyword] = useState("");
  const [accessPage, setAccessPage] = useState(1);
  const [accessSelected, setAccessSelected] = useState<number[]>([]);

  const dirty = useMemo(() => {
    if (!doc) return false;
    return JSON.stringify(config) !== JSON.stringify(ensureMiniPageDraft(doc.draft_config));
  }, [config, doc]);

  const sensors = useSensors(useSensor(PointerSensor, { activationConstraint: { distance: 6 } }));

  useEffect(() => {
    void fetchWechatAccounts({ include_mini: true }).then(({ items }) => {
      const list = items.filter((item) => item.account_type === "mini" && item.enabled);
      setAccounts(list);
      if (list.length) setAccountId(list[0].id);
    });
    void fetchWechatAlbumBindings({ enabled: true })
      .then(({ items }) => setBindings(items))
      .catch(() => setBindings([]));
  }, []);

  useEffect(() => {
    if (!accountId) return;
    void fetchWechatSubscribeTemplates({ channel: "mini" })
      .then(({ items }) => setTemplates(items))
      .catch(() => setTemplates([]));
  }, [accountId]);

  const load = async (nextAccountId = accountId, nextPageKey = pageKey) => {
    if (!nextAccountId) return;
    setLoading(true);
    try {
      const pageList = await fetchWechatMiniPages(nextAccountId);
      setPages(pageList.items);
      const target = pageList.items.some((item) => item.page_key === nextPageKey) ? nextPageKey : "home";
      if (target !== nextPageKey) {
        setPageKey(target);
        return;
      }
      const data = await fetchWechatMiniPage(nextAccountId, target);
      setDoc(data);
      setAccessMode(data.access_mode || "public");
      setAccessData(null);
      setAccessSelected([]);
      setConfig(ensureMiniPageDraft(data.draft_config));
    } catch (error) {
      message.error(error instanceof Error ? error.message : "加载装修配置失败");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (accountId) void load(accountId, pageKey);
  }, [accountId, pageKey]);

  const createPage = async () => {
    if (!accountId) return;
    const key = newPageKey.trim().toLowerCase();
    if (!/^[a-z][a-z0-9_]{1,30}$/.test(key)) {
      message.warning("页面标识需为 2-31 位小写字母、数字或下划线，并以字母开头");
      return;
    }
    if (pages.some((item) => item.page_key === key)) {
      message.warning("页面标识已存在");
      return;
    }
    setCreating(true);
    try {
      const created = await fetchWechatMiniPage(accountId, key);
      const draft = ensureMiniPageDraft(created.draft_config);
      draft.title = newPageTitle.trim() || key;
      const saved = await saveWechatMiniPage(accountId, key, draft);
      setPages((current) => [...current.filter((item) => item.page_key !== key), saved]);
      setCreateOpen(false);
      setNewPageKey("");
      setNewPageTitle("");
      setPageKey(key);
      message.success("页面已创建，保存并发布后即可从小程序跳转");
    } catch (error) {
      message.error(error instanceof Error ? error.message : "创建页面失败");
    } finally {
      setCreating(false);
    }
  };

  const patchConfig = (patch: Partial<MiniPageDraftConfig>) => {
    setConfig((current) => ({ ...current, ...patch }));
  };

  const patchBlock = (blockId: string, props: MiniPageBlockProps) => {
    setConfig((current) => ({
      ...current,
      components: current.components.map((block) => (block.id === blockId ? { ...block, props } : block)),
    }));
  };

  const removeBlock = (blockId: string) => {
    setConfig((current) => ({ ...current, components: current.components.filter((block) => block.id !== blockId) }));
  };

  const duplicateBlock = (blockId: string) => {
    setConfig((current) => {
      const index = current.components.findIndex((block) => block.id === blockId);
      if (index < 0) return current;
      const source = current.components[index];
      const copy: MiniPageBlock = {
        ...source,
        id: createMiniPageBlock(source.type).id,
        props: JSON.parse(JSON.stringify(source.props)),
      };
      const next = [...current.components];
      next.splice(index + 1, 0, copy);
      return { ...current, components: next };
    });
  };

  const addBlock = (type: MiniPageBlockType) => {
    setConfig((current) => ({ ...current, components: [...current.components, createMiniPageBlock(type)] }));
  };

  const handleDragEnd = (event: DragEndEvent) => {
    const { active, over } = event;
    if (!over || active.id === over.id) return;
    setConfig((current) => {
      const oldIndex = current.components.findIndex((block) => block.id === active.id);
      const newIndex = current.components.findIndex((block) => block.id === over.id);
      if (oldIndex < 0 || newIndex < 0) return current;
      return { ...current, components: arrayMove(current.components, oldIndex, newIndex) };
    });
  };

  const save = async () => {
    if (!accountId) return null;
    setSaving(true);
    try {
      const data = await saveWechatMiniPage(accountId, pageKey, config);
      setDoc(data);
      setConfig(ensureMiniPageDraft(data.draft_config));
      message.success("草稿已保存");
      return data;
    } catch (error) {
      message.error(error instanceof Error ? error.message : "保存失败");
      return null;
    } finally {
      setSaving(false);
    }
  };

  const publish = async () => {
    if (!accountId) return;
    if (!config.components.length) {
      message.warning("至少添加一个组件后再发布");
      return;
    }
    setPublishing(true);
    try {
      const saved = await saveWechatMiniPage(accountId, pageKey, config);
      setDoc(saved);
      const data = await publishWechatMiniPage(accountId, pageKey, `发布 v${saved.published_version + 1}`);
      setDoc(data);
      setConfig(ensureMiniPageDraft(data.draft_config));
      message.success(`已发布 v${data.published_version}`);
    } catch (error) {
      message.error(error instanceof Error ? error.message : "发布失败");
    } finally {
      setPublishing(false);
    }
  };

  const loadAccess = async (nextPage = 1, keyword = accessKeyword) => {
    if (!accountId) return;
    setAccessLoading(true);
    try {
      const data = await fetchWechatMiniPageAccess(accountId, pageKey, {
        keyword,
        page: nextPage,
        page_size: 20,
      });
      setAccessData(data);
      setAccessPage(data.page);
      setAccessSelected((current) => {
        if (nextPage === 1 && !keyword) return data.granted_user_ids;
        return Array.from(new Set([...current, ...data.granted_user_ids]));
      });
    } catch (error) {
      message.error(error instanceof Error ? error.message : "加载授权用户失败");
    } finally {
      setAccessLoading(false);
    }
  };

  const openAccess = async () => {
    setAccessOpen(true);
    setAccessKeyword("");
    await loadAccess(1, "");
  };

  const toggleAccessUser = (userId: number) => {
    setAccessSelected((current) =>
      current.includes(userId)
        ? current.filter((item) => item !== userId)
        : [...current, userId]
    );
  };

  const saveAccess = async () => {
    if (!accountId) return;
    setAccessSaving(true);
    try {
      const data = await saveWechatMiniPageAccess(accountId, pageKey, {
        mode: accessMode,
        user_ids: accessSelected,
      });
      setDoc(data);
      setPages((current) =>
        current.map((item) => (item.page_key === data.page_key ? data : item))
      );
      const page = accessData ? await fetchWechatMiniPageAccess(accountId, pageKey, { page: accessPage, page_size: 20 }) : null;
      if (page) {
        setAccessData(page);
        setAccessSelected(page.granted_user_ids);
      }
      message.success("页面授权已保存");
      setAccessOpen(false);
    } catch (error) {
      message.error(error instanceof Error ? error.message : "保存授权失败");
    } finally {
      setAccessSaving(false);
    }
  };

  const openVersions = async () => {
    if (!accountId) return;
    try {
      const data = await fetchWechatMiniPageVersions(accountId, pageKey);
      setVersions(data.items);
      setVersionsOpen(true);
    } catch (error) {
      message.error(error instanceof Error ? error.message : "加载版本失败");
    }
  };

  const restore = async (versionId: number) => {
    if (!accountId) return;
    try {
      const data = await restoreWechatMiniPageVersion(accountId, pageKey, versionId);
      setDoc(data);
      setConfig(ensureMiniPageDraft(data.draft_config));
      setVersionsOpen(false);
      message.success("历史版本已恢复到草稿，确认后请重新发布");
    } catch (error) {
      message.error(error instanceof Error ? error.message : "恢复失败");
    }
  };

  if (!accounts.length) {
    return (
      <Card>
        <Alert
          type="warning"
          showIcon
          message="还没有可用的小程序账号"
          description="请先在账号绑定里新增小程序账号并启用，再回来装修首页。"
          action={<Button type="primary" onClick={() => navigate("/wechat/accounts")}>去绑定</Button>}
        />
      </Card>
    );
  }

  return (
    <Space direction="vertical" size="middle" style={{ width: "100%" }}>
      <Card>
        <Row gutter={[16, 12]} align="middle">
          <Col flex="auto">
            <Space align="center" wrap>
              <Button icon={<ArrowLeftOutlined />} onClick={() => navigate("/wechat/miniprogram")}>返回</Button>
              <Title level={4} style={{ margin: 0 }}>小程序装修</Title>
              <Select
                style={{ width: 220 }}
                value={accountId}
                onChange={(value) => setAccountId(value)}
                options={accounts.map((account) => ({ value: account.id, label: `${account.name || "小程序"} (${account.app_id})` }))}
              />
              <Select
                style={{ width: 190 }}
                value={pageKey}
                onChange={(value) => setPageKey(value)}
                options={pages.map((item) => ({ value: item.page_key, label: `${item.title || item.page_key} (${item.page_key})` }))}
                placeholder="选择页面"
              />
              <Button icon={<PlusOutlined />} onClick={() => setCreateOpen(true)}>新建页面</Button>
              {doc ? <Tag color={doc.published_version ? "green" : "default"}>线上 v{doc.published_version}</Tag> : null}
              {dirty ? <Tag color="orange">有未保存修改</Tag> : <Tag>已同步</Tag>}
            </Space>
          </Col>
          <Col>
            <Space wrap>
              <Button icon={<ReloadOutlined />} onClick={() => void load()}>刷新</Button>
              <Button icon={<HistoryOutlined />} onClick={() => void openVersions()}>版本历史</Button>
              <Button icon={<SaveOutlined />} loading={saving} onClick={() => void save()}>保存草稿</Button>
              <Button type="primary" icon={<SendOutlined />} loading={publishing} onClick={() => void publish()}>发布</Button>
            </Space>
          </Col>
        </Row>
      </Card>

      <Spin spinning={loading}>
        <Row gutter={[16, 16]} align="top">
          <Col xs={24} xl={4}>
            <Card size="small" title="组件库" style={{ position: "sticky", top: 84 }}>
              <Space direction="vertical" size={6} style={{ width: "100%" }}>
                {PALETTE.map((item) => (
                  <Button key={item.type} block onClick={() => addBlock(item.type)} style={{ textAlign: "left", height: 40 }}>
                    <Space>
                      <PlusOutlined />
                      <span>{MINI_BLOCK_LABELS[item.type]}</span>
                      <Text type="secondary" style={{ fontSize: 11 }}>{item.hint}</Text>
                    </Space>
                  </Button>
                ))}
              </Space>
            </Card>
          </Col>

          <Col xs={24} xl={12}>
            <Card size="small" title="页面设置" style={{ marginBottom: 16 }}>
              <Space direction="vertical" size={12} style={{ width: "100%" }}>
                <Alert
                  type="info"
                  showIcon
                  message={
                    pageKey === "home"
                      ? "首页路径为 /pages/index/index。"
                      : `当前页面标识：${pageKey}，页面路径为 /pages/diy/diy?pageKey=${pageKey}。`
                  }
                />
                <Alert
                  type="info"
                  showIcon
                  message="跳转支持打开相册、小程序页面、外部网页和自定义路径；相册需先在账号绑定中添加。图片可直接上传，上传后会生成小程序可访问的 https 地址。"
                />
                <Alert
                  type="warning"
                  showIcon
                  message="保存草稿不会改变线上页面，点击「发布」后小程序才会加载新的装修。"
                />
                <div>
                  <Text type="secondary" style={{ fontSize: 12 }}>页面标题</Text>
                  <Input value={config.title} maxLength={64} onChange={(event) => patchConfig({ title: event.target.value })} />
                </div>
                <div>
                  <Text type="secondary" style={{ fontSize: 12 }}>访问权限</Text>
                  <Space wrap>
                    <Select
                      style={{ width: 220 }}
                      value={accessMode}
                      onChange={(value) => setAccessMode(value)}
                      options={[
                        { value: "public", label: "公开访问" },
                        { value: "login", label: "登录后访问" },
                        { value: "grant", label: "指定用户授权" },
                      ]}
                    />
                    {accessMode === "grant" ? (
                      <Button onClick={() => void openAccess()}>管理授权用户</Button>
                    ) : null}
                    {accessMode !== (doc?.access_mode || "public") ? (
                      <Button type="primary" loading={accessSaving} onClick={() => void saveAccess()}>
                        保存权限
                      </Button>
                    ) : null}
                  </Space>
                  <Paragraph type="secondary" style={{ margin: "6px 0 0", fontSize: 12 }}>
                    公开访问无需登录；登录后访问要求小程序已登录；指定用户授权仅对勾选的微信用户开放。
                  </Paragraph>
                </div>
                <Space wrap>
                  <ColorField label="页面背景" value={config.theme.background || DEFAULT_MINI_THEME.background} onChange={(value) => patchConfig({ theme: { ...config.theme, background: value } })} />
                  <ColorField label="正文颜色" value={config.theme.text || DEFAULT_MINI_THEME.text} onChange={(value) => patchConfig({ theme: { ...config.theme, text: value } })} />
                  <ColorField label="辅助文字" value={config.theme.muted || DEFAULT_MINI_THEME.muted} onChange={(value) => patchConfig({ theme: { ...config.theme, muted: value } })} />
                  <ColorField label="卡片背景" value={config.theme.card || DEFAULT_MINI_THEME.card} onChange={(value) => patchConfig({ theme: { ...config.theme, card: value } })} />
                  <ColorField label="主题色" value={config.theme.primary || DEFAULT_MINI_THEME.primary} onChange={(value) => patchConfig({ theme: { ...config.theme, primary: value } })} />
                </Space>
              </Space>
            </Card>

            <Card
              size="small"
              title={`页面组件 (${config.components.length})`}
              extra={<Text type="secondary" style={{ fontSize: 12 }}>拖动左侧手柄排序</Text>}
            >
              {config.components.length ? (
                <DndContext sensors={sensors} collisionDetection={closestCenter} onDragEnd={handleDragEnd}>
                  <SortableContext items={config.components.map((block) => block.id)} strategy={verticalListSortingStrategy}>
                    {config.components.map((block) => (
                      <SortableBlockCard
                        key={block.id}
                        block={block}
                        onChange={(props) => patchBlock(block.id, props)}
                        onRemove={() => removeBlock(block.id)}
                        onDuplicate={() => duplicateBlock(block.id)}
                        bindings={bindings}
                        pages={pages}
                        templates={templates}
                        accountId={accountId}
                      />
                    ))}
                  </SortableContext>
                </DndContext>
              ) : (
                <Empty description="从左侧组件库添加第一个组件" />
              )}
            </Card>
          </Col>

          <Col xs={24} xl={8}>
            <Card size="small" title={<Space><MobileOutlined />实时预览</Space>} style={{ position: "sticky", top: 84 }}>
              <Paragraph type="secondary" style={{ marginTop: -4, fontSize: 12 }}>
                预览按 375px 手机宽度渲染，实际效果以微信小程序为准。
              </Paragraph>
              <MiniPreview config={config} />
            </Card>
          </Col>
        </Row>
      </Spin>

      <Drawer title="版本历史" open={versionsOpen} onClose={() => setVersionsOpen(false)} width={420}>
        <List
          dataSource={versions}
          locale={{ emptyText: "还没有发布记录" }}
          renderItem={(item) => (
            <List.Item
              actions={[
                <Button key="restore" size="small" onClick={() => void restore(item.id)}>恢复到草稿</Button>,
              ]}
            >
              <List.Item.Meta
                title={<Space><Tag color="green">v{item.version}</Tag><Text>{item.note || "发布"}</Text></Space>}
                description={item.created_at ? formatDateTime(item.created_at) : ""}
              />
            </List.Item>
          )}
        />
      </Drawer>

      <Drawer
        title={`授权用户 · ${pageKey}`}
        open={accessOpen}
        onClose={() => setAccessOpen(false)}
        width={560}
        extra={<Button type="primary" loading={accessSaving} onClick={() => void saveAccess()}>保存授权</Button>}
      >
        <Space direction="vertical" size={12} style={{ width: "100%" }}>
          <Alert
            type="info"
            showIcon
            message={`当前模式：${accessMode === "grant" ? "指定用户授权" : accessMode === "login" ? "登录后访问" : "公开访问"}`}
            description="勾选可访问该页面的微信用户；未勾选的用户打开页面会看到无权限提示。"
          />
          <Input.Search
            allowClear
            placeholder="按 unionid 或 openid 哈希搜索"
            onSearch={(value) => { setAccessKeyword(value); void loadAccess(1, value); }}
          />
          <Spin spinning={accessLoading}>
            <List
              dataSource={accessData?.items || []}
              locale={{ emptyText: "暂无小程序用户" }}
              renderItem={(item) => (
                <List.Item
                  actions={[
                    <Switch
                      key="grant"
                      checked={accessSelected.includes(item.id)}
                      onChange={() => toggleAccessUser(item.id)}
                    />,
                  ]}
                >
                  <List.Item.Meta
                    title={<Space><Text strong>{item.subject}</Text>{item.unionid_bound ? <Tag color="green">unionid</Tag> : null}</Space>}
                    description={`登录 ${item.login_count} 次 · ${item.last_login_at ? formatDateTime(item.last_login_at) : "未记录"}`}
                  />
                </List.Item>
              )}
            />
          </Spin>
          <div style={{ textAlign: "right" }}>
            <Button
              disabled={(accessData?.page || 1) <= 1}
              onClick={() => void loadAccess(accessPage - 1)}
            >
              上一页
            </Button>
            <Button
              style={{ marginLeft: 8 }}
              disabled={!accessData || accessData.page * accessData.page_size >= accessData.total}
              onClick={() => void loadAccess(accessPage + 1)}
            >
              下一页
            </Button>
          </div>
        </Space>
      </Drawer>

      <Modal
        title="新建万能页面"
        open={createOpen}
        confirmLoading={creating}
        onCancel={() => setCreateOpen(false)}
        onOk={() => void createPage()}
        okText="创建"
      >
        <Space direction="vertical" size={12} style={{ width: "100%" }}>
          <div>
            <Text type="secondary" style={{ fontSize: 12 }}>页面标识（用于路径与跳转）</Text>
            <Input value={newPageKey} placeholder="如：about、notice_2026" onChange={(event) => setNewPageKey(event.target.value)} />
          </div>
          <div>
            <Text type="secondary" style={{ fontSize: 12 }}>页面标题</Text>
            <Input value={newPageTitle} placeholder="如：关于我们" onChange={(event) => setNewPageTitle(event.target.value)} />
          </div>
          <Text type="secondary" style={{ fontSize: 12 }}>创建后可在组件中使用「万能页面」跳转，保存并发布后生效。</Text>
        </Space>
      </Modal>
    </Space>
  );
}
