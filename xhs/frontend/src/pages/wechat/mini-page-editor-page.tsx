import {
  Alert,
  Avatar,
  Button,
  Card,
  Checkbox,
  Col,
  Divider,
  Drawer,
  Empty,
  Image,
  Input,
  InputNumber,
  List,
  Modal,
  Popconfirm,
  Row,
  Segmented,
  Select,
  Space,
  Spin,
  Switch,
  Table,
  Tabs,
  Tag,
  Tooltip,
  Typography,
  message,
} from "antd";
import {
  ArrowLeftOutlined,
  CopyOutlined,
  DownOutlined,
  RightOutlined,
  DeleteOutlined,
  HolderOutlined,
  HomeOutlined,
  PlusOutlined,
  ZoomInOutlined,
  ReloadOutlined,
  SendOutlined,
  SaveOutlined,
  HistoryOutlined,
  MobileOutlined,
  PictureOutlined,
  UploadOutlined,
  UserOutlined,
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
import { Fragment, useEffect, useId, useMemo, useRef, useState, type CSSProperties, type MouseEvent as ReactMouseEvent, type ReactNode } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";

import { WechatMiniUiPage } from "./mini-ui-page";

import {
  fetchWechatAccounts,
  fetchMiniOpsBindings,
  fetchWechatAlbumBindings,
  fetchWechatMiniPage,
  fetchWechatMiniPageAccess,
  fetchWechatMiniPages,
  fetchWechatMiniPageVersions,
  fetchWechatMiniGroups,
  fetchWechatMiniAds,
  fetchWechatMiniReviewVersion,
  fetchWechatMiniTabBar,
  fetchWechatSubscribeTemplates,
  publishWechatMiniPage,
  restoreWechatMiniPageVersion,
  saveWechatMiniPage,
  saveWechatMiniPageAccess,
  saveWechatMiniReviewVersion,
  saveWechatMiniTabBar,
  deleteWechatMiniPage,
  uploadWechatMiniAsset,
  type MiniOpsBinding,
} from "../../lib/api";
import { formatDateTime } from "../../lib/datetime";
import type {
  WechatAccount,
  WechatAlbumBinding,
  WechatMiniPageAccess,
  WechatMiniPageDoc,
  WechatMiniPageVersion,
  WechatMiniAd,
  WechatMiniTabConfig,
  WechatMiniTabItem,
  WechatSubscribeTemplate,
} from "../../types";
import { MiniPageLinkField } from "../../components/wechat/mini-page-link-field";
import { RichTextEditor } from "../../components/wechat/rich-text-editor";
import { sanitizeRichHtml } from "../../lib/rich-text";
import { MiniMediaPicker, type MiniMediaType } from "../../components/wechat/mini-media-picker";
import {
  DEFAULT_MINI_THEME,
  MINI_BLOCK_LABELS,
  MINI_SERVICE_ITEMS,
  MINI_SERVICE_KEYS,
  resolveMiniTheme,
  createMiniPageBlock,
  newBlockId,
  ensureMiniPageDraft,
  type MiniPageBlock,
  type MiniPageBlockPermission,
  type MiniPageBlockProps,
  type MiniPageBlockType,
  type MiniPageDraftConfig,
  type MiniPageImage,
  type MiniNavItem,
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
  { type: "rich_text", hint: "可视化排版" },
  { type: "subscribe", hint: "一次订阅授权" },
  { type: "services", hint: "我的页面同款" },
  { type: "card", hint: "图片加说明" },
  { type: "nav", hint: "入口聚合" },
  { type: "search", hint: "相册搜索" },
  { type: "profile", hint: "头像昵称" },
  { type: "tabs", hint: "多标签切换" },
  { type: "columns", hint: "左右分栏" },
  { type: "reader", hint: "App 在线阅读" },
];

const CONTAINER_CHILD_TYPES: MiniPageBlockType[] = [
  "banner",
  "image",
  "text",
  "notice",
  "button",
  "albums",
  "grid",
  "divider",
  "spacer",
  "video",
  "ad",
  "rich_text",
  "subscribe",
  "services",
  "card",
  "nav",
  "search",
  "profile",
];

// Old drafts may still hold unsanitized rich_text.html; clean once before saving.
function sanitizeDraftConfig(config: MiniPageDraftConfig): MiniPageDraftConfig {
  return {
    ...config,
    components: config.components.map(sanitizeBlock),
  };
}

function sanitizeBlock(block: MiniPageBlock): MiniPageBlock {
  if (block.type === "rich_text") {
    const html = sanitizeRichHtml(block.props.html || "");
    if (html === (block.props.html || "")) return block;
    return { ...block, props: { ...block.props, html } };
  }
  if (block.type === "tabs" && block.props.tabs) {
    return {
      ...block,
      props: {
        ...block.props,
        tabs: block.props.tabs.map((tab) => ({ ...tab, components: tab.components.map(sanitizeBlock) })),
      },
    };
  }
  if (block.type === "columns" && block.props.panes) {
    return {
      ...block,
      props: {
        ...block.props,
        panes: block.props.panes.map((pane) => ({ ...pane, components: pane.components.map(sanitizeBlock) })),
      },
    };
  }
  return block;
}

function cloneBlockWithNewIds(block: MiniPageBlock): MiniPageBlock {
  const props: MiniPageBlockProps = { ...block.props };
  if (block.type === "tabs" && block.props.tabs) {
    props.tabs = block.props.tabs.map((tab) => ({
      ...tab,
      components: tab.components.map(cloneBlockWithNewIds),
    }));
  }
  if (block.type === "columns" && block.props.panes) {
    props.panes = block.props.panes.map((pane) => ({
      ...pane,
      components: pane.components.map(cloneBlockWithNewIds),
    }));
  }
  return { ...block, id: newBlockId(), props };
}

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

function bindingAlbumOptions(bindings: WechatAlbumBinding[]): { value: string; label: string }[] {
  const enabled = bindings.filter((binding) => binding.enabled && binding.album_id);
  const nameCount = new Map<string, number>();
  enabled.forEach((binding) => {
    const name = binding.album_name || binding.album_id;
    nameCount.set(name, (nameCount.get(name) || 0) + 1);
  });
  return enabled.map((binding) => {
    const name = binding.album_name || binding.album_id;
    const duplicate = (nameCount.get(name) || 0) > 1;
    return {
      value: String(binding.id),
      label: duplicate ? `${name}（账号 ${binding.account_id}）` : name,
    };
  });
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
              <Image
                src={image.url}
                alt={`图片 ${index + 1}`}
                width={64}
                height={48}
                style={{ objectFit: "cover", borderRadius: 6, background: "#f5f5f5" }}
                preview={{ mask: <ZoomInOutlined /> }}
              />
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

function NavItemsEditor({
  items,
  onChange,
  bindings,
  pages,
}: {
  items: MiniNavItem[];
  onChange: (items: MiniNavItem[]) => void;
  bindings: WechatAlbumBinding[];
  pages: WechatMiniPageDoc[];
}) {
  const update = (index: number, patch: Partial<MiniNavItem>) => {
    onChange(items.map((item, position) => (position === index ? { ...item, ...patch } : item)));
  };
  return (
    <Space direction="vertical" size={8} style={{ width: "100%" }}>
      {items.map((item, index) => (
        <Row gutter={8} key={`${item.label}-${index}`} align="middle">
          <Col flex="70px">
            <Input value={item.icon} maxLength={4} placeholder="图标" onChange={(event) => update(index, { icon: event.target.value })} />
          </Col>
          <Col flex="130px">
            <Input value={item.label} maxLength={8} placeholder="名称" onChange={(event) => update(index, { label: event.target.value })} />
          </Col>
          <Col flex="auto">
            <MiniPageLinkField
              compact
              value={item.link}
              bindings={bindings}
              pages={pages}
              onChange={(link) => update(index, { link })}
            />
          </Col>
          <Col>
            <Button danger size="small" icon={<DeleteOutlined />} onClick={() => onChange(items.filter((_, position) => position !== index))} />
          </Col>
        </Row>
      ))}
      <Button icon={<PlusOutlined />} disabled={items.length >= 8} onClick={() => onChange([...items, { icon: "•", label: "入口", link: "" }])}>
        添加入口
      </Button>
    </Space>
  );
}

function StackSubscribeEditor({
  props,
  templates,
  opsBindings,
  patch,
}: {
  props: MiniPageBlockProps;
  templates: WechatSubscribeTemplate[];
  opsBindings: MiniOpsBinding[];
  patch: (next: MiniPageBlockProps) => void;
}) {
  const options = templates
    .filter((item) => item.enabled && item.channel === "mini")
    .map((item) => ({
      value: item.template_id,
      label: `${item.title || "订阅模板"} · ${item.template_id.slice(-6)}`,
    }));
  return (
    <Space direction="vertical" size={10} style={{ width: "100%" }}>
      <Input value={props.title || ""} placeholder="标题，如：开启更新提醒" onChange={(event) => patch({ ...props, title: event.target.value })} />
      <Input.TextArea rows={2} value={props.description || ""} placeholder="说明文字" onChange={(event) => patch({ ...props, description: event.target.value })} />
      <Select
        allowClear
        value={props.buttonKey || undefined}
        placeholder="绑定自动运营按钮（可选）"
        options={opsBindings.map((item) => ({ value: item.button_key, label: `${item.label || item.button_key} · ${item.button_key}` }))}
        onChange={(buttonKey) => {
          const binding = opsBindings.find((item) => item.button_key === buttonKey);
          const nextTemplates = binding?.mini_template_id ? [binding.mini_template_id] : props.templateIds;
          patch({ ...props, buttonKey: buttonKey || undefined, templateIds: nextTemplates });
        }}
        notFoundContent="请先在「自动运营」中创建按钮绑定"
      />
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

function NestedBlocksEditor({
  blocks,
  onChange,
  bindings,
  pages,
  templates,
  opsBindings,
  accountId,
  groups,
}: {
  blocks: MiniPageBlock[];
  onChange: (blocks: MiniPageBlock[]) => void;
  bindings: WechatAlbumBinding[];
  pages: WechatMiniPageDoc[];
  templates: WechatSubscribeTemplate[];
  opsBindings: MiniOpsBinding[];
  accountId?: number;
  groups: { value: number; label: string }[];
}) {
  const dndId = useId();
  const sensors = useSensors(useSensor(PointerSensor, { activationConstraint: { distance: 6 } }));
  const update = (id: string, props: MiniPageBlockProps) => {
    onChange(blocks.map((item) => (item.id === id ? { ...item, props } : item)));
  };
  const handleDragEnd = (event: DragEndEvent) => {
    const { active, over } = event;
    if (!over || active.id === over.id) return;
    const oldIndex = blocks.findIndex((item) => item.id === active.id);
    const newIndex = blocks.findIndex((item) => item.id === over.id);
    if (oldIndex < 0 || newIndex < 0) return;
    onChange(arrayMove(blocks, oldIndex, newIndex));
  };
  return (
    <Space direction="vertical" size={8} style={{ width: "100%" }}>
      {blocks.length ? (
        <DndContext id={dndId} sensors={sensors} collisionDetection={closestCenter} onDragEnd={handleDragEnd}>
          <SortableContext items={blocks.map((child) => child.id)} strategy={verticalListSortingStrategy}>
            {blocks.map((child) => (
              <SortableBlockCard
                key={child.id}
                block={child}
                bindings={bindings}
                pages={pages}
                templates={templates}
                opsBindings={opsBindings}
                accountId={accountId}
                groups={groups}
                onChange={(props) => update(child.id, props)}
                onRemove={() => onChange(blocks.filter((item) => item.id !== child.id))}
                onDuplicate={() =>
                  onChange([
                    ...blocks,
                    cloneBlockWithNewIds(child),
                  ])
                }
              />
            ))}
          </SortableContext>
        </DndContext>
      ) : (
        <Text type="secondary" style={{ fontSize: 12 }}>容器内还没有组件，从下方添加。</Text>
      )}
      <Select
        style={{ width: 240 }}
        value={null}
        placeholder="添加组件到容器"
        onChange={(value) => {
          if (!value) return;
          onChange([...blocks, createMiniPageBlock(value)]);
        }}
        options={CONTAINER_CHILD_TYPES.map((type) => ({ value: type, label: MINI_BLOCK_LABELS[type] }))}
      />
    </Space>
  );
}

function TabsContainerEditor({
  tabs,
  onChange,
  bindings,
  pages,
  templates,
  opsBindings,
  accountId,
  groups,
}: {
  tabs: NonNullable<MiniPageBlockProps["tabs"]>;
  onChange: (tabs: NonNullable<MiniPageBlockProps["tabs"]>) => void;
  bindings: WechatAlbumBinding[];
  pages: WechatMiniPageDoc[];
  templates: WechatSubscribeTemplate[];
  opsBindings: MiniOpsBinding[];
  accountId?: number;
  groups: { value: number; label: string }[];
}) {
  const patchTab = (index: number, patch: Partial<(typeof tabs)[number]>) => {
    onChange(tabs.map((tab, tabIndex) => (tabIndex === index ? { ...tab, ...patch } : tab)));
  };
  return (
    <Space direction="vertical" size={12} style={{ width: "100%" }}>
      <Alert type="info" showIcon message="标签页最多 6 个标签，容器内可放常见内容组件，小程序端点击标签切换。" />
      {tabs.map((tab, index) => (
        <Card
          key={index}
          size="small"
          title={`标签 ${index + 1}`}
          extra={
            <Button
              size="small"
              danger
              icon={<DeleteOutlined />}
              disabled={tabs.length <= 1}
              onClick={() => onChange(tabs.filter((_, tabIndex) => tabIndex !== index))}
            />
          }
        >
          <Space direction="vertical" size={10} style={{ width: "100%" }}>
            <Input
              value={tab.label}
              maxLength={16}
              placeholder="标签名称"
              onChange={(event) => patchTab(index, { label: event.target.value })}
            />
            <NestedBlocksEditor
              blocks={tab.components}
              onChange={(components) => patchTab(index, { components })}
              bindings={bindings}
              pages={pages}
              templates={templates}
              opsBindings={opsBindings}
              accountId={accountId}
              groups={groups}
            />
          </Space>
        </Card>
      ))}
      <Button
        icon={<PlusOutlined />}
        disabled={tabs.length >= 6}
        onClick={() => onChange([...tabs, { label: `标签${tabs.length + 1}`, components: [] }])}
      >
        新增标签
      </Button>
    </Space>
  );
}

function ColumnsContainerEditor({
  panes,
  gap,
  padding,
  onChange,
  onLayout,
  bindings,
  pages,
  templates,
  opsBindings,
  accountId,
  groups,
}: {
  panes: NonNullable<MiniPageBlockProps["panes"]>;
  gap?: number;
  padding?: number;
  onChange: (panes: NonNullable<MiniPageBlockProps["panes"]>) => void;
  onLayout: (patch: MiniPageBlockProps) => void;
  bindings: WechatAlbumBinding[];
  pages: WechatMiniPageDoc[];
  templates: WechatSubscribeTemplate[];
  opsBindings: MiniOpsBinding[];
  accountId?: number;
  groups: { value: number; label: string }[];
}) {
  const patchPane = (index: number, patch: Partial<(typeof panes)[number]>) => {
    onChange(panes.map((pane, paneIndex) => (paneIndex === index ? { ...pane, ...patch } : pane)));
  };
  return (
    <Space direction="vertical" size={12} style={{ width: "100%" }}>
      <Alert type="info" showIcon message="分栏 2-4 栏，按宽度比例并排显示；窄屏建议左右各放一张图或一段文字。" />
      <Space wrap>
        <NumberField label="栏间距" value={gap ?? 16} onChange={(value) => onLayout({ gap: value })} suffix="rpx" max={64} />
        <NumberField label="上下留白" value={padding ?? 16} onChange={(value) => onLayout({ padding: value })} suffix="rpx" max={120} />
        <Button
          icon={<PlusOutlined />}
          disabled={panes.length >= 4}
          onClick={() => onChange([...panes, { width: 100 / (panes.length + 1), components: [] }])}
        >
          新增分栏
        </Button>
      </Space>
      {panes.map((pane, index) => (
        <Card
          key={index}
          size="small"
          title={`第 ${index + 1} 栏`}
          extra={
            <Space>
              <InputNumber
                size="small"
                min={15}
                max={85}
                value={pane.width}
                onChange={(value) => patchPane(index, { width: Number(value) || 15 })}
                addonAfter="%"
              />
              <Button
                size="small"
                danger
                icon={<DeleteOutlined />}
                disabled={panes.length <= 2}
                onClick={() => onChange(panes.filter((_, paneIndex) => paneIndex !== index))}
              />
            </Space>
          }
        >
          <NestedBlocksEditor
            blocks={pane.components}
            onChange={(components) => patchPane(index, { components })}
            bindings={bindings}
            pages={pages}
            templates={templates}
            opsBindings={opsBindings}
            accountId={accountId}
            groups={groups}
          />
        </Card>
      ))}
    </Space>
  );
}

function BlockPermissionField({
  props,
  patch,
  groups,
  bindings,
  pages,
}: {
  props: MiniPageBlockProps;
  patch: (next: MiniPageBlockProps) => void;
  groups: { value: number; label: string }[];
  bindings: WechatAlbumBinding[];
  pages: WechatMiniPageDoc[];
}) {
  const permission = props.permission;
  const mode = permission?.mode || "public";
  const deny = permission?.deny || "notice";

  const clearPermission = () => {
    const next = { ...props };
    delete next.permission;
    patch(next);
  };
  const updatePermission = (next: Partial<MiniPageBlockPermission>) => {
    patch({
      ...props,
      permission: {
        mode: permission?.mode || "login",
        group_ids: permission?.group_ids || [],
        deny: permission?.deny || "notice",
        reason: permission?.reason || "",
        action_text: permission?.action_text || "",
        action_link: permission?.action_link || "",
        ...next,
      },
    });
  };
  const switchMode = (value: string) => {
    if (value === "public") {
      clearPermission();
      return;
    }
    const nextMode = value === "group" ? "group" : "login";
    updatePermission({ mode: nextMode, group_ids: nextMode === "group" ? permission?.group_ids || [] : [] });
  };

  return (
    <>
      <Divider style={{ margin: "10px 0 8px" }} />
      <Space direction="vertical" size={8} style={{ width: "100%" }}>
        <Space wrap align="center">
          <Text type="secondary" style={{ fontSize: 12 }}>访问权限</Text>
          <Select
            size="small"
            style={{ width: 150 }}
            value={mode}
            onChange={switchMode}
            options={[
              { value: "public", label: "公开" },
              { value: "login", label: "登录后可见" },
              { value: "group", label: "指定用户组" },
            ]}
          />
          {mode === "group" ? (
            <Select
              size="small"
              mode="multiple"
              allowClear
              style={{ minWidth: 220 }}
              placeholder="选择可访问的用户组"
              value={permission?.group_ids || []}
              options={groups}
              onChange={(group_ids) => updatePermission({ group_ids })}
              notFoundContent="请先在「用户组与积分」中创建用户组"
            />
          ) : null}
          {mode !== "public" ? (
            <Select
              size="small"
              style={{ width: 170 }}
              value={deny}
              onChange={(value) => updatePermission({ deny: value as "hide" | "notice" })}
              options={[
                { value: "notice", label: "无权限时显示提醒" },
                { value: "hide", label: "无权限时直接隐藏" },
              ]}
            />
          ) : null}
        </Space>
        {mode !== "public" ? (
          <Space wrap style={{ width: "100%" }}>
            <Input
              size="small"
              style={{ width: 360 }}
              maxLength={120}
              value={permission?.reason || ""}
              placeholder="无权限提示文字，例如：该内容仅对已加入用户组的成员开放"
              onChange={(event) => updatePermission({ reason: event.target.value })}
            />
            {deny !== "hide" ? (
              <>
                <Input
                  size="small"
                  style={{ width: 180 }}
                  maxLength={16}
                  value={permission?.action_text || ""}
                  placeholder="按钮文字（可选）"
                  onChange={(event) => updatePermission({ action_text: event.target.value })}
                />
                {permission?.action_text ? (
                  <MiniPageLinkField
                    compact
                    label="按钮跳转"
                    value={permission?.action_link || ""}
                    bindings={bindings}
                    pages={pages}
                    onChange={(action_link) => updatePermission({ action_link })}
                  />
                ) : null}
              </>
            ) : null}
          </Space>
        ) : null}
      </Space>
    </>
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
  opsBindings,
  accountId,
  groups,
  focused,
  hideHandle,
}: {
  block: MiniPageBlock;
  onChange: (props: MiniPageBlockProps) => void;
  onRemove: () => void;
  onDuplicate: () => void;
  bindings: WechatAlbumBinding[];
  pages: WechatMiniPageDoc[];
  templates: WechatSubscribeTemplate[];
  opsBindings: MiniOpsBinding[];
  accountId?: number;
  groups: { value: number; label: string }[];
  focused?: boolean;
  hideHandle?: boolean;
}) {
  const { attributes, listeners, setNodeRef, transform, transition, isDragging } = useSortable({
    id: block.id,
    disabled: !!hideHandle,
  });
  const style: CSSProperties = {
    transform: CSS.Transform.toString(transform),
    transition,
    opacity: isDragging ? 0.6 : 1,
    borderRadius: 10,
    outline: focused ? "2px solid #1878F3" : "2px solid transparent",
    outlineOffset: 2,
  };
  const props = block.props;
  const images = props.images || [];
  const patch = (next: MiniPageBlockProps) => onChange({ ...props, ...next });
  const [collapsed, setCollapsed] = useState(!hideHandle && block.type !== "tabs" && block.type !== "columns");
  const summary = describeBlock(block);

  return (
    <div ref={setNodeRef} style={style} id={`block-${block.id}`}>
      <Card
        size="small"
        title={
          <Space>
            {hideHandle ? null : (
              <Button type="text" size="small" icon={<HolderOutlined />} {...attributes} {...listeners} style={{ cursor: "grab" }} />
            )}
            <Tag color="green">{MINI_BLOCK_LABELS[block.type]}</Tag>
            {props.permission ? <Tag color="orange">{props.permission.mode === "login" ? "需登录" : "限用户组"}</Tag> : null}
            {collapsed ? <Text type="secondary" style={{ fontSize: 12, maxWidth: 320 }} ellipsis>{summary}</Text> : null}
          </Space>
        }
        extra={
          <Space size={4}>
            <Button
              size="small"
              type="text"
              icon={collapsed ? <RightOutlined /> : <DownOutlined />}
              onClick={() => setCollapsed((prev) => !prev)}
            />
            <Button size="small" icon={<CopyOutlined />} onClick={onDuplicate} />
            <Button size="small" danger icon={<DeleteOutlined />} onClick={onRemove} />
          </Space>
        }
        style={{ marginBottom: 12 }}
        styles={{ body: { display: collapsed ? "none" : undefined } }}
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
                <Text type="secondary" style={{ fontSize: 12 }}>显示方式</Text>
                <Select
                  value={props.mode || "widthFix"}
                  style={{ width: 170 }}
                  onChange={(value) => patch({ mode: value })}
                  options={[
                    { value: "widthFix", label: "按宽度自适应" },
                    { value: "heightFix", label: "按高度自适应" },
                    { value: "aspectFit", label: "完整显示(最长边)" },
                    { value: "aspectFill", label: "裁切填充" },
                    { value: "scaleToFill", label: "拉伸填充" },
                    { value: "center", label: "居中显示" },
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
            <Space direction="vertical" size={2} style={{ minWidth: 280 }}>
              <Text type="secondary" style={{ fontSize: 12 }}>展示相册（留空则展示全部可见相册）</Text>
              <Select
                mode="multiple"
                allowClear
                value={props.albumIds || []}
                placeholder="全部可见相册"
                optionFilterProp="label"
                maxTagCount="responsive"
                style={{ width: 320 }}
                onChange={(value) => patch({ albumIds: value })}
                options={bindingAlbumOptions(bindings)}
              />
            </Space>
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
            <Space direction="vertical" size={2}>
              <Text type="secondary" style={{ fontSize: 12 }}>图片显示方式</Text>
              <Select
                value={props.mode || "aspectFill"}
                style={{ width: 170 }}
                onChange={(value) => patch({ mode: value })}
                options={[
                  { value: "aspectFill", label: "裁切填充" },
                  { value: "aspectFit", label: "完整显示(最长边)" },
                  { value: "scaleToFill", label: "拉伸填充" },
                ]}
              />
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
          <StackSubscribeEditor props={props} templates={templates} opsBindings={opsBindings} patch={patch} />
        ) : null}

        {block.type === "services" ? (
          <Space direction="vertical" size={10} style={{ width: "100%" }}>
            <Space direction="vertical" size={2}>
              <Text type="secondary" style={{ fontSize: 12 }}>标题</Text>
              <Input value={props.title ?? "服务"} maxLength={16} onChange={(event) => patch({ title: event.target.value })} style={{ width: 240 }} />
            </Space>
            <Space direction="vertical" size={2}>
              <Text type="secondary" style={{ fontSize: 12 }}>显示菜单（与小程序「我的」页面一致）</Text>
              <Checkbox.Group
                value={props.items || MINI_SERVICE_KEYS}
                onChange={(value) => patch({ items: value as string[] })}
                options={MINI_SERVICE_ITEMS.map((item) => ({ value: item.key, label: item.label }))}
              />
            </Space>
          </Space>
        ) : null}

        {block.type === "reader" ? (
          <Space direction="vertical" size={10} style={{ width: "100%" }}>
            <Input
              value={props.title || ""}
              maxLength={24}
              placeholder="标题，如 在线阅读"
              onChange={(event) => patch({ title: event.target.value })}
            />
            <Input.TextArea
              rows={2}
              value={props.description || ""}
              maxLength={120}
              placeholder="说明文字"
              onChange={(event) => patch({ description: event.target.value })}
            />
            <Input
              value={props.buttonText || ""}
              maxLength={16}
              placeholder="按钮文字，如 进入阅读"
              onChange={(event) => patch({ buttonText: event.target.value })}
            />
            <Text type="secondary" style={{ fontSize: 12 }}>
              仅 App 端展示；点击后打开 App 在线阅读专区（PDF 与图文文章）。
            </Text>
          </Space>
        ) : null}

        {block.type === "card" ? (
          <Space direction="vertical" size={10} style={{ width: "100%" }}>
            <MiniAssetField value={props.url || ""} accountId={accountId} onChange={(url) => patch({ url })} />
            <Input value={props.title || ""} placeholder="卡片标题" onChange={(event) => patch({ title: event.target.value })} />
            <Input.TextArea rows={2} value={props.description || ""} placeholder="卡片说明" onChange={(event) => patch({ description: event.target.value })} />
            <MiniPageLinkField value={props.link || ""} bindings={bindings} pages={pages} onChange={(link) => patch({ link })} />
            <Space wrap>
              <Input value={props.buttonText || ""} placeholder="按钮文字（留空不显示）" onChange={(event) => patch({ buttonText: event.target.value })} style={{ width: 240 }} />
              <NumberField label="圆角" value={props.radius} onChange={(value) => patch({ radius: value })} suffix="rpx" max={80} />
              <NumberField label="外边距" value={props.padding} onChange={(value) => patch({ padding: value })} suffix="rpx" max={120} />
            </Space>
          </Space>
        ) : null}

        {block.type === "nav" ? (
          <Space direction="vertical" size={10} style={{ width: "100%" }}>
            <Space wrap>
              <Input value={props.title || ""} placeholder="标题，留空不显示" onChange={(event) => patch({ title: event.target.value })} style={{ width: 260 }} />
              <NumberField label="每行列数" value={props.columns ?? 4} onChange={(value) => patch({ columns: value })} min={2} max={4} />
            </Space>
            <NavItemsEditor
              items={props.navItems || []}
              onChange={(navItems) => patch({ navItems })}
              bindings={bindings}
              pages={pages}
            />
          </Space>
        ) : null}

        {block.type === "search" ? (
          <Space wrap>
            <Input value={props.placeholder || ""} placeholder="输入框提示文字" onChange={(event) => patch({ placeholder: event.target.value })} style={{ width: 280 }} />
            <Input value={props.buttonText || ""} placeholder="按钮文字" onChange={(event) => patch({ buttonText: event.target.value })} style={{ width: 160 }} />
          </Space>
        ) : null}

        {block.type === "profile" ? (
          <Space wrap>
            <Input value={props.title || ""} placeholder="卡片标题，留空不显示" onChange={(event) => patch({ title: event.target.value })} style={{ width: 260 }} />
            <Space direction="vertical" size={2}>
              <Text type="secondary" style={{ fontSize: 12 }}>显示 UID</Text>
              <Switch checked={props.showUid !== false} onChange={(checked) => patch({ showUid: checked })} />
            </Space>
          </Space>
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
            <RichTextEditor value={props.html || ""} onChange={(html) => patch({ html })} />
            <Space wrap>
              <NumberField label="字号" value={props.size} onChange={(value) => patch({ size: value })} suffix="rpx" min={20} max={48} />
              <NumberField label="内边距" value={props.padding} onChange={(value) => patch({ padding: value })} suffix="rpx" max={120} />
              <ColorField label="文字颜色" value={props.color || DEFAULT_MINI_THEME.text} onChange={(value) => patch({ color: value })} />
            </Space>
          </Space>
        ) : null}

        {block.type === "tabs" ? (
          <TabsContainerEditor
            tabs={props.tabs || []}
            onChange={(tabs) => patch({ tabs })}
            bindings={bindings}
            pages={pages}
            templates={templates}
            opsBindings={opsBindings}
            accountId={accountId}
            groups={groups}
          />
        ) : null}

        {block.type === "columns" ? (
          <ColumnsContainerEditor
            panes={props.panes || []}
            gap={props.gap}
            padding={props.padding}
            onChange={(panes) => patch({ panes })}
            onLayout={(next) => patch(next)}
            bindings={bindings}
            pages={pages}
            templates={templates}
            opsBindings={opsBindings}
            accountId={accountId}
            groups={groups}
          />
        ) : null}
        <BlockPermissionField props={props} patch={patch} groups={groups} bindings={bindings} pages={pages} />
      </Card>
    </div>
  );
}

function describeBlock(block: MiniPageBlock): string {
  const props = block.props;
  switch (block.type) {
    case "banner":
      return `${(props.images || []).length} 张轮播 · 高 ${props.height ?? 320}rpx`;
    case "image":
      return props.src ? `图片 · 高 ${props.height ?? 420}rpx` : "未选择图片";
    case "rich_text":
      return stripHtml(props.html || "").slice(0, 40) || "暂无内容";
    case "albums":
      return props.title ? `相册列表 · ${props.title}` : "相册列表";
    case "grid":
      return `宫格 ${(props.images || []).length} 张 · ${props.columns ?? 3} 列`;
    case "button":
      return props.text || "按钮";
    case "video":
      return props.src ? "视频" : "未选择视频";
    case "divider":
      return "分隔线";
    case "spacer":
      return `留白 ${props.height ?? 40}rpx`;
    case "subscribe":
      return props.title || "订阅消息";
    case "services":
      return `服务菜单 · ${(props.items || MINI_SERVICE_KEYS).length} 项`;
    case "ad":
      return `广告 · ${props.adType || "banner"}`;
    case "card":
      return props.title || "图文卡片";
    case "nav":
      return `图标导航 · ${(props.navItems || []).length} 项`;
    case "search":
      return `搜索框 · ${props.placeholder || "搜索相册"}`;
    case "profile":
      return props.title || "资料卡";
    case "tabs":
      return `标签页 · ${(props.tabs || []).length} 个标签`;
    case "columns":
      return `分栏 · ${(props.panes || []).length} 栏`;
    case "reader":
      return props.title || "在线阅读";
    default:
      return "";
  }
}

function stripHtml(html: string): string {
  return html.replace(/<[^>]+>/g, " ").replace(/&nbsp;/g, " ").replace(/\s+/g, " ").trim();
}

function rpx(value: number): number {
  return Math.max(0, Math.round(value / 2));
}

const SANS = '-apple-system, BlinkMacSystemFont, "PingFang SC", "Helvetica Neue", "Microsoft YaHei", sans-serif';

function previewRadius(value?: number): number {
  return Math.min(rpx(value ?? 0), 4);
}

type PreviewTab = "home" | "mine";

function MiniPreview({
  config,
  bindings,
  pageKey,
  onSelectBlock,
  selectedBlockId,
}: {
  config: MiniPageDraftConfig;
  bindings: WechatAlbumBinding[];
  pageKey?: string;
  onSelectBlock?: (blockId: string) => void;
  selectedBlockId?: string | null;
}) {
  const theme = resolveMiniTheme(config.theme);
  const minePage = pageKey === "mine";
  const [tab, setTab] = useState<PreviewTab>(minePage ? "mine" : "home");
  const [previewUrl, setPreviewUrl] = useState("");

  useEffect(() => {
    setTab(minePage ? "mine" : "home");
  }, [minePage]);

  return (
    <div
      style={{
        width: 375,
        margin: "0 auto",
        border: "8px solid #141414",
        borderRadius: 18,
        background: theme.background,
        color: theme.text,
        overflow: "hidden",
        boxShadow: "0 18px 48px rgba(20,20,20,0.18)",
        display: "flex",
        flexDirection: "column",
      }}
    >
      <div style={{ height: 24, display: "flex", alignItems: "center", justifyContent: "space-between", padding: "0 18px", fontSize: 10, letterSpacing: 0.5, color: theme.muted }}>
        <span>9:41</span>
        <span>···</span>
      </div>
      <div style={{ height: 44, display: "flex", alignItems: "center", justifyContent: "center", fontFamily: SANS, fontSize: 15, fontWeight: 600, letterSpacing: 1, borderBottom: `1px solid ${theme.line}` }}>
        {tab === "home" ? config.title || "相册" : "我的"}
      </div>
      <div style={{ height: 620, overflowY: "auto", background: theme.background }}>
        {tab === "mine" ? (
          <MinePreview
            blocks={minePage ? config.components : []}
            bindings={bindings}
            theme={theme}
          />
        ) : config.components.length ? (
          config.components.map((block) => (
            <div
              key={block.id}
              onClick={() => onSelectBlock?.(block.id)}
              style={{
                cursor: "pointer",
                outline: selectedBlockId === block.id ? `2px solid ${theme.primary}` : "2px solid transparent",
                outlineOffset: -2,
                transition: "outline-color 120ms ease",
              }}
            >
              <PreviewBlock block={block} theme={theme} bindings={bindings} onPreview={setPreviewUrl} />
            </div>
          ))
        ) : (
          <div style={{ padding: "40px 16px", color: theme.muted, fontSize: 12, letterSpacing: 1, textAlign: "center" }}>页面还没有组件</div>
        )}
      </div>
      {minePage ? null : <MiniPreviewTabBar active={tab} onChange={setTab} />}
      <Modal
        open={!!previewUrl}
        footer={null}
        onCancel={() => setPreviewUrl("")}
        width="auto"
        centered
        styles={{ body: { padding: 0 } }}
      >
        {previewUrl ? (
          <img src={previewUrl} alt="大图预览" style={{ display: "block", maxWidth: "74vw", maxHeight: "74vh", objectFit: "contain" }} />
        ) : null}
      </Modal>
    </div>
  );
}

function MiniPreviewTabBar({ active, onChange }: { active: PreviewTab; onChange: (tab: PreviewTab) => void }) {
  const items: { key: PreviewTab; label: string; icon: ReactNode }[] = [
    { key: "home", label: "首页", icon: <HomeOutlined /> },
    { key: "mine", label: "我的", icon: <UserOutlined /> },
  ];
  return (
    <div
      style={{
        display: "flex",
        height: 52,
        borderTop: "1px solid rgba(0,0,0,0.06)",
        background: "rgba(255,255,255,0.94)",
        backdropFilter: "blur(10px)",
      }}
    >
      {items.map((item) => {
        const on = active === item.key;
        return (
          <div
            key={item.key}
            onClick={() => onChange(item.key)}
            style={{
              flex: 1,
              display: "flex",
              flexDirection: "column",
              alignItems: "center",
              justifyContent: "center",
              gap: 3,
              cursor: "pointer",
              color: on ? "#1878F3" : "#9C9C9C",
              fontSize: 10,
              userSelect: "none",
            }}
          >
            <span style={{ fontSize: 19, lineHeight: 1, transform: on ? "scale(1.08)" : "none", transition: "transform 120ms ease" }}>{item.icon}</span>
            <span>{item.label}</span>
          </div>
        );
      })}
    </div>
  );
}

function MinePreview({
  blocks,
  bindings,
  theme,
}: {
  blocks?: MiniPageBlock[];
  bindings: WechatAlbumBinding[];
  theme?: Record<string, string>;
}) {
  const gradient = "linear-gradient(160deg, #2C3E50 0%, #34495E 100%)";
  const card: CSSProperties = {
    background: "#FFFFFF",
    borderRadius: 12,
    boxShadow: "0 6px 18px rgba(20,20,20,0.06)",
  };
  return (
    <div style={{ background: "#F6F7F9", paddingBottom: 16, fontFamily: SANS }}>
      <div style={{ background: gradient, padding: "18px 18px 32px", borderRadius: "0 0 24px 24px" }}>
        <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
          <div style={{ width: 48, height: 48, borderRadius: "50%", background: "#FFFFFF", border: "2px solid rgba(255,255,255,0.55)", display: "grid", placeItems: "center", fontSize: 16, fontWeight: 600, color: "#2C3E50", flex: "0 0 auto" }}>壶</div>
          <div style={{ minWidth: 0 }}>
            <div style={{ fontSize: 16, fontWeight: 700, color: "#FFFFFF", letterSpacing: 0.5 }}>一壶漂泊</div>
            <div style={{ marginTop: 3, fontSize: 10, color: "rgba(255,255,255,0.65)", whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>已关联公众号 · 点头像可更换</div>
          </div>
        </div>
      </div>

      <div
        style={{
          ...card,
          margin: "-18px 14px 0",
          padding: "14px 6px",
          display: "flex",
          alignItems: "center",
          position: "relative",
          zIndex: 2,
        }}
      >
        {[
          { num: "3", label: "相册" },
          { num: "3", label: "今日已解锁" },
          { num: "0", label: "收藏" },
        ].map((item, index) => (
          <Fragment key={item.label}>
            {index > 0 ? <div style={{ width: 1, height: 22, background: "rgba(0,0,0,0.06)" }} /> : null}
            <div style={{ flex: 1, textAlign: "center" }}>
              <div style={{ fontSize: 17, fontWeight: 700, color: "#141414", lineHeight: 1.2 }}>{item.num}</div>
              <div style={{ marginTop: 3, fontSize: 10, color: "#9C9C9C" }}>{item.label}</div>
            </div>
          </Fragment>
        ))}
      </div>

      <div style={{ ...card, margin: "10px 14px 0", padding: "12px 14px", display: "flex", alignItems: "center", gap: 10 }}>
        <div style={{ width: 8, height: 8, borderRadius: "50%", background: "#1878F3", flex: "0 0 auto" }} />
        <div style={{ flex: 1, minWidth: 0 }}>
          <div style={{ fontSize: 12, fontWeight: 600, color: "#141414" }}>审核结果通知</div>
          <div style={{ marginTop: 2, fontSize: 10, color: "#9C9C9C" }}>每接收一条通知后需重新开启</div>
        </div>
        <div style={{ height: 24, padding: "0 12px", borderRadius: 999, background: "#1878F3", color: "#FFFFFF", fontSize: 10, display: "grid", placeItems: "center" }}>开启</div>
      </div>

      {blocks && blocks.length ? (
        <div style={{ margin: "14px 0 0", background: theme?.background || "#F6F7F9" }}>
          {blocks.map((block) => (
            <PreviewBlock
              key={block.id}
              block={block}
              theme={theme || resolveMiniTheme({})}
              bindings={bindings}
            />
          ))}
        </div>
      ) : null}

      <div style={{ margin: "16px 14px 0" }}>
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 8 }}>
          <div style={{ fontSize: 13, fontWeight: 600, color: "#141414" }}>最近访问</div>
          <div style={{ fontSize: 10, color: "#9C9C9C" }}>清空</div>
        </div>
        <div style={{ ...card, padding: "12px 14px", display: "flex", alignItems: "center", justifyContent: "space-between" }}>
          <div>
            <div style={{ fontSize: 12, color: "#141414" }}>公共分享</div>
            <div style={{ marginTop: 2, fontSize: 10, color: "#9C9C9C" }}>2026-10-28 09:20</div>
          </div>
          <div style={{ fontSize: 10, color: "#1878F3", border: "1px solid rgba(24,120,243,0.3)", borderRadius: 999, padding: "2px 8px" }}>再次访问</div>
        </div>
      </div>

      <div style={{ margin: "16px 14px 0" }}>
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 8 }}>
          <div style={{ fontSize: 13, fontWeight: 600, color: "#141414" }}>我的收藏</div>
          <div style={{ fontSize: 10, color: "#9C9C9C" }}>0</div>
        </div>
        <div style={{ ...card, padding: "22px 14px", textAlign: "center" }}>
          <div style={{ fontSize: 11, color: "#9C9C9C" }}>还没有收藏的相册</div>
        </div>
      </div>

      <div style={{ display: "flex", gap: 10, margin: "16px 14px 0" }}>
        {[
          { title: "全部相册", desc: "查看可访问相册" },
          { title: "分享给好友", desc: "邀请一起查看" },
        ].map((item) => (
          <div key={item.title} style={{ ...card, flex: 1, padding: "14px 12px" }}>
            <div style={{ fontSize: 12, fontWeight: 600, color: "#141414" }}>{item.title}</div>
            <div style={{ marginTop: 3, fontSize: 10, color: "#9C9C9C" }}>{item.desc}</div>
          </div>
        ))}
      </div>
    </div>
  );
}

function PreviewBlock({
  block,
  theme,
  bindings,
  onPreview,
}: {
  block: MiniPageBlock;
  theme: Record<string, string>;
  bindings: WechatAlbumBinding[];
  onPreview?: (url: string) => void;
}) {
  const props = block.props;
  const zoom = (url?: string) => (event: ReactMouseEvent) => {
    if (!url) return;
    event.stopPropagation();
    onPreview?.(url);
  };

  if (block.type === "banner") {
    const image = (props.images || [])[0];
    return (
      <div>
        {image?.url ? (
          <img
            src={image.url}
            alt="轮播图"
            onClick={zoom(image.url)}
            style={{ width: "100%", height: rpx(props.height || 320), objectFit: "cover", display: "block", cursor: "zoom-in" }}
          />
        ) : (
          <div style={{ height: rpx(props.height || 320), background: theme.card, display: "grid", placeItems: "center", color: theme.muted, fontSize: 12 }}>轮播图</div>
        )}
      </div>
    );
  }

  if (block.type === "image") {
    const mode = props.mode || "widthFix";
    const height = props.height;
    const imgStyle: CSSProperties = {
      borderRadius: previewRadius(props.radius),
      display: "block",
      cursor: "zoom-in",
      maxWidth: "100%",
    };

    if (mode === "widthFix") {
      Object.assign(imgStyle, { width: "100%", height: "auto" });
    } else if (mode === "heightFix" && height) {
      Object.assign(imgStyle, { height: rpx(height), width: "auto", margin: "0 auto" });
    } else if (mode === "aspectFit") {
      Object.assign(imgStyle, {
        width: "100%",
        height: height ? rpx(height) : 200,
        objectFit: "contain",
      });
    } else if (mode === "aspectFill") {
      Object.assign(imgStyle, {
        width: "100%",
        height: height ? rpx(height) : 200,
        objectFit: "cover",
      });
    } else if (mode === "scaleToFill") {
      Object.assign(imgStyle, {
        width: "100%",
        height: height ? rpx(height) : 200,
        objectFit: "fill",
      });
    } else if (mode === "center") {
      Object.assign(imgStyle, {
        maxWidth: "100%",
        maxHeight: height ? rpx(height) : 200,
        objectFit: "none",
        margin: "0 auto",
      });
    } else {
      Object.assign(imgStyle, {
        width: "100%",
        height: height ? rpx(height) : "auto",
        objectFit: "cover",
      });
    }

    return (
      <div style={{ padding: rpx(props.padding ?? 32) }}>
        {props.url ? (
          <img
            src={props.url}
            alt="单图"
            onClick={zoom(props.url)}
            style={imgStyle}
          />
        ) : (
          <div style={{ height: 120, background: theme.card, borderRadius: previewRadius(props.radius), display: "grid", placeItems: "center", color: theme.muted, fontSize: 12 }}>单图</div>
        )}
      </div>
    );
  }

  if (block.type === "text") {
    return (
      <div style={{ padding: `${rpx(props.padding ?? 24)}px 16px`, fontSize: rpx(props.size ?? 30), color: props.color || theme.text, textAlign: props.align || "left", fontWeight: Number(props.weight || 400), lineHeight: 1.7, letterSpacing: 0.5, whiteSpace: "pre-wrap" }}>
        {props.content || ""}
      </div>
    );
  }

  if (block.type === "notice") {
    return (
      <div style={{ margin: "0 16px 8px", padding: "9px 0 9px 12px", borderLeft: `2px solid ${props.color || theme.primary}`, background: "transparent", color: props.color || theme.primary, fontSize: rpx(props.size ?? 26), lineHeight: 1.7, letterSpacing: 0.5, whiteSpace: "pre-wrap" }}>
        {props.text || ""}
      </div>
    );
  }

  if (block.type === "button") {
    return (
      <div style={{ padding: `${rpx(props.padding ?? 24)}px 16px` }}>
        <div style={{ height: 46, borderRadius: previewRadius(props.radius), background: props.background || theme.ink, color: props.color || theme.background, display: "grid", placeItems: "center", fontSize: rpx(props.size ?? 28), letterSpacing: 2 }}>{props.text || "按钮"}</div>
      </div>
    );
  }

  if (block.type === "albums") {
    const selectedIds = (props.albumIds || []).map(String);
    const picked = bindings.filter(
      (binding) => binding.enabled && (
        !selectedIds.length
        || selectedIds.includes(String(binding.id))
        || selectedIds.includes(binding.album_id)
      ),
    );
    const albums = picked.length
      ? picked.slice(0, 4).map((binding) => ({
          name: binding.album_name || "未命名相册",
          account: "已授权相册",
          unlocked: true,
        }))
      : [{ name: "旅行记录", account: "爱特控", unlocked: false }];
    return (
      <div style={{ padding: "16px" }}>
        <div style={{ display: "flex", alignItems: "baseline", justifyContent: "space-between", gap: 12 }}>
          <div style={{ fontFamily: SANS, fontSize: rpx(props.titleSize ?? 34), fontWeight: 600, color: props.titleColor || theme.text }}>{props.title || "我的相册"}</div>
          <div style={{ fontFamily: SANS, fontSize: 11, color: theme.muted }}>{albums.length} 册</div>
        </div>
        <div style={{ marginTop: 10, background: theme.card, borderRadius: 14, boxShadow: "0 6px 18px rgba(20,20,20,0.06)", padding: "0 12px" }}>
          {albums.map((album, index) => (
            <div
              key={album.name}
              style={{
                display: "flex",
                alignItems: "center",
                gap: 10,
                padding: "12px 0",
                borderBottom: index === albums.length - 1 ? "none" : `1px solid ${theme.line}`,
              }}
            >
              <div
                style={{
                  width: 34,
                  height: 34,
                  flex: "0 0 auto",
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                  borderRadius: 9,
                  background: "#eef3fb",
                  fontFamily: SANS,
                  fontSize: 11,
                  fontWeight: 600,
                  color: theme.primary,
                }}
              >
                {String(index + 1).padStart(2, "0")}
              </div>
              <div style={{ flex: 1, minWidth: 0 }}>
                <div style={{ fontFamily: SANS, fontSize: 15, fontWeight: 600, lineHeight: 1.35, color: theme.text }}>{album.name}</div>
                <div style={{ marginTop: 3, fontSize: 10, color: theme.muted }}>{album.account} · {album.unlocked ? "今日已解锁" : "观看广告解锁"}</div>
              </div>
              <div
                style={{
                  flex: "0 0 auto",
                  padding: "5px 11px",
                  borderRadius: 999,
                  background: "rgba(24,120,243,0.1)",
                  color: theme.primary,
                  fontSize: 10,
                  fontWeight: 500,
                }}
              >
                {album.unlocked ? "打开" : "解锁"}
              </div>
            </div>
          ))}
        </div>
      </div>
    );
  }

  if (block.type === "grid") {
    const columns = Math.min(4, Math.max(2, props.columns || 3));
    const gridMode = props.mode || "aspectFill";
    const objectFit = gridMode === "aspectFit" ? "contain" : gridMode === "scaleToFill" ? "fill" : "cover";
    return (
      <div style={{ display: "flex", flexWrap: "wrap", padding: rpx(props.padding ?? 32) }}>
        {(props.images || []).map((image, index) => (
          <div key={`${image.url}-${index}`} style={{ width: `${100 / columns}%`, padding: rpx(props.gap ?? 8) / 2, boxSizing: "border-box" }}>
            {image.url ? (
              <img
                src={image.url}
                alt={`宫格 ${index + 1}`}
                onClick={zoom(image.url)}
                style={{ width: "100%", height: rpx(props.height ?? 220), objectFit, borderRadius: previewRadius(props.radius), display: "block", cursor: "zoom-in" }}
              />
            ) : (
              <div style={{ height: rpx(props.height ?? 220), background: theme.card, borderRadius: previewRadius(props.radius), display: "grid", placeItems: "center", color: theme.muted, fontSize: 10 }}>图 {index + 1}</div>
            )}
          </div>
        ))}
      </div>
    );
  }

  if (block.type === "divider") {
    return (
      <div style={{ padding: `${rpx(props.margin ?? 24)}px 16px` }}>
        <div style={{ height: Math.max(1, rpx(props.height ?? 1)), background: props.color || theme.line }} />
      </div>
    );
  }

  if (block.type === "spacer") {
    return <div style={{ height: rpx(props.height ?? 32) }} />;
  }

  if (block.type === "video") {
    const poster = props.poster || (props.src ? `/api/notes/assets/video-thumb?url=${encodeURIComponent(props.src)}&w=640` : "");
    return (
      <div style={{ padding: rpx(props.padding ?? 32) }}>
        <div style={{ height: rpx(props.height ?? 420), borderRadius: previewRadius(props.radius), background: "#000", color: theme.muted, display: "grid", placeItems: "center", fontSize: 12, overflow: "hidden" }}>
          {poster ? (
            <img
              src={poster}
              alt="视频封面"
              onClick={zoom(poster)}
              style={{ width: "100%", height: "100%", objectFit: "cover", cursor: "zoom-in" }}
            />
          ) : "视频"}
        </div>
      </div>
    );
  }

  if (block.type === "ad") {
    const typeLabel = props.adType === "grid" ? "格子广告" : props.adType === "video" ? "视频贴片" : "Banner";
    return (
      <div style={{ padding: rpx(props.padding ?? 32) }}>
        <div style={{ border: `1px dashed ${theme.line}`, borderRadius: 0, padding: 18, background: "transparent", color: theme.text }}>
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8 }}>
            <div style={{ fontFamily: SANS, fontSize: 14, fontWeight: 600, letterSpacing: 0.5 }}>广告位</div>
            <span style={{ fontSize: 10, letterSpacing: 1, color: theme.primary, border: `1px solid ${theme.primary}`, borderRadius: 0, padding: "2px 6px" }}>{typeLabel}</span>
          </div>
          <div style={{ marginTop: 6, fontSize: 11, color: theme.muted, wordBreak: "break-all" }}>
            {props.adUnitId || "未填写广告位 ID"}
          </div>
        </div>
      </div>
    );
  }

  if (block.type === "rich_text") {
    return (
      <div
        style={{ padding: rpx(props.padding ?? 32), color: props.color || theme.text, fontSize: rpx(props.size ?? 28), lineHeight: 1.8, letterSpacing: 0.5, whiteSpace: "pre-wrap" }}
        dangerouslySetInnerHTML={{ __html: sanitizeRichHtml(props.html || "") }}
      />
    );
  }

  if (block.type === "reader") {
    return (
      <div style={{ padding: rpx(props.padding ?? 24) }}>
        <div
          style={{
            background: theme.card,
            borderRadius: previewRadius(props.radius ?? 20),
            padding: "18px 18px",
            boxShadow: "0 8px 24px rgba(20,20,20,0.06)",
          }}
        >
          <div style={{ fontSize: rpx(30), fontWeight: 600, color: theme.text }}>
            {props.title || "在线阅读"}
          </div>
          <div style={{ marginTop: 6, fontSize: rpx(24), color: theme.muted, lineHeight: 1.6 }}>
            {props.description || "PDF 文档与图文文章在线阅读"}
          </div>
          <div
            style={{
              marginTop: 14,
              display: "inline-block",
              padding: "8px 18px",
              borderRadius: 999,
              background: theme.primary,
              color: "#fff",
              fontSize: rpx(24),
            }}
          >
            {props.buttonText || "进入阅读"}
          </div>
        </div>
      </div>
    );
  }

  if (block.type === "services") {
    const enabled = props.items || MINI_SERVICE_KEYS;
    const rows = MINI_SERVICE_ITEMS.filter((item) => enabled.includes(item.key));
    return (
      <div style={{ padding: "8px 16px 16px" }}>
        <div style={{ fontFamily: SANS, fontSize: rpx(props.titleSize ?? 30), fontWeight: 600, color: props.titleColor || theme.text, marginBottom: 10 }}>
          {props.title ?? "服务"}
        </div>
        <div style={{ background: theme.card, borderRadius: 14, boxShadow: "0 6px 18px rgba(20,20,20,0.06)", padding: "0 12px" }}>
          {rows.map((item, index) => (
            <div
              key={item.key}
              style={{
                display: "flex",
                alignItems: "center",
                gap: 10,
                padding: "12px 0",
                borderBottom: index === rows.length - 1 ? "none" : `1px solid ${theme.line}`,
              }}
            >
              <div style={{ width: 30, height: 30, flex: "0 0 auto", display: "grid", placeItems: "center", borderRadius: 9, background: "#eef3fb", fontSize: 14 }}>
                {item.icon}
              </div>
              <div style={{ flex: 1, minWidth: 0 }}>
                <div style={{ fontFamily: SANS, fontSize: 14, fontWeight: 600, color: theme.text }}>{item.label}</div>
                <div style={{ marginTop: 2, fontSize: 10, color: theme.muted }}>{item.desc}</div>
              </div>
              <div style={{ flex: "0 0 auto", fontSize: 12, color: theme.muted }}>›</div>
            </div>
          ))}
        </div>
      </div>
    );
  }

  if (block.type === "card") {
    return (
      <div style={{ padding: rpx(props.padding ?? 32) }}>
        <div style={{ background: theme.card, borderRadius: previewRadius(props.radius), overflow: "hidden", boxShadow: "0 8px 24px rgba(20,20,20,0.06)" }}>
          {props.url ? (
            <img
              src={props.url}
              alt="卡片配图"
              onClick={zoom(props.url)}
              style={{ width: "100%", height: 140, objectFit: "cover", display: "block", cursor: "zoom-in" }}
            />
          ) : (
            <div style={{ height: 140, background: "#f2f4f7", display: "grid", placeItems: "center", color: theme.muted, fontSize: 12 }}>卡片配图</div>
          )}
          <div style={{ padding: "12px 14px 14px" }}>
            <div style={{ fontFamily: SANS, fontSize: 15, fontWeight: 600, color: theme.text }}>{props.title || "图文卡片"}</div>
            {props.description ? (
              <div style={{ marginTop: 4, fontSize: 11, lineHeight: 1.6, color: theme.muted }}>{props.description}</div>
            ) : null}
            {props.buttonText ? (
              <div style={{ marginTop: 10, display: "inline-block", padding: "6px 14px", borderRadius: 999, background: "rgba(24,120,243,0.1)", color: theme.primary, fontSize: 11, fontWeight: 500 }}>
                {props.buttonText}
              </div>
            ) : null}
          </div>
        </div>
      </div>
    );
  }

  if (block.type === "nav") {
    const columns = Math.min(4, Math.max(2, props.columns ?? 4));
    const items = props.navItems || [];
    return (
      <div style={{ padding: "8px 16px 16px" }}>
        {props.title ? (
          <div style={{ fontFamily: SANS, fontSize: 14, fontWeight: 600, color: theme.text, marginBottom: 10 }}>{props.title}</div>
        ) : null}
        <div style={{ display: "flex", flexWrap: "wrap" }}>
          {items.map((item, index) => (
            <div key={`${item.label}-${index}`} style={{ width: `${100 / columns}%`, padding: "6px 2px", boxSizing: "border-box", textAlign: "center" }}>
              <div style={{ width: 42, height: 42, margin: "0 auto", borderRadius: 12, background: "#eef3fb", display: "grid", placeItems: "center", fontSize: 18 }}>{item.icon || "•"}</div>
              <div style={{ marginTop: 5, fontFamily: SANS, fontSize: 11, color: theme.text }}>{item.label || "入口"}</div>
            </div>
          ))}
        </div>
      </div>
    );
  }

  if (block.type === "search") {
    return (
      <div style={{ padding: "10px 16px" }}>
        <div style={{ display: "flex", alignItems: "center", gap: 8, background: theme.card, borderRadius: 999, padding: "6px 6px 6px 14px", boxShadow: "0 6px 18px rgba(20,20,20,0.05)" }}>
          <div style={{ flex: 1, fontSize: 12, color: theme.muted }}>{props.placeholder || "搜索相册名称或关键字"}</div>
          <div style={{ padding: "7px 14px", borderRadius: 999, background: theme.primary, color: "#fff", fontSize: 11 }}>{props.buttonText || "搜索"}</div>
        </div>
      </div>
    );
  }

  if (block.type === "profile") {
    return (
      <div style={{ padding: "10px 16px" }}>
        <div style={{ background: theme.card, borderRadius: 14, padding: "14px", boxShadow: "0 6px 18px rgba(20,20,20,0.05)" }}>
          {props.title ? (
            <div style={{ fontFamily: SANS, fontSize: 14, fontWeight: 600, color: theme.text, marginBottom: 10 }}>{props.title}</div>
          ) : null}
          <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
            <Avatar size={46} icon={<UserOutlined />} style={{ background: "#eef3fb", color: theme.primary }} />
            <div style={{ flex: 1, minWidth: 0 }}>
              <div style={{ fontFamily: SANS, fontSize: 15, fontWeight: 600, color: theme.text }}>微信用户</div>
              <div style={{ marginTop: 3, fontSize: 10, color: theme.muted }}>{props.showUid !== false ? "UID · 待登录" : "点击进入个人中心"}</div>
            </div>
            <div style={{ fontSize: 12, color: theme.muted }}>›</div>
          </div>
        </div>
      </div>
    );
  }

  if (block.type === "subscribe") {
    return (
      <div style={{ margin: "16px 16px 8px", padding: "18px 0", borderTop: `1px solid ${theme.line}`, borderBottom: `1px solid ${theme.line}` }}>
        <div style={{ fontFamily: SANS, fontSize: 16, fontWeight: 600, letterSpacing: 0.5, color: theme.text }}>{props.title || "开启更新提醒"}</div>
        <div style={{ marginTop: 4, fontSize: 11, lineHeight: 1.6, color: theme.muted }}>{props.description || "相册更新与访问提醒可第一时间收到"}</div>
        <div style={{ marginTop: 14, height: 40, borderRadius: 0, background: theme.ink, color: theme.background, display: "grid", placeItems: "center", fontSize: 12, letterSpacing: 2 }}>
          {props.buttonText || "开启通知"}
        </div>
      </div>
    );
  }

  if (block.type === "tabs") {
    return <PreviewTabs block={block} theme={theme} bindings={bindings} />;
  }

  if (block.type === "columns") {
    const panes = props.panes || [];
    return (
      <div
        style={{
          display: "flex",
          alignItems: "flex-start",
          gap: rpx(props.gap ?? 16),
          padding: `${rpx(props.padding ?? 16)}px 16px`,
          boxSizing: "border-box",
        }}
      >
        {panes.map((pane, paneIndex) => (
          <div key={paneIndex} style={{ width: `${pane.width}%`, minWidth: 0 }}>
            {pane.components.map((child) => (
              <PreviewBlock key={child.id} block={child} theme={theme} bindings={bindings} />
            ))}
          </div>
        ))}
      </div>
    );
  }

  return null;
}

