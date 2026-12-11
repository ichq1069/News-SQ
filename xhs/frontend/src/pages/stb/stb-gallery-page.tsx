import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Button,
  Card,
  Descriptions,
  Empty,
  Input,
  Modal,
  Segmented,
  Select,
  Space,
  Spin,
  Tag,
  Typography,
  message,
} from "antd";
import { CopyOutlined, LeftOutlined, PlayCircleFilled, RightOutlined } from "@ant-design/icons";
import { stbErrorMessage, stbGet, stbPost } from "../../lib/stb-api";

const { Text } = Typography;

type GalleryImage = {
  _id: string;
  url?: string;
  thumb?: string;
  type?: string;
  tags?: string[];
  mediaType?: string;
  duration?: number;
  width?: number;
  height?: number;
  filename?: string;
  name?: string;
  size?: number;
  md5?: string;
  sha1?: string;
  createdAt?: string | null;
  updatedAt?: string | null;
  album?: { _id: string; name: string; permission?: string } | null;
  user?: { username?: string } | string;
};

type PublicAlbum = {
  _id: string;
  name: string;
  permission?: string;
  imageCount?: number;
  followerCount?: number;
  updatedAt?: string | null;
  coverImage?: { thumb?: string; url?: string } | null;
  coverFallback?: { thumb?: string; url?: string } | null;
  user?: { username?: string } | string;
};

const PAGE_SIZE = 20;
const ALBUM_PAGE_SIZE = 12;
const LAYOUT_KEY = "qtbGalleryLayout";

type LayoutMode = "waterfall" | "grid" | "list";

