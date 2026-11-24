import {
  Button,
  Card,
  Col,
  DatePicker,
  Empty,
  Input,
  InputNumber,
  Progress,
  Row,
  Select,
  Space,
  Spin,
  Tabs,
  Tag,
  Typography,
  message,
} from "antd";
import { DeleteOutlined, ReloadOutlined, ThunderboltOutlined } from "@ant-design/icons";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import dayjs from "dayjs";

import {
  batchGenerateWechatDraft,
  fetchWechatAccounts,
  fetchWechatDraft,
  fetchWechatImagePlatforms,
  fetchWechatPlatformImages,
  fetchWechatStbAlbums,
  fetchWechatStbImages,
} from "../../lib/api";
import { wechatImageUrl } from "../../lib/image-url";
import type { WechatAccount, WechatPlatformImage, WechatStbImage } from "../../types";

const { Text, Title } = Typography;

const PLATFORM_LABELS: Record<string, string> = {
  xhs: "小红书",
  douyin: "抖音",
  weibo: "微博",
  ins: "Instagram",
  x: "X",
};

const LAYOUT_OPTIONS = [
  { value: "grid", label: "宫格图（多列等分）" },
  { value: "sliding", label: "滑动图（左右横滑）" },
  { value: "concatenated", label: "连体图（一行拼接）" },
  { value: "big_multi", label: "大多图（首图可见其余隐藏）" },
  { value: "single", label: "单图（仅首图）" },
  { value: "newspic", label: "文章（一大图+多小图）" },
  { value: "single_multi", label: "单（多图）（首图显示，其余隐藏可滑看）" },
];

type SelectedItem = {
  key: string;
  assetId?: number;
  url?: string;
  filename?: string;
  preview: string;
  source: "platform" | "stb";
};

type PoolImage = {
  key: string;
  preview: string;
  item: SelectedItem;
};

type DraftPoolProps = {
  onCreated?: () => void;
};