function PreviewTabs({
  block,
  theme,
  bindings,
}: {
  block: MiniPageBlock;
  theme: Record<string, string>;
  bindings: WechatAlbumBinding[];
}) {
  const tabs = block.props.tabs || [];
  const [active, setActive] = useState(0);
  const current = tabs[Math.min(active, Math.max(tabs.length - 1, 0))];
  return (
    <div style={{ padding: "6px 16px 10px" }}>
      <div style={{ display: "flex", gap: 6, overflowX: "auto", marginBottom: 8 }}>
        {tabs.map((tab, index) => (
          <div
            key={index}
            onClick={() => setActive(index)}
            style={{
              padding: "5px 12px",
              borderRadius: 999,
              fontSize: 11,
              cursor: "pointer",
              whiteSpace: "nowrap",
              background: index === active ? theme.primary : "rgba(0,0,0,0.05)",
              color: index === active ? "#ffffff" : theme.text,
            }}
          >
            {tab.label || `标签${index + 1}`}
          </div>
        ))}
      </div>
      {current && current.components.length ? (
        current.components.map((child) => (
          <PreviewBlock key={child.id} block={child} theme={theme} bindings={bindings} />
        ))
      ) : (
        <div style={{ padding: "16px 0", textAlign: "center", fontSize: 11, color: theme.muted }}>该标签还没有内容</div>
      )}
    </div>
  );
}

