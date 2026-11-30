import { Button, Card, Empty, Input, List, Modal, Select, Space, Spin, Tabs, Tag, Typography, message } from "antd";
import { useEffect, useMemo, useState } from "react";

import {
  fetchWechatImagePlatforms,
  fetchWechatMaterials,
  fetchWechatPlatformImages,
  fetchWechatStbAlbums,
  fetchWechatStbImages,
  importWechatMaterialFromAsset,
  importWechatMaterialFromUrl,
} from "../../lib/api";
import { wechatImageUrl } from "../../lib/image-url";
import type { WechatMaterial, WechatPlatformImage, WechatStbImage } from "../../types";

const { Text } = Typography;

export type PickedWechatImage = {
  mediaId: string;
  wxUrl: string;
  previewUrl: string;
  filename: string;
  source: "wechat" | "platform" | "stb";
};

type ImagePickerProps = {
  open: boolean;
  accountId: number;
  usage: "cover" | "newspic" | "content";
  multiple?: boolean;
  title?: string;
  onCancel: () => void;
  onPick: (items: PickedWechatImage[]) => void;
};

const PLATFORM_LABELS: Record<string, string> = {
  xhs: "小红书",
  douyin: "抖音",
  weibo: "微博",
  ins: "Instagram",
  x: "X",
};

function platformLabel(value: string): string {
  return PLATFORM_LABELS[value] || value;
}

function shanghaiDayKey(): string {
  return new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Shanghai",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(new Date());
}