export function WechatDraftPool({ onCreated }: DraftPoolProps) {
  const [accounts, setAccounts] = useState<WechatAccount[]>([]);
  const [accountId, setAccountId] = useState<number>();
  const [sourceTab, setSourceTab] = useState<"platform" | "stb">("platform");

  const [platforms, setPlatforms] = useState<{ platform: string; image_count: number }[]>([]);
  const [platform, setPlatform] = useState("");
  const [keyword, setKeyword] = useState("");
  const [platformImages, setPlatformImages] = useState<WechatPlatformImage[]>([]);
  const [albumList, setAlbumList] = useState<{ id: string; name: string }[]>([]);
  const [albumId, setAlbumId] = useState("");
  const [stbImages, setStbImages] = useState<WechatStbImage[]>([]);
  const [loading, setLoading] = useState(false);

  const [selected, setSelected] = useState<Record<string, SelectedItem>>({});
  const [layout, setLayout] = useState("grid");
  const [columns, setColumns] = useState(3);
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [randomCount, setRandomCount] = useState<number>(9);
  const [businessDay, setBusinessDay] = useState<dayjs.Dayjs>(() => dayjs());

  const [generating, setGenerating] = useState(false);
  const [progress, setProgress] = useState<{ done: number; total: number; step?: string } | null>(null);

  const dragRef = useRef<{ active: boolean; lastIndex: number; mode: "add" | "remove" }>({
    active: false,
    lastIndex: -1,
    mode: "add",
  });
  const pollTimer = useRef<number | null>(null);

  const selectedList = useMemo(() => Object.values(selected), [selected]);

  const currentImages: PoolImage[] = useMemo(() => {
    if (sourceTab === "platform") {
      return platformImages.map((item) => {
        const key = `asset:${item.id}`;
        return {
          key,
          preview: item.url,
          item: {
            key,
            assetId: item.id,
            filename: item.filename,
            preview: item.url,
            source: "platform",
          },
        };
      });
    }
    return stbImages.map((item) => {
      const key = `url:${item.raw_url || item.url}`;
      return {
        key,
        preview: wechatImageUrl(item.thumb || item.url),
        item: {
          key,
          url: item.raw_url || item.url,
          filename: item.filename || "",
          preview: wechatImageUrl(item.thumb || item.url),
          source: "stb",
        },
      };
    });
  }, [sourceTab, platformImages, stbImages]);

  useEffect(() => {
    void fetchWechatAccounts().then((data) => {
      const enabled = data.items.filter((item) => item.enabled);
      setAccounts(enabled);
      setAccountId((current) => current ?? enabled[0]?.id);
    });
    void fetchWechatImagePlatforms().then((items) =>
      setPlatforms(items.filter((item) => item.image_count > 0))
    );
    void fetchWechatStbAlbums().then(setAlbumList);
  }, []);

  const loadPlatform = useCallback(async () => {
    setLoading(true);
    try {
      const data = await fetchWechatPlatformImages({
        platform,
        keyword,
        page_size: 100,
      });
      setPlatformImages(data.items.filter((item) => item.media_type !== "video"));
    } finally {
      setLoading(false);
    }
  }, [platform, keyword]);

  const loadStb = useCallback(async () => {
    setLoading(true);
    try {
      const data = await fetchWechatStbImages({ album_id: albumId, page_size: 100 });
      setStbImages(data.items.filter((item) => item.media_type !== "video"));
    } finally {
      setLoading(false);
    }
  }, [albumId]);

  useEffect(() => {
    if (sourceTab === "platform") void loadPlatform();
    else void loadStb();
  }, [sourceTab, loadPlatform, loadStb]);

  useEffect(() => {
    const stop = () => {
      dragRef.current.active = false;
    };
    window.addEventListener("mouseup", stop);
    return () => {
      window.removeEventListener("mouseup", stop);
      if (pollTimer.current) window.clearInterval(pollTimer.current);
    };
  }, []);

  const isSelected = (key: string) => Boolean(selected[key]);

  const applySelection = (keys: string[], mode: "add" | "remove") => {
    setSelected((current) => {
      const next = { ...current };
      for (const key of keys) {
        const found = currentImages.find((image) => image.key === key);
        if (!found) continue;
        if (mode === "add") next[key] = found.item;
        else delete next[key];
      }
      return next;
    });
  };

  const handleMouseDown = (index: number) => {
    const image = currentImages[index];
    if (!image) return;
    const mode = isSelected(image.key) ? "remove" : "add";
    dragRef.current = { active: true, lastIndex: index, mode };
    applySelection([image.key], mode);
  };

  const handleMouseEnter = (index: number) => {
    if (!dragRef.current.active) return;
    const start = dragRef.current.lastIndex;
    const [from, to] = start <= index ? [start, index] : [index, start];
    const keys: string[] = [];
    for (let cursor = from; cursor <= to; cursor += 1) {
      const image = currentImages[cursor];
      if (image) keys.push(image.key);
    }
    applySelection(keys, dragRef.current.mode);
    dragRef.current.lastIndex = index;
  };

  const randomPick = () => {
    const pool = currentImages.filter((image) => !isSelected(image.key));
    if (!pool.length) {
      message.info("当前范围内已全部选中");
      return;
    }
    const count = Math.max(1, Math.min(randomCount || 1, pool.length));
    const shuffled = [...pool].sort(() => Math.random() - 0.5).slice(0, count);
    applySelection(
      shuffled.map((image) => image.key),
      "add"
    );
  };

  const startPoll = (draftId: number) => {
    if (pollTimer.current) window.clearInterval(pollTimer.current);
    pollTimer.current = window.setInterval(async () => {
      try {
        const draft = await fetchWechatDraft(draftId);
        if (draft.progress) setProgress(draft.progress);
        if (["local", "submitted", "published"].includes(draft.status)) {
          if (pollTimer.current) window.clearInterval(pollTimer.current);
          pollTimer.current = null;
          setGenerating(false);
          setProgress(null);
          message.success(`草稿 #${draft.id} 已生成`);
          setSelected({});
          onCreated?.();
        } else if (draft.status === "error") {
          if (pollTimer.current) window.clearInterval(pollTimer.current);
          pollTimer.current = null;
          setGenerating(false);
          setProgress(null);
          message.error(draft.wx_error_message || "草稿生成失败");
        }
      } catch {
        // 保持轮询，等待后台任务
      }
    }, 1500);
  };

  const handleGenerate = async () => {
    if (!accountId) {
      message.error("请先选择公众号");
      return;
    }
    if (!selectedList.length) {
      message.error("请先选择图片");
      return;
    }
    setGenerating(true);
    setProgress({ done: 0, total: selectedList.length, step: "准备中" });
    try {
      const result = await batchGenerateWechatDraft({
        account_id: accountId,
        layout,
        columns,
        title: title.trim(),
        description,
        items: selectedList.map((item) =>
          item.assetId ? { asset_id: item.assetId } : { url: item.url, filename: item.filename }
        ),
        business_day: businessDay ? businessDay.format("YYYY-MM-DD") : "",
      });
      startPoll(result.id);
    } catch {
      setGenerating(false);
      setProgress(null);
      message.error("草稿生成失败，请检查图片是否可用");
    }
  };

  const percent = progress && progress.total > 0 ? Math.min(100, Math.round((progress.done / progress.total) * 100)) : 0;

  return (
    <Space direction="vertical" size={16} style={{ width: "100%" }}>
      <Card>
        <Row gutter={[12, 12]} align="middle">
          <Col>
            <Select
              style={{ minWidth: 180 }}
              placeholder="选择公众号"
              value={accountId}
              onChange={setAccountId}
              options={accounts.map((item) => ({ value: item.id, label: item.name || item.app_id }))}
            />
          </Col>
          <Col flex="auto">
            <Text type="secondary">
              从平台图片或 STB 相册挑选图片，按组件布局一次性生成草稿；已封装的图片会记录到「已入稿库」。
            </Text>
          </Col>
          <Col>
            <Space>
              <DatePicker
                value={businessDay}
                onChange={(value) => value && setBusinessDay(value)}
                allowClear={false}
                style={{ width: 130 }}
              />
              <InputNumber min={1} max={40} value={randomCount} onChange={(value) => setRandomCount(Number(value) || 1)} style={{ width: 80 }} />
              <Button icon={<ThunderboltOutlined />} onClick={randomPick}>随机选择</Button>
              <Button icon={<DeleteOutlined />} onClick={() => setSelected({})} disabled={!selectedList.length}>清空</Button>
            </Space>
          </Col>
        </Row>
      </Card>

      <Card
        title={
          <Tabs
            activeKey={sourceTab}
            onChange={(key) => setSourceTab(key as "platform" | "stb")}
            items={[
              { key: "platform", label: `平台图片（${platforms.reduce((sum, item) => sum + item.image_count, 0)}）` },
              { key: "stb", label: "相册图片" },
            ]}
          />
        }
        extra={
          <Space wrap>
            {sourceTab === "platform" ? (
              <>
                <Select
                  style={{ width: 140 }}
                  placeholder="全部平台"
                  allowClear
                  value={platform || undefined}
                  onChange={(value) => setPlatform(value || "")}
                  options={platforms.map((item) => ({
                    value: item.platform,
                    label: `${PLATFORM_LABELS[item.platform] || item.platform}（${item.image_count}）`,
                  }))}
                />
                <Input.Search
                  style={{ width: 200 }}
                  placeholder="搜索标题/作者"
                  allowClear
                  value={keyword}
                  onChange={(event) => setKeyword(event.target.value)}
                  onSearch={() => void loadPlatform()}
                />
              </>
            ) : (
              <Select
                style={{ width: 220 }}
                placeholder="全部相册"
                allowClear
                value={albumId || undefined}
                onChange={(value) => setAlbumId(value || "")}
                options={albumList.map((item) => ({ value: item.id, label: item.name }))}
              />
            )}
            <Button
              icon={<ReloadOutlined />}
              onClick={() => (sourceTab === "platform" ? void loadPlatform() : void loadStb())}
            >
              刷新
            </Button>
            <Tag color="blue">已选 {selectedList.length} 张</Tag>
          </Space>
        }
      >
        <Spin spinning={loading}>
          {currentImages.length ? (
            <div
              style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(140px, 1fr))", gap: 10, userSelect: "none" }}
            >
              {currentImages.map((image, index) => {
                const active = isSelected(image.key);
                return (
                  <div
                    key={image.key}
                    onMouseDown={() => handleMouseDown(index)}
                    onMouseEnter={() => handleMouseEnter(index)}
                    style={{
                      position: "relative",
                      borderRadius: 12,
                      overflow: "hidden",
                      cursor: "pointer",
                      border: active ? "2px solid #1878f3" : "1px solid #eef0f4",
                      boxShadow: active ? "0 0 0 2px rgba(24,120,243,0.12)" : "none",
                    }}
                  >
                    <img
                      src={image.preview}
                      alt=""
                      draggable={false}
                      style={{ width: "100%", height: 130, objectFit: "cover", display: "block" }}
                    />
                    {active ? (
                      <div
                        style={{
                          position: "absolute",
                          top: 6,
                          right: 6,
                          minWidth: 22,
                          height: 22,
                          borderRadius: 11,
                          background: "#1878f3",
                          color: "#fff",
                          fontSize: 12,
                          display: "flex",
                          alignItems: "center",
                          justifyContent: "center",
                          padding: "0 6px",
                        }}
                      >
                        {selectedList.findIndex((item) => item.key === image.key) + 1}
                      </div>
                    ) : null}
                  </div>
                );
              })}
            </div>
          ) : (
            <Empty description="暂无可用图片" image={Empty.PRESENTED_IMAGE_SIMPLE} />
          )}
        </Spin>
      </Card>

      <Card style={{ position: "sticky", bottom: 0, zIndex: 5 }}>
        <Row gutter={[12, 12]} align="middle">
          <Col>
            <Space>
              <Text strong>组件</Text>
              <Select style={{ width: 220 }} value={layout} onChange={setLayout} options={LAYOUT_OPTIONS} />
            </Space>
          </Col>
          {layout === "grid" ? (
            <Col>
              <Space>
                <Text>列数</Text>
                <InputNumber min={2} max={4} value={columns} onChange={(value) => setColumns(Number(value) || 3)} style={{ width: 70 }} />
              </Space>
            </Col>
          ) : null}
          <Col flex="auto">
            <Input
              placeholder="草稿标题（可留空）"
              maxLength={64}
              value={title}
              onChange={(event) => setTitle(event.target.value)}
            />
          </Col>
          <Col flex="auto">
            <Input
              placeholder="描述文字（可选，显示在图片上方）"
              maxLength={120}
              value={description}
              onChange={(event) => setDescription(event.target.value)}
            />
          </Col>
          <Col>
            <Button type="primary" loading={generating} onClick={() => void handleGenerate()}>
              生成草稿（{selectedList.length} 张）
            </Button>
          </Col>
        </Row>
        {progress ? (
          <div style={{ marginTop: 8 }}>
            <Progress percent={percent} status="active" />
            <Text type="secondary">
              {progress.step || "上传图片"} {progress.done}/{progress.total}
            </Text>
          </div>
        ) : null}
      </Card>
    </Space>
  );
}