// App 装修页面统一使用 app_ 前缀存储在小程序页面表里，微信小程序装修不应看到这些页面
const isAppPageKey = (key: string) => {
  const value = String(key || "").trim().toLowerCase();
  return value === "app_home" || value.startsWith("app_");
};

export function WechatMiniPageEditorPage({ appMode = false }: { appMode?: boolean } = {}) {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const rawRequestedPageKey =
    (searchParams.get("page_key") || searchParams.get("page") || "").trim().toLowerCase();
  const requestedPageKey = appMode
    ? rawRequestedPageKey || "app_home"
    : rawRequestedPageKey && !isAppPageKey(rawRequestedPageKey)
      ? rawRequestedPageKey
      : "";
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
  const [opsBindings, setOpsBindings] = useState<MiniOpsBinding[]>([]);
  const [pageKey, setPageKey] = useState(requestedPageKey || "home");
  const isAppDecoration = appMode;
  const [pages, setPages] = useState<WechatMiniPageDoc[]>([]);
  const [templates, setTemplates] = useState<WechatSubscribeTemplate[]>([]);
  const [createOpen, setCreateOpen] = useState(false);
  const [newPageKey, setNewPageKey] = useState("");
  const [newPageTitle, setNewPageTitle] = useState("");
  const [creating, setCreating] = useState(false);
  const [accessMode, setAccessMode] = useState<"public" | "login" | "grant" | "key" | "group" | "group_key">("public");
  const [accessGroups, setAccessGroups] = useState<number[]>([]);
  const [groupOptions, setGroupOptions] = useState<{ value: number; label: string }[]>([]);
  const [accessCode, setAccessCode] = useState("");
  const [accessOpen, setAccessOpen] = useState(false);
  const [accessLoading, setAccessLoading] = useState(false);
  const [accessSaving, setAccessSaving] = useState(false);
  const [accessData, setAccessData] = useState<WechatMiniPageAccess | null>(null);
  const [accessKeyword, setAccessKeyword] = useState("");
  const [accessPage, setAccessPage] = useState(1);
  const [accessSelected, setAccessSelected] = useState<number[]>([]);
  const [previewFocus, setPreviewFocus] = useState<string | null>(null);
  const [viewMode, setViewMode] = useState<"pages" | "ui">("pages");
  const focusTimer = useRef<number | undefined>(undefined);
  const [reviewVersion, setReviewVersion] = useState("");
  const [reviewVersionInput, setReviewVersionInput] = useState("");
  const [reviewVersionLoading, setReviewVersionLoading] = useState(false);
  const [tabBar, setTabBar] = useState<WechatMiniTabConfig["tabs"]>([]);
  const [tabBarOpen, setTabBarOpen] = useState(false);
  const [tabBarSaving, setTabBarSaving] = useState(false);
  const [deleting, setDeleting] = useState(false);

  const dirty = useMemo(() => {
    if (!doc) return false;
    return JSON.stringify(config) !== JSON.stringify(ensureMiniPageDraft(doc.draft_config));
  }, [config, doc]);

  const sensors = useSensors(useSensor(PointerSensor, { activationConstraint: { distance: 6 } }));

  useEffect(() => {
    if (!accountId) return;
    void fetchWechatMiniGroups(accountId)
      .then((data) => setGroupOptions(data.items.map((group) => ({ value: group.id, label: group.name }))))
      .catch(() => setGroupOptions([]));
    void fetchWechatMiniReviewVersion(accountId)
      .then((data) => {
        setReviewVersion(data.review_version);
        setReviewVersionInput(data.review_version);
      })
      .catch(() => setReviewVersion(""));
    void fetchWechatMiniTabBar(accountId)
      .then((data) => setTabBar(data.tabs || []))
      .catch(() => setTabBar([]));
    void fetchMiniOpsBindings(accountId)
      .then((data) => setOpsBindings(data.items.filter((item) => item.enabled && item.channel !== "official")))
      .catch(() => setOpsBindings([]));
  }, [accountId]);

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
      const items = pageList.items.filter((item) =>
        isAppDecoration ? isAppPageKey(item.page_key) : !isAppPageKey(item.page_key)
      );
      const exists = (key: string) => items.some((item) => item.page_key === key);
      const autoCreate = !!requestedPageKey && nextPageKey === requestedPageKey && !exists(nextPageKey);
      const fallbackPageKey = isAppDecoration ? "app_home" : "home";
      const target =
        nextPageKey === "mine" || exists(nextPageKey) || autoCreate ? nextPageKey : fallbackPageKey;
      if (target !== nextPageKey) {
        setPages(items);
        setPageKey(target);
        return;
      }
      let data = await fetchWechatMiniPage(nextAccountId, target);
      if (autoCreate) {
        const draft = ensureMiniPageDraft(data.draft_config);
        if (!draft.components.length) {
          draft.components = [createMiniPageBlock("albums")];
        }
        if (!draft.title || draft.title === "页面" || draft.title === target) {
          draft.title = target === "app_home" ? "App 首页" : target.startsWith("app_") ? target.slice(4) : target;
        }
        data = await saveWechatMiniPage(nextAccountId, target, draft);
        items.push(data);
      }
      setPages(items);
      setDoc(data);
      setAccessMode((data.access_mode || "public") as typeof accessMode);
      setAccessGroups(data.access_groups || []);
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
    let key = newPageKey.trim().toLowerCase();
    if (isAppDecoration && key && !key.startsWith("app_")) {
      key = `app_${key}`;
    }
    if (isAppDecoration && !key) {
      message.warning("请输入子页面标识");
      return;
    }
    if (!/^[a-z][a-z0-9_]{1,30}$/.test(key)) {
      message.warning("页面标识需为 2-31 位小写字母、数字或下划线，并以字母开头");
      return;
    }
    if (!isAppDecoration && isAppPageKey(key)) {
      message.warning("页面标识不能以 app_ 开头，该前缀为 App 装修专用");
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
      message.success(isAppDecoration ? "App 子页面已创建，保存并发布后即可在 App 内跳转" : "页面已创建，保存并发布后即可从小程序跳转");
    } catch (error) {
      message.error(error instanceof Error ? error.message : "创建页面失败");
    } finally {
      setCreating(false);
    }
  };

  const removePage = async (targetKey: string) => {
    if (!accountId) return;
    setDeleting(true);
    try {
      await deleteWechatMiniPage(accountId, targetKey);
      message.success("页面已删除");
      const remaining = pages.filter((item) => item.page_key !== targetKey);
      setPages(remaining);
      if (pageKey === targetKey) {
        setPageKey(isAppDecoration ? "app_home" : "home");
      }
      void fetchWechatMiniTabBar(accountId)
        .then((data) => setTabBar(data.tabs || []))
        .catch(() => {});
    } catch (error) {
      message.error(error instanceof Error ? error.message : "删除页面失败");
    } finally {
      setDeleting(false);
    }
  };

  const saveTabBar = async (nextTabs: WechatMiniTabItem[]) => {
    if (!accountId) return;
    setTabBarSaving(true);
    try {
      const data = await saveWechatMiniTabBar(accountId, nextTabs);
      setTabBar(data.tabs || []);
      message.success("底部导航已保存并生效");
    } catch (error) {
      message.error(error instanceof Error ? error.message : "保存底部导航失败");
    } finally {
      setTabBarSaving(false);
    }
  };

  const patchConfig = (patch: Partial<MiniPageDraftConfig>) => {
    setConfig((current) => ({ ...current, ...patch }));
  };

  const focusPreviewBlock = (blockId: string) => {
    setPreviewFocus(blockId);
    requestAnimationFrame(() => {
      document.getElementById(`block-${blockId}`)?.scrollIntoView({ behavior: "smooth", block: "center" });
    });
    if (focusTimer.current) window.clearTimeout(focusTimer.current);
    focusTimer.current = window.setTimeout(() => setPreviewFocus(null), 1800);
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
      const copy = cloneBlockWithNewIds(current.components[index]);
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
      const data = await saveWechatMiniPage(accountId, pageKey, sanitizeDraftConfig(config));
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

  const handleReviewVersionSave = async () => {
    if (!accountId) return;
    setReviewVersionLoading(true);
    try {
      const data = await saveWechatMiniReviewVersion(accountId, reviewVersionInput.trim());
      setReviewVersion(data.review_version);
      setReviewVersionInput(data.review_version);
      message.success(data.review_version ? `已设置审核版本 ${data.review_version}` : "已清除审核版本");
    } catch (error) {
      message.error(error instanceof Error ? error.message : "设置失败");
    } finally {
      setReviewVersionLoading(false);
    }
  };

  const publish = async () => {
    if (!accountId) return;
    if (!config.components.length && pageKey !== "mine") {
      message.warning("至少添加一个组件后再发布");
      return;
    }
    setPublishing(true);
    try {
      const saved = await saveWechatMiniPage(accountId, pageKey, sanitizeDraftConfig(config));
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

  useEffect(() => {
    if (accessMode === "grant" && accountId && !accessData && !accessLoading) {
      void loadAccess(1, "");
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [accessMode, accountId, accessData]);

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
        user_ids: accessMode === "grant" ? accessSelected : undefined,
        group_ids: accessMode === "group" || accessMode === "group_key" ? accessGroups : undefined,
        access_code: accessMode === "key" || accessMode === "group_key" ? accessCode.trim() : "",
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
      setAccessCode("");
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

  const pageOptions = useMemo(() => {
    const items = pages.map((item) => ({ page_key: item.page_key, title: item.title }));
    if (!isAppDecoration && !items.some((item) => item.page_key === "mine")) {
      items.push({ page_key: "mine", title: "我的" });
    }
    return items;
  }, [pages, isAppDecoration]);
  const isMinePage = pageKey === "mine";
  const palette = isMinePage
    ? PALETTE.filter((item) => item.type !== "profile" && item.type !== "reader")
    : isAppDecoration
      ? PALETTE
      : PALETTE.filter((item) => item.type !== "reader");

  if (viewMode === "ui" && !isAppDecoration) {
    return (
      <Space direction="vertical" size="middle" style={{ width: "100%" }}>
        <Segmented
          value={viewMode}
          onChange={(value) => setViewMode(value as "pages" | "ui")}
          options={[
            { value: "pages", label: "页面装修" },
            { value: "ui", label: "界面配置" },
          ]}
        />
        <WechatMiniUiPage />
      </Space>
    );
  }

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
      {isAppDecoration ? null : (
        <Segmented
          value={viewMode}
          onChange={(value) => setViewMode(value as "pages" | "ui")}
          options={[
            { value: "pages", label: "页面装修" },
            { value: "ui", label: "界面配置" },
          ]}
        />
      )}
      <Card>
        <Row gutter={[16, 12]} align="middle">
          <Col flex="auto">
            <Space align="center" wrap>
              <Button icon={<ArrowLeftOutlined />} onClick={() => navigate(isAppDecoration ? "/app/manage" : "/wechat/miniprogram")}>返回</Button>
              <Title level={4} style={{ margin: 0 }}>{isAppDecoration ? "App 装修" : "小程序装修"}</Title>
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
                options={pageOptions.map((item) => ({
                  value: item.page_key,
                  label: isAppDecoration
                    ? `${item.title || item.page_key} (${item.page_key})`
                    : item.page_key === "mine" ? "我的（固定页面）" : item.page_key === "review" ? "审核页" : `${item.title || item.page_key} (${item.page_key})`,
                }))}
                placeholder={isAppDecoration ? "选择 App 页面" : "选择页面"}
              />
              {isMinePage ? <Tag color="blue">固定页面</Tag> : null}
              {pageKey === "review" ? <Tag color="orange">审核专用页</Tag> : null}
              <Button icon={<PlusOutlined />} onClick={() => setCreateOpen(true)}>{isAppDecoration ? "新建子页面" : "新建页面"}</Button>
              {!isMinePage && pageKey !== "home" && pageKey !== "review" && pageKey !== "app_home" ? (
                <Popconfirm
                  title="删除页面"
                  description={`确定删除页面「${pageKey}」？装修内容与历史版本将一并删除，且无法恢复。`}
                  okText="删除"
                  cancelText="取消"
                  okButtonProps={{ danger: true, loading: deleting }}
                  onConfirm={() => void removePage(pageKey)}
                >
                  <Button danger icon={<DeleteOutlined />} loading={deleting}>删除页面</Button>
                </Popconfirm>
              ) : null}
              {doc ? <Tag color={doc.published_version ? "green" : "default"}>线上 v{doc.published_version}</Tag> : null}
              {dirty ? <Tag color="orange">有未保存修改</Tag> : <Tag>已同步</Tag>}
              {isAppDecoration ? null : (
                <>
              <Button icon={<MobileOutlined />} onClick={() => setTabBarOpen(true)}>底部导航</Button>
              <Tooltip title="设置审核版本号后，该版本的用户将看到审核页；清空后恢复正常。版本号需与小程序代码中的 version 一致">
                <Space>
                  <Text type="secondary" style={{ fontSize: 12 }}>审核版本</Text>
                  <Input
                    style={{ width: 100 }}
                    size="small"
                    placeholder="如 2.7.11"
                    value={reviewVersionInput}
                    onChange={(e) => setReviewVersionInput(e.target.value)}
                    onPressEnter={handleReviewVersionSave}
                  />
                  <Button size="small" type="link" loading={reviewVersionLoading} onClick={handleReviewVersionSave}>保存</Button>
                </Space>
              </Tooltip>
              {reviewVersion ? <Tag color="red">审核中 v{reviewVersion}</Tag> : null}
                </>
              )}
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
            <Card size="small" title={isMinePage ? "我的页组件库" : "组件库"} style={{ position: "sticky", top: 84 }}>
              <Space direction="vertical" size={6} style={{ width: "100%" }}>
                {isMinePage ? (
                  <Alert
                    type="info"
                    showIcon
                    style={{ marginBottom: 6 }}
                    message="仅装修原生个人中心下方区域"
                    description="原生头像、昵称、积分和功能入口固定保留；资料卡组件已从组件库移除。"
                  />
                ) : null}
                {palette.map((item) => (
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
            <Card size="small" title={isMinePage ? "我的页面设置" : "页面设置"} style={{ marginBottom: 16 }}>
              <Space direction="vertical" size={12} style={{ width: "100%" }}>
                {isMinePage ? (
                  <>
                    <Alert
                      type="info"
                      showIcon
                      message="控制我的页面各区域的显示与隐藏，装修组件区域也可单独控制"
                    />
                    <div>
                      <Text type="secondary" style={{ fontSize: 12, display: "block", marginBottom: 8 }}>区域显隐</Text>
                      <Space direction="vertical" size={8} style={{ width: "100%" }}>
                        {[
                          { key: "hero", label: "头像昵称区域" },
                          { key: "stats", label: "统计卡片（相册/解锁/收藏）" },
                          { key: "points", label: "积分与签到" },
                          { key: "diy", label: "装修组件区域" },
                          { key: "functions", label: "功能入口" },
                          { key: "notify", label: "通知与邀请" },
                          { key: "settings", label: "设置与帮助" },
                        ].map((section) => (
                          <div key={section.key} style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
                            <Text style={{ fontSize: 13 }}>{section.label}</Text>
                            <Switch
                              size="small"
                              checked={config.sections?.[section.key] !== false}
                              onChange={(checked) =>
                                patchConfig({
                                  sections: { ...config.sections, [section.key]: checked }
                                })
                              }
                            />
                          </div>
                        ))}
                      </Space>
                    </div>
                    <Alert type="info" showIcon message="下方主题色只影响装修区域，原生个人中心保持小程序默认样式。" />
                  </>
                ) : isAppDecoration ? (
                  <>
                    <Alert
                      type="info"
                      showIcon
                      message={pageKey === "app_home" ? "App 首页读取本页已发布配置；广告、订阅、服务、视频组件在 App 端暂不展示。" : `App 子页面 ${pageKey}：App 端按该 page_key 打开；不支持或未发布的组件会回落原生页。`}
                    />
                    <Alert
                      type="warning"
                      showIcon
                      message="保存草稿不会改变线上页面，点击「发布」后 App 才会加载新的装修。"
                    />
                    <div>
                      <Text type="secondary" style={{ fontSize: 12 }}>页面标题</Text>
                      <Input value={config.title} maxLength={64} onChange={(event) => patchConfig({ title: event.target.value })} />
                    </div>
                  </>
                ) : (
                  <>
                    <Alert
                      type="info"
                      showIcon
                      message={
                        pageKey === "home"
                          ? "首页路径为 /pages/index/index。"
                          : `当前页面标识：${pageKey}，页面路径为 /pages/diy/diy?pageKey=${pageKey}。`
                      }
                    />
                    <div>
                      <Text type="secondary" style={{ fontSize: 12 }}>设为小程序首页</Text>
                      <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                        <Switch
                          size="small"
                          checked={Boolean(config.is_home)}
                          onChange={(checked) => patchConfig({ is_home: checked })}
                        />
                        <Text type="secondary" style={{ fontSize: 12 }}>
                          开启后用户打开小程序将直接进入此页面
                        </Text>
                      </div>
                    </div>
                    <div>
                      <Text type="secondary" style={{ fontSize: 12 }}>单页显示</Text>
                      <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                        <Switch
                          size="small"
                          checked={Boolean(config.single_page)}
                          onChange={(checked) => patchConfig({ single_page: checked })}
                        />
                        <Text type="secondary" style={{ fontSize: 12 }}>
                          开启后页面左上角不显示返回/主页按钮，适合作为独立落地页
                        </Text>
                      </div>
                    </div>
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
                            { value: "key", label: "密钥访问" },
                            { value: "group", label: "指定用户组" },
                            { value: "group_key", label: "用户组或密钥" },
                          ]}
                        />
                        {accessMode === "group" || accessMode === "group_key" ? (
                          <Select
                            mode="multiple"
                            style={{ minWidth: 220 }}
                            placeholder="选择可访问的用户组"
                            value={accessGroups}
                            onChange={(value) => setAccessGroups(value)}
                            optionFilterProp="label"
                            options={groupOptions}
                          />
                        ) : null}
                        {accessMode === "grant" ? (
                          <Button onClick={() => void openAccess()}>管理授权用户</Button>
                        ) : null}
                        {accessMode === "key" || accessMode === "group_key" ? (
                          <Input.Password
                            style={{ width: 220 }}
                            value={accessCode}
                            placeholder={doc?.has_access_code ? "已设置密钥，留空则不修改" : "设置访问密钥"}
                            onChange={(event) => setAccessCode(event.target.value)}
                          />
                        ) : null}
                        {accessMode !== (doc?.access_mode || "public") ||
                        ((accessMode === "key" || accessMode === "group_key") && accessCode.trim()) ||
                        accessGroups.join(",") !== (doc?.access_groups || []).join(",") ? (
                          <Button type="primary" loading={accessSaving} onClick={() => void saveAccess()}>
                            保存权限
                          </Button>
                        ) : null}
                      </Space>
                      <Paragraph type="secondary" style={{ margin: "6px 0 0", fontSize: 12 }}>
                        公开访问无需登录；指定用户授权仅对勾选的微信用户开放；用户组模式仅限所选用户组成员；「用户组或密钥」允许成员直接进入，其他人输入密钥后也可访问。
                      </Paragraph>
                    </div>
                  </>
                )}
                {!isAppDecoration ? (
                  <div>
                    <Text type="secondary" style={{ fontSize: 12 }}>允许分享</Text>
                    <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                      <Switch
                        size="small"
                        checked={config.share_enabled !== false}
                        onChange={(checked) => patchConfig({ share_enabled: checked })}
                      />
                      <Text type="secondary" style={{ fontSize: 12 }}>
                        {isMinePage
                          ? "关闭后隐藏右上角转发菜单、复制链接与「邀请好友」入口"
                          : "关闭后隐藏右上角转发/朋友圈菜单与页面内复制链接入口"}
                      </Text>
                    </div>
                  </div>
                ) : null}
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
              title={`${isMinePage ? "我的页组件" : "页面组件"} (${config.components.length})`}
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
                        opsBindings={opsBindings}
                        accountId={accountId}
                        groups={groupOptions}
                        focused={previewFocus === block.id}
                      />
                    ))}
                  </SortableContext>
                </DndContext>
              ) : (
                <Empty description={isMinePage ? "未添加装修组件，发布后仅显示原生个人中心" : "从左侧组件库添加第一个组件"} />
              )}
            </Card>
          </Col>

          <Col xs={24} xl={8}>
            <Card size="small" title={<Space><MobileOutlined />实时预览</Space>} style={{ position: "sticky", top: 84 }}>
              <Paragraph type="secondary" style={{ marginTop: -4, fontSize: 12 }}>
                预览按 375px 手机宽度渲染，实际效果以微信小程序为准。
              </Paragraph>
              <MiniPreview
                config={config}
                bindings={bindings}
                pageKey={pageKey}
                onSelectBlock={focusPreviewBlock}
                selectedBlockId={previewFocus}
              />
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
                    avatar={item.avatar_url ? <Avatar src={item.avatar_url} /> : undefined}
                    title={<Space><Text strong>{item.nickname || item.subject}</Text>{item.nickname ? <Text type="secondary" style={{ fontSize: 11 }}>{item.subject}</Text> : null}{item.unionid_bound ? <Tag color="green">unionid</Tag> : null}</Space>}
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
        title={isAppDecoration ? "新建 App 子页面" : "新建万能页面"}
        open={createOpen}
        confirmLoading={creating}
        onCancel={() => setCreateOpen(false)}
        onOk={() => void createPage()}
        okText="创建"
      >
        <Space direction="vertical" size={12} style={{ width: "100%" }}>
          <div>
            <Text type="secondary" style={{ fontSize: 12 }}>
              {isAppDecoration ? "页面标识（自动加 app_ 前缀，用于 App 内跳转）" : "页面标识（用于路径与跳转）"}
            </Text>
            <Input
              value={newPageKey}
              placeholder={isAppDecoration ? "如：about（自动生成为 app_about）" : "如：about、notice_2026"}
              onChange={(event) => setNewPageKey(event.target.value)}
            />
          </div>
          <div>
            <Text type="secondary" style={{ fontSize: 12 }}>页面标题</Text>
            <Input value={newPageTitle} placeholder="如：关于我们" onChange={(event) => setNewPageTitle(event.target.value)} />
          </div>
          <Text type="secondary" style={{ fontSize: 12 }}>
            {isAppDecoration
              ? "创建后 App 端可在子页面入口按该 page_key 打开，保存并发布后生效；不支持的组件会回落原生页。"
              : "创建后可在组件中使用「万能页面」跳转，保存并发布后生效。"}
          </Text>
        </Space>
      </Modal>

      <Drawer
        title="底部导航配置"
        width={560}
        open={tabBarOpen}
        onClose={() => setTabBarOpen(false)}
        extra={
          <Button type="primary" loading={tabBarSaving} onClick={() => void saveTabBar(tabBar)}>
            保存并生效
          </Button>
        }
      >
        <Space direction="vertical" size={16} style={{ width: "100%" }}>
          <Alert
            type="info"
            showIcon
            message="最多 5 个标签，至少保留 2 个可见。自定义页面标签最多 3 个，需先创建并发布对应页面。保存后小程序端下次打开或下拉刷新时生效。"
          />
          {tabBar.map((tab, index) => {
            const pageChoices = pages
              .filter((item) => !["home", "mine", "review"].includes(item.page_key))
              .map((item) => ({ value: item.page_key, label: `${item.title || item.page_key} (${item.page_key})` }));
            return (
              <Card
                key={`${tab.type}-${tab.page_key || index}`}
                size="small"
                title={
                  <Space>
                    <Tag color={tab.type === "home" ? "blue" : tab.type === "mine" ? "green" : "purple"}>
                      {tab.type === "home" ? "首页" : tab.type === "mine" ? "我的" : "自定义页面"}
                    </Tag>
                    <Text type="secondary" style={{ fontSize: 12 }}>{tab.text}</Text>
                  </Space>
                }
                extra={
                  <Space>
                    <Switch
                      size="small"
                      checked={tab.visible !== false}
                      onChange={(checked) => {
                        setTabBar((current) => current.map((item, i) => (i === index ? { ...item, visible: checked } : item)));
                      }}
                    />
                    <Button
                      size="small"
                      icon={<DeleteOutlined />}
                      disabled={tab.type === "home" || tab.type === "mine"}
                      onClick={() => setTabBar((current) => current.filter((_, i) => i !== index))}
                    />
                  </Space>
                }
              >
                <Space direction="vertical" size={8} style={{ width: "100%" }}>
                  <div>
                    <Text type="secondary" style={{ fontSize: 12 }}>标签名称（最多 6 字）</Text>
                    <Input
                      maxLength={6}
                      value={tab.text}
                      onChange={(event) => {
                        const value = event.target.value;
                        setTabBar((current) => current.map((item, i) => (i === index ? { ...item, text: value } : item)));
                      }}
                    />
                  </div>
                  <div>
                    <Text type="secondary" style={{ fontSize: 12 }}>内置图标</Text>
                    <Select
                      style={{ width: "100%" }}
                      value={tab.icon || undefined}
                      placeholder="选择内置图标"
                      options={[
                        { value: "home", label: "首页" },
                        { value: "user", label: "我的" },
                        { value: "grid", label: "宫格" },
                        { value: "star", label: "星标" },
                        { value: "heart", label: "喜欢" },
                        { value: "bell", label: "通知" },
                        { value: "gift", label: "礼品" },
                        { value: "search", label: "搜索" },
                        { value: "fire", label: "热门" },
                        { value: "diamond", label: "精选" },
                        { value: "bookmark", label: "收藏" },
                        { value: "camera", label: "相机" },
                        { value: "photo", label: "相册" },
                        { value: "shop", label: "商城" },
                        { value: "chat", label: "消息" },
                      ]}
                      onChange={(value) => {
                        setTabBar((current) => current.map((item, i) => (i === index ? { ...item, icon: value || "" } : item)));
                      }}
                    />
                  </div>
                  <div>
                    <Text type="secondary" style={{ fontSize: 12 }}>自定义图标 URL（选填，覆盖内置图标）</Text>
                    <Input
                      placeholder="https://... 建议 PNG/SVG，透明底，48x48"
                      value={tab.icon_url || ""}
                      onChange={(event) => {
                        const value = event.target.value;
                        setTabBar((current) => current.map((item, i) => (i === index ? { ...item, icon_url: value } : item)));
                      }}
                    />
                    {tab.icon_url ? (
                      <div style={{ display: "flex", alignItems: "center", gap: 8, marginTop: 4 }}>
                        <img src={tab.icon_url} alt="icon" style={{ width: 24, height: 24, objectFit: "contain" }} onError={(e) => { (e.target as HTMLImageElement).style.display = "none"; }} />
                        <Text type="secondary" style={{ fontSize: 11 }}>预览</Text>
                        <Button size="small" type="link" danger onClick={() => {
                          setTabBar((current) => current.map((item, i) => (i === index ? { ...item, icon_url: "" } : item)));
                        }}>清除</Button>
                      </div>
                    ) : null}
                  </div>
                  <div>
                    <Text type="secondary" style={{ fontSize: 12 }}>选中态图标 URL（选填）</Text>
                    <Input
                      placeholder="https://... tab 选中时的图标"
                      value={tab.icon_active_url || ""}
                      onChange={(event) => {
                        const value = event.target.value;
                        setTabBar((current) => current.map((item, i) => (i === index ? { ...item, icon_active_url: value } : item)));
                      }}
                    />
                    {tab.icon_active_url ? (
                      <div style={{ display: "flex", alignItems: "center", gap: 8, marginTop: 4 }}>
                        <img src={tab.icon_active_url} alt="icon-active" style={{ width: 24, height: 24, objectFit: "contain" }} onError={(e) => { (e.target as HTMLImageElement).style.display = "none"; }} />
                        <Text type="secondary" style={{ fontSize: 11 }}>预览</Text>
                        <Button size="small" type="link" danger onClick={() => {
                          setTabBar((current) => current.map((item, i) => (i === index ? { ...item, icon_active_url: "" } : item)));
                        }}>清除</Button>
                      </div>
                    ) : null}
                  </div>
                  {tab.type === "page" ? (
                    <div>
                      <Text type="secondary" style={{ fontSize: 12 }}>绑定页面</Text>
                      <Select
                        style={{ width: "100%" }}
                        value={tab.page_key}
                        placeholder="选择自定义页面"
                        options={pageChoices}
                        onChange={(value) => {
                          setTabBar((current) => current.map((item, i) => (i === index ? { ...item, page_key: value } : item)));
                        }}
                      />
                    </div>
                  ) : null}
                </Space>
              </Card>
            );
          })}
          {tabBar.length < 5 ? (
            <Button
              type="dashed"
              block
              icon={<PlusOutlined />}
              onClick={() => {
                const usedKeys = new Set(tabBar.map((item) => item.page_key).filter(Boolean));
                const next = pages.find(
                  (item) =>
                    !["home", "mine", "review"].includes(item.page_key) &&
                    !usedKeys.has(item.page_key)
                );
                if (!next) {
                  message.warning("没有可绑定的自定义页面，请先创建页面");
                  return;
                }
                setTabBar((current) => [
                  ...current,
                  { type: "page", text: next.title || "新标签", icon: "grid", visible: true, page_key: next.page_key },
                ]);
              }}
            >
              添加自定义页面标签
            </Button>
          ) : null}
        </Space>
      </Drawer>
    </Space>
  );
}