function absoluteUrl(value?: string): string {
  if (!value) return "";
  if (/^https?:\/\//.test(value)) return value;
  return `${window.location.origin}${value}`;
}

function ownerName(value?: { username?: string } | string): string {
  if (!value) return "-";
  if (typeof value === "string") return value;
  return value.username || "-";
}

function formatSize(value?: number): string {
  const num = Number(value || 0);
  if (!num) return "-";
  const units = ["B", "KB", "MB", "GB"];
  const index = Math.min(Math.floor(Math.log(num) / Math.log(1024)), units.length - 1);
  return `${(num / 1024 ** index).toFixed(index === 0 ? 0 : 2)} ${units[index]}`;
}

function formatDuration(value?: number): string {
  if (!value || !isFinite(value)) return "";
  const total = Math.round(value);
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = total % 60;
  const ss = String(s).padStart(2, "0");
  return h > 0 ? `${h}:${String(m).padStart(2, "0")}:${ss}` : `${m}:${ss}`;
}

function formatDate(value?: string | null): string {
  if (!value) return "-";
  return String(value).replace("T", " ").slice(0, 19);
}

function MediaCell({ item, onClick }: { item: GalleryImage; onClick: () => void }) {
  const [loaded, setLoaded] = useState(false);
  const isVideo = item.mediaType === "video";
  const src = item.thumb || item.url || "";
  const aspect = item.width && item.height ? `${item.width} / ${item.height}` : undefined;

  return (
    <div className="qtb-media-cell" style={{ aspectRatio: aspect }} onClick={onClick}>
      {isVideo ? (
        <>
          <video src={`${absoluteUrl(item.url)}#t=0.1`} preload="metadata" muted playsInline />
          <span className="qtb-media-play">
            <PlayCircleFilled style={{ fontSize: 30, color: "rgba(255,255,255,0.9)" }} />
          </span>
          {item.duration ? <span className="qtb-media-duration">{formatDuration(item.duration)}</span> : null}
        </>
      ) : (
        <img
          src={src}
          alt=""
          loading="lazy"
          decoding="async"
          referrerPolicy="no-referrer"
          className={loaded ? "is-loaded" : ""}
          onLoad={() => setLoaded(true)}
        />
      )}
    </div>
  );
}

function ImageInfoModal({
  image,
  images,
  onClose,
  onSwitch,
}: {
  image: GalleryImage | null;
  images: GalleryImage[];
  onClose: () => void;
  onSwitch: (next: GalleryImage) => void;
}) {
  const index = image ? images.findIndex((item) => item._id === image._id) : -1;
  const hasPrev = index > 0;
  const hasNext = index >= 0 && index < images.length - 1;

  const copyLink = async () => {
    if (!image?.url) return;
    try {
      await navigator.clipboard.writeText(absoluteUrl(image.url));
      message.success("链接已复制");
    } catch {
      message.error("复制失败");
    }
  };

  return (
    <Modal
      open={Boolean(image)}
      onCancel={onClose}
      width={860}
      footer={
        <Space>
          <Button type="primary" icon={<CopyOutlined />} onClick={() => void copyLink()}>
            复制链接
          </Button>
          <Button onClick={onClose}>关闭</Button>
        </Space>
      }
    >
      {image ? (
        <>
          <div style={{ textAlign: "center", background: "#14181f", marginBottom: 16 }}>
            <img
              src={absoluteUrl(image.url)}
              alt={image.filename || ""}
              style={{ maxWidth: "100%", maxHeight: 480, objectFit: "contain" }}
            />
          </div>
          <Descriptions bordered column={1} size="small">
            <Descriptions.Item label="上传用户">
              {image.user ? (
                <a onClick={() => window.open(`/stb/user/${typeof image.user === "string" ? image.user : (image.user as { _id?: string })._id || ""}`, "_blank")}>
                  {ownerName(image.user)}
                </a>
              ) : (
                "游客"
              )}
            </Descriptions.Item>
            <Descriptions.Item label="所属相册">
              {image.album ? (
                <a onClick={() => window.open(`/stb/site/album/${image.album?._id}`, "_blank")}>{image.album.name}</a>
              ) : (
                "独立图片"
              )}
            </Descriptions.Item>
            <Descriptions.Item label="图片名称">{image.filename || "-"}</Descriptions.Item>
            <Descriptions.Item label="原始名称">{image.name || "-"}</Descriptions.Item>
            <Descriptions.Item label="图片大小">{formatSize(image.size)}</Descriptions.Item>
            <Descriptions.Item label="尺寸">
              {image.width || "-"} x {image.height || "-"}
            </Descriptions.Item>
            <Descriptions.Item label="MD5">{image.md5 || "-"}</Descriptions.Item>
            <Descriptions.Item label="SHA1">{image.sha1 || "-"}</Descriptions.Item>
            <Descriptions.Item label="上传时间">{formatDate(image.updatedAt)}</Descriptions.Item>
            {image.tags?.length ? (
              <Descriptions.Item label="标签">
                <Space wrap>
                  {image.tags.map((tag) => (
                    <Tag key={tag}>{tag}</Tag>
                  ))}
                </Space>
              </Descriptions.Item>
            ) : null}
          </Descriptions>
          <div className="qtb-modal-switch">
            <Button disabled={!hasPrev} icon={<LeftOutlined />} onClick={() => onSwitch(images[index - 1])} />
            <Text type="secondary">
              {index + 1} / {images.length}
            </Text>
            <Button disabled={!hasNext} icon={<RightOutlined />} onClick={() => onSwitch(images[index + 1])} />
          </div>
        </>
      ) : null}
    </Modal>
  );
}

export function StbGalleryPage() {
  const [viewMode, setViewMode] = useState<"images" | "albums">("albums");
  const [layout, setLayout] = useState<LayoutMode>(() => {
    const saved = localStorage.getItem(LAYOUT_KEY);
    return saved === "grid" || saved === "list" ? saved : "waterfall";
  });
  const [searchTags, setSearchTags] = useState<string[]>([]);
  const [images, setImages] = useState<GalleryImage[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(false);

  const [albums, setAlbums] = useState<PublicAlbum[]>([]);
  const [albumTotal, setAlbumTotal] = useState(0);
  const [albumPage, setAlbumPage] = useState(1);
  const [albumLoading, setAlbumLoading] = useState(false);
  const [albumSort, setAlbumSort] = useState("updatedAt");
  const [albumKeyword, setAlbumKeyword] = useState("");
  const [followedIds, setFollowedIds] = useState<string[]>([]);

  const [current, setCurrent] = useState<GalleryImage | null>(null);

  useEffect(() => {
    localStorage.setItem(LAYOUT_KEY, layout);
  }, [layout]);

  const fetchImages = useCallback(
    async (nextPage: number, tags: string[], replace: boolean) => {
      setLoading(true);
      try {
        const data = await stbPost<{ images: GalleryImage[]; total: number }>("/images", {
          page: nextPage,
          limit: PAGE_SIZE,
          tags,
        });
        setTotal(data.total || 0);
        setImages((prev) => (replace ? data.images || [] : [...prev, ...(data.images || [])]));
        setPage(nextPage);
      } catch (error) {
        message.error(stbErrorMessage(error, "获取图片广场失败"));
      } finally {
        setLoading(false);
      }
    },
    []
  );

  const fetchAlbums = useCallback(
    async (nextPage: number, sort: string, keyword: string, replace: boolean) => {
      setAlbumLoading(true);
      try {
        const data = await stbPost<{ albums: PublicAlbum[]; total: number }>("/public/albums", {
          page: nextPage,
          limit: ALBUM_PAGE_SIZE,
          sort,
          keyword,
        });
        setAlbumTotal(data.total || 0);
        setAlbums((prev) => (replace ? data.albums || [] : [...prev, ...(data.albums || [])]));
        setAlbumPage(nextPage);
      } catch (error) {
        message.error(stbErrorMessage(error, "获取图集列表失败"));
      } finally {
        setAlbumLoading(false);
      }
    },
    []
  );

  const fetchFollowedIds = useCallback(async () => {
    try {
      const data = await stbPost<{ albums: { _id: string }[] }>("/auth/follow/albums");
      setFollowedIds((data.albums || []).map((album) => album._id));
    } catch {
      // 关注态获取失败不阻塞列表
    }
  }, []);

  useEffect(() => {
    void fetchImages(1, [], true);
    void fetchFollowedIds();
  }, [fetchImages, fetchFollowedIds]);

  useEffect(() => {
    if (viewMode === "albums" && albums.length === 0) {
      void fetchAlbums(1, albumSort, albumKeyword, true);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [viewMode]);

  const toggleFollow = async (album: PublicAlbum) => {
    try {
      const data = await stbPost<{ following: boolean; followerCount: number }>(
        `/auth/albums/${album._id}/follow`
      );
      setAlbums((prev) =>
        prev.map((item) => (item._id === album._id ? { ...item, followerCount: data.followerCount } : item))
      );
      setFollowedIds((prev) =>
        data.following ? [...prev, album._id] : prev.filter((id) => id !== album._id)
      );
      message.success(data.following ? "已关注" : "已取消关注");
    } catch (error) {
      message.error(stbErrorMessage(error, "操作失败"));
    }
  };

  const tagOptions = useMemo(() => {
    const collected = new Set<string>();
    images.forEach((item) => (item.tags || []).forEach((tag) => collected.add(tag)));
    searchTags.forEach((tag) => collected.add(tag));
    return Array.from(collected).map((tag) => ({ value: tag, label: tag }));
  }, [images, searchTags]);

  const albumCover = (album: PublicAlbum) => {
    const cover = album.coverImage || album.coverFallback;
    return cover?.thumb || cover?.url || "";
  };

  const renderImageGrid = () => {
    if (!images.length) {
      return <Empty description={searchTags.length ? "没有找到匹配的图片" : "图片广场空空如也"} />;
    }
    if (layout === "waterfall") {
      return (
        <div className="qtb-waterfall">
          {images.map((item) => (
            <div key={item._id} className="qtb-waterfall-item">
              <MediaCell item={item} onClick={() => setCurrent(item)} />
              <div className="qtb-image-tags">
                {item.album ? <Tag color="blue">图集·{item.album.name}</Tag> : null}
                {(item.tags || []).map((tag) => (
                  <Tag
                    key={tag}
                    style={{ cursor: "pointer" }}
                    onClick={() => {
                      const next = [...searchTags, tag];
                      setSearchTags(next);
                      void fetchImages(1, next, true);
                    }}
                  >
                    {tag}
                  </Tag>
                ))}
              </div>
            </div>
          ))}
        </div>
      );
    }
    if (layout === "grid") {
      return (
        <div className="qtb-image-grid">
          {images.map((item) => (
            <div key={item._id} className="qtb-grid-cell">
              <MediaCell item={item} onClick={() => setCurrent(item)} />
              <div className="qtb-image-tags">
                {item.album ? <Tag color="blue">图集·{item.album.name}</Tag> : null}
                {(item.tags || []).map((tag) => (
                  <Tag key={tag}>{tag}</Tag>
                ))}
              </div>
            </div>
          ))}
        </div>
      );
    }
    return (
      <div className="qtb-image-list">
        {images.map((item) => (
          <div key={item._id} className="qtb-list-row">
            <div className="qtb-list-thumb">
              <MediaCell item={item} onClick={() => setCurrent(item)} />
            </div>
            <div className="qtb-list-meta">
              <Text>{item.filename || item.name || item._id}</Text>
              <div className="qtb-image-tags qtb-image-tags-left">
                {item.album ? <Tag color="blue">图集·{item.album.name}</Tag> : null}
                {(item.tags || []).map((tag) => (
                  <Tag key={tag}>{tag}</Tag>
                ))}
              </div>
            </div>
          </div>
        ))}
      </div>
    );
  };

  return (
    <div>
      <Card size="small" style={{ marginBottom: 16 }}>
        <Space wrap>
          <Segmented
            value={viewMode}
            onChange={(value) => setViewMode(value as "images" | "albums")}
            options={[
              { label: "单图", value: "images" },
              { label: "图集", value: "albums" },
            ]}
          />
          {viewMode === "images" ? (
            <>
              <Segmented
                value={layout}
                onChange={(value) => setLayout(value as LayoutMode)}
                options={[
                  { label: "瀑布流", value: "waterfall" },
                  { label: "网格", value: "grid" },
                  { label: "列表", value: "list" },
                ]}
              />
              <Select
                mode="tags"
                allowClear
                placeholder="按标签搜索"
                style={{ minWidth: 240 }}
                value={searchTags}
                options={tagOptions}
                onChange={(value) => {
                  setSearchTags(value);
                  void fetchImages(1, value, true);
                }}
              />
            </>
          ) : (
            <>
              <Select
                value={albumSort}
                style={{ width: 160 }}
                options={[
                  { label: "最近更新", value: "updatedAt" },
                  { label: "关注数量", value: "followerCount" },
                  { label: "图片数量", value: "imageCount" },
                  { label: "创建时间", value: "createdAt" },
                ]}
                onChange={(value) => {
                  setAlbumSort(value);
                  void fetchAlbums(1, value, albumKeyword, true);
                }}
              />
              <Input.Search
                placeholder="搜索相册名称"
                style={{ width: 220 }}
                value={albumKeyword}
                onChange={(event) => setAlbumKeyword(event.target.value)}
                onSearch={(value) => void fetchAlbums(1, albumSort, value, true)}
              />
            </>
          )}
        </Space>
      </Card>

      <Spin spinning={viewMode === "images" ? loading : albumLoading}>
        {viewMode === "images" ? (
          <>
            {renderImageGrid()}
            {!loading && images.length > 0 && images.length < total ? (
              <div style={{ textAlign: "center", marginTop: 16 }}>
                <Button onClick={() => void fetchImages(page + 1, searchTags, false)}>加载更多</Button>
              </div>
            ) : null}
          </>
        ) : (
          <>
            {!albumLoading && albums.length === 0 ? <Empty description="暂无公开图集" /> : null}
            <div className="qtb-album-grid">
              {albums.map((album) => (
                <Card
                  key={album._id}
                  hoverable
                  className="qtb-album-card"
                  cover={
                    <div className="qtb-album-cover">
                      {albumCover(album) ? (
                        <img src={albumCover(album)} alt={album.name} loading="lazy" />
                      ) : (
                        <div className="qtb-album-cover-placeholder">暂无封面</div>
                      )}
                      {album.permission === "restricted" ? (
                        <Tag color="warning" className="qtb-album-restricted">
                          私域
                        </Tag>
                      ) : null}
                    </div>
                  }
                  onClick={() => window.open(`/stb/site/album/${album._id}`, "_blank")}
                >
                  <Card.Meta
                    title={album.name}
                    description={
                      <>
                        <div className="qtb-album-meta">
                          <span>{ownerName(album.user)}</span>
                          <span>{album.imageCount || 0} 张</span>
                        </div>
                        <div className="qtb-album-meta">
                          <span>{formatDate(album.updatedAt).slice(0, 10)}更新</span>
                          <span>{album.followerCount || 0} 关注</span>
                        </div>
                      </>
                    }
                  />
                  <div style={{ marginTop: 8 }} onClick={(event) => event.stopPropagation()}>
                    <Button
                      size="small"
                      type={followedIds.includes(album._id) ? "default" : "primary"}
                      onClick={() => void toggleFollow(album)}
                    >
                      {followedIds.includes(album._id) ? "已关注" : "关注"}
                    </Button>
                  </div>
                </Card>
              ))}
            </div>
            {!albumLoading && albums.length > 0 && albums.length < albumTotal ? (
              <div style={{ textAlign: "center", marginTop: 16 }}>
                <Button onClick={() => void fetchAlbums(albumPage + 1, albumSort, albumKeyword, false)}>
                  加载更多
                </Button>
              </div>
            ) : null}
          </>
        )}
      </Spin>

      <ImageInfoModal image={current} images={images} onClose={() => setCurrent(null)} onSwitch={setCurrent} />
    </div>
  );
}
