import {
  Button,
  Card,
  Empty,
  Input,
  Modal,
  Select,
  Space,
  Spin,
  Tabs,
  Tag,
  Typography,
  message,
} from "antd";
import { useEffect, useState } from "react";

import { thumbMediaUrl, videoThumbMediaUrl } from "../../lib/media";
import {
  fetchWechatImagePlatforms,
  fetchWechatMaterials,
  fetchWechatPlatformAssets,
  fetchWechatStbAlbums,
  fetchWechatStbAssets,
} from "../../lib/api";
import type {
  WechatMaterial,
  WechatPlatformImage,
  WechatStbImage,
} from "../../types";

const { Text } = Typography;

export type MiniMediaType = "image" | "video";

type Props = {
  open: boolean;
  accountId: number;
  mediaType: MiniMediaType;
  onCancel: () => void;
  onPick: (url: string) => void;
};

const PLATFORM_LABELS: Record<string, string> = {
  xhs: "小红书",
  douyin: "抖音",
  weibo: "微博",
  ins: "Instagram",
  x: "X",
};

function platformLabel(value: string): string {
  return PLATFORM_LABELS[value] || value || "未知平台";
}

export function MiniMediaPicker({ open, accountId, mediaType, onCancel, onPick }: Props) {
  const [tab, setTab] = useState("platform");
  const [loading, setLoading] = useState(false);
  const [manualUrl, setManualUrl] = useState("");

  const [platforms, setPlatforms] = useState<{ platform: string; image_count: number; video_count: number }[]>([]);
  const [platform, setPlatform] = useState("");
  const [platformKeyword, setPlatformKeyword] = useState("");
  const [platformItems, setPlatformItems] = useState<WechatPlatformImage[]>([]);

  const [albums, setAlbums] = useState<{ id: string; name: string }[]>([]);
  const [albumId, setAlbumId] = useState("");
  const [stbItems, setStbItems] = useState<WechatStbImage[]>([]);

  const [materials, setMaterials] = useState<WechatMaterial[]>([]);

  useEffect(() => {
    if (!open || !accountId) return;
    setTab("platform");
    setManualUrl("");
    setPlatformKeyword("");
    setPlatform("");
    setPlatformItems([]);
    setStbItems([]);
    setMaterials([]);
    void fetchWechatImagePlatforms(mediaType).then((items) => {
      setPlatforms(items);
      if (items.length) setPlatform(items[0].platform);
    }).catch(() => setPlatforms([]));
    void fetchWechatStbAlbums().then((items) => {
      setAlbums(items);
      if (items.length) setAlbumId(items[0].id);
    }).catch(() => setAlbums([]));
    if (mediaType === "image") {
      void fetchWechatMaterials({ account_id: accountId, media_type: "image", page_size: 100 })
        .then((data) => setMaterials(data.items))
        .catch(() => setMaterials([]));
    }
  }, [open, accountId, mediaType]);

  useEffect(() => {
    if (!open || tab !== "platform" || !platform) return;
    setLoading(true);
    fetchWechatPlatformAssets({
      media_type: mediaType,
      platform,
      keyword: platformKeyword,
      page_size: 60,
    })
      .then((data) => setPlatformItems(data.items))
      .catch(() => setPlatformItems([]))
      .finally(() => setLoading(false));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, tab, platform, platformKeyword, mediaType]);

  useEffect(() => {
    if (!open || tab !== "stb" || !albumId) return;
    setLoading(true);
    fetchWechatStbAssets({ media_type: mediaType, album_id: albumId, page_size: 80 })
      .then((data) => setStbItems(data.items))
      .catch(() => setStbItems([]))
      .finally(() => setLoading(false));
  }, [open, tab, albumId, mediaType]);

  const pick = (url: string) => {
    if (!url) {
      message.warning("该来源没有可用地址");
      return;
    }
    const absolute = url.startsWith("/") ? `${window.location.origin}${url}` : url;
    onPick(absolute);
    onCancel();
  };

  const assetCard = (key: string, url: string, label: string, onClick: () => void, poster = "") => (
    <Card
      key={key}
      hoverable
      size="small"
      onClick={onClick}
      styles={{ body: { padding: 8 } }}
    >
      {mediaType === "image" && url ? (
        <img src={thumbMediaUrl(url, "", 320)} alt={label} style={{ width: "100%", height: 96, objectFit: "cover", borderRadius: 6 }} />
      ) : mediaType === "video" && poster ? (
        <div style={{ position: "relative", height: 96, borderRadius: 6, overflow: "hidden", background: "#1f1f1f" }}>
          <img src={poster} alt={label} style={{ width: "100%", height: "100%", objectFit: "cover" }} />
          <span style={{ position: "absolute", inset: 0, display: "grid", placeItems: "center", color: "#fff", fontSize: 22, background: "rgba(0,0,0,0.28)" }}>▶</span>
        </div>
      ) : (
        <div
          style={{
            height: 96,
            borderRadius: 6,
            background: "#1f1f1f",
            color: "#bbb",
            display: "grid",
            placeItems: "center",
            fontSize: 12,
          }}
        >
          {mediaType === "video" ? "视频" : "无预览"}
        </div>
      )}
      <Text ellipsis style={{ fontSize: 12, display: "block", marginTop: 6 }}>{label || "未命名"}</Text>
    </Card>
  );

  const grid = (children: React.ReactNode[]) => (
    <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(130px, 1fr))", gap: 10 }}>
      {children}
    </div>
  );

  const platformTab = (
    <Space direction="vertical" size={12} style={{ width: "100%" }}>
      <Space wrap>
        <Select
          value={platform}
          style={{ width: 150 }}
          onChange={setPlatform}
          options={platforms.map((item) => ({
            value: item.platform,
            label: `${platformLabel(item.platform)} (${mediaType === "video" ? item.video_count : item.image_count})`,
          }))}
        />
        <Input.Search
          allowClear
          style={{ width: 240 }}
          placeholder="搜索笔记标题或作者"
          onSearch={setPlatformKeyword}
        />
      </Space>
      <Spin spinning={loading}>
        {platformItems.length ? (
          grid(
            platformItems.map((item) =>
              assetCard(
                String(item.id),
                mediaType === "image" ? item.url : "",
                item.note_title || item.filename || platformLabel(item.platform),
                () => pick(item.url),
                mediaType === "video" ? videoThumbMediaUrl(item.url, 480) : ""
              )
            )
          )
        ) : (
          <Empty description={loading ? "加载中" : "没有平台素材"} />
        )}
      </Spin>
    </Space>
  );

  const stbTab = (
    <Space direction="vertical" size={12} style={{ width: "100%" }}>
      <Select
        value={albumId}
        style={{ width: 240 }}
        onChange={setAlbumId}
        options={albums.map((item) => ({ value: item.id, label: item.name }))}
      />
      <Spin spinning={loading}>
        {stbItems.length ? (
          grid(
            stbItems.map((item) =>
              assetCard(
                item.id,
                item.thumb || item.url,
                item.filename,
                () => pick(item.raw_url || item.url),
                mediaType === "video" ? (item.thumb || videoThumbMediaUrl(item.raw_url || item.url, 480)) : ""
              )
            )
          )
        ) : (
          <Empty description={loading ? "加载中" : "该相册没有素材"} />
        )}
      </Spin>
    </Space>
  );

  const wechatTab = (
    <Spin spinning={loading}>
      {materials.length ? (
        grid(
          materials.map((item) =>
            assetCard(
              String(item.id),
              item.wx_url,
              item.filename,
              () => pick(item.wx_url)
            )
          )
        )
      ) : (
        <Empty description="微信素材库暂无图片" />
      )}
    </Spin>
  );

  const manualTab = (
    <Space direction="vertical" size={12} style={{ width: "100%" }}>
      <Text type="secondary">
        {mediaType === "video" ? "填写可直接播放的视频地址（mp4/m3u8）" : "填写图片地址，支持任意公网可访问链接"}
      </Text>
      <Input.TextArea
        rows={3}
        value={manualUrl}
        placeholder="https://..."
        onChange={(event) => setManualUrl(event.target.value)}
      />
      <Button type="primary" onClick={() => pick(manualUrl.trim())}>使用该地址</Button>
    </Space>
  );

  const items = [
    { key: "platform", label: "平台素材", children: platformTab },
    { key: "stb", label: "STB 相册", children: stbTab },
    ...(mediaType === "image" ? [{ key: "wechat", label: "微信素材", children: wechatTab }] : []),
    { key: "manual", label: "手动地址", children: manualTab },
  ];

  return (
    <Modal
      open={open}
      title={mediaType === "video" ? "选择视频" : "选择图片"}
      width={920}
      footer={null}
      onCancel={onCancel}
      destroyOnHidden
    >
      <Space direction="vertical" size={8} style={{ width: "100%" }}>
        <Space wrap>
        <Tag color="blue">{mediaType === "video" ? "视频" : "图片"}</Tag>
        <Text type="secondary" style={{ fontSize: 12 }}>
          {mediaType === "video" ? "只显示平台与 STB 相册中的视频素材" : "显示平台与 STB 相册中的图片素材"}
        </Text>
      </Space>
        <Tabs activeKey={tab} onChange={setTab} items={items} />
      </Space>
    </Modal>
  );
}