export function WechatImagePicker({ open, accountId, usage, multiple, title, onCancel, onPick }: ImagePickerProps) {
  const [tab, setTab] = useState("wechat");
  const [loading, setLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  const [materials, setMaterials] = useState<WechatMaterial[]>([]);
  const [platforms, setPlatforms] = useState<{ platform: string; image_count: number }[]>([]);
  const [platform, setPlatform] = useState("");
  const [platformKeyword, setPlatformKeyword] = useState("");
  const [platformImages, setPlatformImages] = useState<WechatPlatformImage[]>([]);
  const [albums, setAlbums] = useState<{ id: string; name: string }[]>([]);
  const [albumId, setAlbumId] = useState("");
  const [stbImages, setStbImages] = useState<WechatStbImage[]>([]);
  const [stbPage, setStbPage] = useState(1);
  const [stbTotal, setStbTotal] = useState(0);
  const [stbLoadingMore, setStbLoadingMore] = useState(false);
  const [selectedStb, setSelectedStb] = useState<Record<string, WechatStbImage>>({});

  const selectedCount = useMemo(() => Object.keys(selectedStb).length, [selectedStb]);

  const loadWechat = async () => {
    setLoading(true);
    try {
      const data = await fetchWechatMaterials({ account_id: accountId, media_type: "image", page_size: 100 });
      setMaterials(data.items);
    } finally {
      setLoading(false);
    }
  };

  const loadPlatforms = async () => {
    try {
      const data = await fetchWechatImagePlatforms();
      setPlatforms(data);
      if (!platform && data.length) setPlatform(data[0].platform);
    } catch {
      setPlatforms([]);
    }
  };

  const loadPlatformImages = async (nextPlatform = platform, keyword = platformKeyword) => {
    setLoading(true);
    try {
      const data = await fetchWechatPlatformImages({ platform: nextPlatform, keyword, page_size: 60 });
      setPlatformImages(data.items);
    } finally {
      setLoading(false);
    }
  };

  const loadAlbums = async () => {
    try {
      const data = await fetchWechatStbAlbums();
      setAlbums(data);
      setAlbumId((current) => {
        if (current) return current;
        if (!data.length) return "";
        const preferred = data.find((item) => item.name.includes("公共分享")) || data[0];
        return preferred.id;
      });
    } catch {
      setAlbums([]);
    }
  };

  const loadStbImages = async (nextAlbumId = albumId, nextPage = 1, append = false) => {
    if (append) setStbLoadingMore(true);
    else setLoading(true);
    try {
      const data = await fetchWechatStbImages({
        album_id: nextAlbumId,
        page: nextPage,
        page_size: 40,
        day: shanghaiDayKey(),
        sort_field: "createdAt",
      });
      setStbTotal(Number(data.total || 0));
      setStbPage(nextPage);
      setStbImages((current) => {
        if (!append) return data.items;
        const merged = [...current];
        data.items.forEach((item) => {
          if (!merged.some((row) => row.id === item.id)) merged.push(item);
        });
        return merged;
      });
    } finally {
      if (append) setStbLoadingMore(false);
      else setLoading(false);
    }
  };

  useEffect(() => {
    if (!open || !accountId) return;
    setTab("wechat");
    setSelectedStb({});
    setAlbumId("");
    setStbImages([]);
    setStbPage(1);
    setStbTotal(0);
    void loadWechat();
    void loadPlatforms();
    void loadAlbums();
  }, [open, accountId]);

  useEffect(() => {
    if (!open || tab !== "platform" || !platform) return;
    void loadPlatformImages(platform, platformKeyword);
  }, [open, tab, platform]);

  useEffect(() => {
    if (!open || tab !== "stb" || !albumId) return;
    setStbImages([]);
    setStbPage(1);
    setStbTotal(0);
    void loadStbImages(albumId, 1, false);
  }, [open, tab, albumId]);

  const finish = (items: PickedWechatImage[]) => {
    if (!items.length) return;
    onPick(items);
    if (!multiple) onCancel();
  };

  const pickMaterial = (material: WechatMaterial) => {
    const wxUrl = wechatImageUrl(material.wx_url);
    if (!material.media_id && !wxUrl) {
      message.error("该素材缺少 media_id / URL");
      return;
    }
    finish([{
      mediaId: material.media_id,
      wxUrl,
      previewUrl: wxUrl,
      filename: material.filename,
      source: "wechat",
    }]);
  };

  const pickPlatformImage = async (image: WechatPlatformImage) => {
    if (submitting) return;
    setSubmitting(true);
    try {
      const material = await importWechatMaterialFromAsset({ account_id: accountId, asset_id: image.id, usage });
      finish([{
        mediaId: material.media_id,
        wxUrl: wechatImageUrl(material.wx_url),
        previewUrl: image.url,
        filename: image.filename || `asset-${image.id}`,
        source: "platform",
      }]);
      message.success("已导入微信素材");
    } catch {
      /* interceptor shows the error */
    } finally {
      setSubmitting(false);
    }
  };

  const addStbSelection = (image: WechatStbImage) => {
    setSelectedStb((current) => {
      const next = { ...current };
      if (next[image.id]) delete next[image.id];
      else next[image.id] = image;
      return next;
    });
  };

  const importStbImages = async (images: WechatStbImage[]): Promise<PickedWechatImage[]> => {
    const picked: PickedWechatImage[] = [];
    for (const image of images) {
      const material = await importWechatMaterialFromUrl({
        account_id: accountId,
        url: image.raw_url || image.url,
        usage,
        filename: image.filename,
      });
      picked.push({
        mediaId: material.media_id,
        wxUrl: wechatImageUrl(material.wx_url),
        previewUrl: image.thumb || image.url,
        filename: image.filename,
        source: "stb",
      });
    }
    return picked;
  };

  const pickStbImage = async (image: WechatStbImage) => {
    if (multiple) {
      addStbSelection(image);
      return;
    }
    if (submitting) return;
    setSubmitting(true);
    try {
      const picked = await importStbImages([image]);
      finish(picked);
      message.success("已导入微信素材");
    } catch {
      /* interceptor shows the error */
    } finally {
      setSubmitting(false);
    }
  };

  const confirmStb = async () => {
    const items = Object.values(selectedStb);
    if (!items.length || submitting) return;
    setSubmitting(true);
    try {
      const picked = await importStbImages(items.slice(0, multiple ? 20 : 1));
      finish(picked);
      setSelectedStb({});
      message.success(`已导入 ${picked.length} 张微信素材`);
    } catch {
      /* interceptor shows the error */
    } finally {
      setSubmitting(false);
    }
  };

  const thumbCard = (key: string, src: string, label: string, onClick: () => void, active = false, extra?: React.ReactNode) => (
    <Card
      key={key}
      hoverable
      size="small"
      onClick={onClick}
      style={{ borderColor: active ? "#22c55e" : undefined }}
      styles={{ body: { padding: 8 } }}
    >
      {src ? (
        <img src={src} alt={label} style={{ width: "100%", height: 100, objectFit: "cover", borderRadius: 6 }} />
      ) : (
        <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} style={{ margin: "18px 0" }} />
      )}
      <Text ellipsis style={{ fontSize: 12, display: "block", marginTop: 6 }}>{label || "未命名"}</Text>
      {extra}
    </Card>
  );

  return (
    <Modal
      title={title || "选择图片"}
      open={open}
      width={920}
      onCancel={onCancel}
      footer={
        tab === "stb" && multiple ? (
          <Space>
            <Text type="secondary">已选 {selectedCount} 张</Text>
            <Button onClick={() => setSelectedStb({})} disabled={!selectedCount}>清空</Button>
            <Button type="primary" loading={submitting} disabled={!selectedCount} onClick={() => void confirmStb()}>
              添加所选
            </Button>
          </Space>
        ) : (
          <Text type="secondary">
            {usage === "content" ? "选择后插入正文图片" : usage === "cover" ? "选择后设为封面" : "点击图片添加到小多图"}
          </Text>
        )
      }
    >
      <Tabs
        activeKey={tab}
        onChange={setTab}
        items={[
          {
            key: "wechat",
            label: "微信图库",
            children: (
              <Spin spinning={loading}>
                {materials.length ? (
                  <List
                    grid={{ gutter: 12, column: 5 }}
                    dataSource={materials}
                    renderItem={(item) =>
                      <List.Item>{thumbCard(String(item.id), wechatImageUrl(item.wx_url), item.filename, () => pickMaterial(item))}</List.Item>
                    }
                  />
                ) : <Empty description="微信图库暂无图片" />}
              </Spin>
            ),
          },
          {
            key: "platform",
            label: "平台图库",
            children: (
              <Space direction="vertical" style={{ width: "100%" }} size="middle">
                <Space wrap>
                  <Select
                    style={{ width: 180 }}
                    value={platform}
                    onChange={setPlatform}
                    options={platforms.map((item) => ({ value: item.platform, label: `${platformLabel(item.platform)} (${item.image_count})` }))}
                    placeholder="选择平台"
                  />
                  <Input.Search
                    style={{ width: 260 }}
                    placeholder="搜索笔记标题或作者"
                    allowClear
                    value={platformKeyword}
                    onChange={(event) => setPlatformKeyword(event.target.value)}
                    onSearch={(value) => void loadPlatformImages(platform, value)}
                  />
                </Space>
                <Spin spinning={loading || submitting}>
                  {platformImages.length ? (
                    <List
                      grid={{ gutter: 12, column: 5 }}
                      dataSource={platformImages}
                      renderItem={(item) =>
                        <List.Item>
                          {thumbCard(
                            String(item.id),
                            item.url,
                            item.note_title || item.filename,
                            () => void pickPlatformImage(item),
                            false,
                            <Tag style={{ marginTop: 4 }}>{platformLabel(item.platform)}</Tag>,
                          )}
                        </List.Item>
                      }
                    />
                  ) : <Empty description="没有可用平台图片" />}
                </Spin>
              </Space>
            ),
          },
          {
            key: "stb",
            label: "STB 相册",
            children: (
              <Space direction="vertical" style={{ width: "100%" }} size="middle">
                <Space wrap>
                  <Select
                    style={{ width: 260 }}
                    value={albumId}
                    onChange={(value) => { setAlbumId(value); setSelectedStb({}); }}
                    options={albums.map((item) => ({ value: item.id, label: item.name }))}
                    placeholder="选择 STB 相册"
                  />
                  <Text type="secondary">仅显示今天上传的图片，共 {stbTotal} 张，已加载 {stbImages.length} 张</Text>
                </Space>
                <Spin spinning={loading || submitting}>
                  {stbImages.length ? (
                    <List
                      grid={{ gutter: 12, column: 5 }}
                      dataSource={stbImages}
                      renderItem={(item) =>
                        <List.Item>
                          {thumbCard(
                            item.id,
                            item.thumb || item.url,
                            item.filename,
                            () => void pickStbImage(item),
                            Boolean(selectedStb[item.id]),
                            selectedStb[item.id] ? <Tag color="green" style={{ marginTop: 4 }}>已选</Tag> : null,
                          )}
                        </List.Item>
                      }
                    />
                  ) : <Empty description="该相册今天还没有图片" />}
                  {stbImages.length < stbTotal ? (
                    <div style={{ textAlign: "center", marginTop: 12 }}>
                      <Button loading={stbLoadingMore} onClick={() => void loadStbImages(albumId, stbPage + 1, true)}>
                        加载更多
                      </Button>
                    </div>
                  ) : null}
                </Spin>
              </Space>
            ),
          },
        ]}
      />
    </Modal>
  );
}
