import { useCallback, useEffect, useState } from "react";
import { Alert, Button, Card, Empty, Modal, Space, Spin, Typography, message } from "antd";
import { ReloadOutlined } from "@ant-design/icons";
import { stbErrorMessage, stbPost } from "../../lib/stb-api";

const { Text } = Typography;

type FeedAlbum = {
  _id: string;
  name?: string;
  permission?: string;
  imageCount?: number;
  coverImage?: { thumb?: string } | null;
  coverFallback?: { thumb?: string } | null;
};

type FeedImage = {
  _id: string;
  url?: string;
  thumb?: string;
  mediaType?: string;
  createdAt?: string | null;
  album?: FeedAlbum | null;
};

const PAGE_SIZE = 20;

function relativeFromNow(value?: string | null): string {
  if (!value) return "";
  const then = new Date(value).getTime();
  if (Number.isNaN(then)) return "";
  const diff = Math.max(0, Date.now() - then);
  const minutes = Math.floor(diff / 60000);
  if (minutes < 1) return "刚刚";
  if (minutes < 60) return `${minutes}分钟前`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours}小时前`;
  const days = Math.floor(hours / 24);
  if (days < 30) return `${days}天前`;
  const months = Math.floor(days / 30);
  if (months < 12) return `${months}个月前`;
  return `${Math.floor(months / 12)}年前`;
}

function coverSrc(album: FeedAlbum): string {
  const cover = album.coverImage || album.coverFallback;
  return cover?.thumb || "";
}

function absoluteUrl(value?: string): string {
  if (!value) return "";
  if (/^https?:\/\//.test(value)) return value;
  return `${window.location.origin}${value}`;
}

export function StbFeedPage() {
  const [albums, setAlbums] = useState<FeedAlbum[]>([]);
  const [albumsLoading, setAlbumsLoading] = useState(false);
  const [albumsError, setAlbumsError] = useState("");

  const [images, setImages] = useState<FeedImage[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(false);
  const [feedError, setFeedError] = useState("");
  const [preview, setPreview] = useState<FeedImage | null>(null);

  const fetchAlbums = useCallback(async () => {
    setAlbumsLoading(true);
    setAlbumsError("");
    try {
      const data = await stbPost<{ albums: FeedAlbum[] }>("/auth/albums/my");
      setAlbums(data.albums || []);
    } catch (error) {
      const text = stbErrorMessage(error, "获取我的相册失败");
      setAlbumsError(text);
      message.error(text);
    } finally {
      setAlbumsLoading(false);
    }
  }, []);

  const fetchFeed = useCallback(async (nextPage: number, replace: boolean) => {
    setLoading(true);
    setFeedError("");
    try {
      const data = await stbPost<{ images: FeedImage[]; total: number }>("/auth/follow/feed", {
        page: nextPage,
        limit: PAGE_SIZE,
      });
      setTotal(data.total || 0);
      setImages((prev) => (replace ? data.images || [] : [...prev, ...(data.images || [])]));
      setPage(nextPage);
    } catch (error) {
      const text = stbErrorMessage(error, "获取动态失败");
      setFeedError(text);
      message.error(text);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void fetchAlbums();
    void fetchFeed(1, true);
  }, [fetchAlbums, fetchFeed]);

  const openAlbum = (album: FeedAlbum) => {
    if (album.permission && album.permission !== "public") {
      window.open("/stb/albums", "_blank");
      return;
    }
    window.open(`/stb/site/album/${album._id}`, "_blank");
  };

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 24 }}>
      <Card
        size="small"
        title="我的相册"
        extra={
          <Button size="small" icon={<ReloadOutlined />} onClick={() => void fetchAlbums()}>
            重试
          </Button>
        }
      >
        <Spin spinning={albumsLoading}>
          {albumsError && !albumsLoading ? (
            <Alert type="error" message={albumsError} description="点击右上角「重试」重新加载" />
          ) : !albumsLoading && albums.length === 0 ? (
            <Empty description="还没有创建相册">
              <Button type="primary" onClick={() => window.open("/stb/albums", "_blank")}>
                去创建相册
              </Button>
            </Empty>
          ) : (
            <div className="qtb-feed-albums">
              {albums.map((album) => (
                <Card
                  key={album._id}
                  hoverable
                  size="small"
                  cover={
                    <div className="qtb-feed-cover">
                      {coverSrc(album) ? (
                        <img src={coverSrc(album)} alt={album.name || ""} loading="lazy" />
                      ) : (
                        <div className="qtb-feed-cover-placeholder">暂无封面</div>
                      )}
                    </div>
                  }
                  onClick={() => openAlbum(album)}
                >
                  <Text ellipsis style={{ fontSize: 13 }}>
                    {album.name || "-"}
                  </Text>
                  <div className="qtb-feed-meta">{album.imageCount || 0} 张</div>
                </Card>
              ))}
            </div>
          )}
        </Spin>
      </Card>

      <Card
        size="small"
        title="我的动态"
        extra={
          <Button
            size="small"
            icon={<ReloadOutlined />}
            onClick={() => {
              setImages([]);
              setTotal(0);
              void fetchFeed(1, true);
            }}
          >
            重试
          </Button>
        }
      >
        <Spin spinning={loading}>
          {feedError && !loading && images.length === 0 ? (
            <Alert type="error" message={feedError} description="点击右上角「重试」重新加载" />
          ) : !loading && images.length === 0 ? (
            <Empty description="上传的图片会出现在这里">
              <Button type="primary" onClick={() => window.open("/stb/images", "_blank")}>
                去我的图片
              </Button>
            </Empty>
          ) : (
            <>
              <div className="qtb-feed-grid">
                {images.map((item) => (
                  <Card key={item._id} hoverable size="small" cover={
                    <div className="qtb-feed-media" onClick={() => setPreview(item)}>
                      {item.mediaType === "video" ? (
                        <video src={`${absoluteUrl(item.url)}#t=0.1`} preload="metadata" muted playsInline />
                      ) : (
                        <img src={item.thumb || item.url} alt="" loading="lazy" />
                      )}
                    </div>
                  }>
                    {item.album ? (
                      <Text ellipsis style={{ fontSize: 12, display: "block" }} onClick={() => openAlbum(item.album as FeedAlbum)}>
                        {item.album.name}
                      </Text>
                    ) : null}
                    <div className="qtb-feed-meta">{relativeFromNow(item.createdAt)}</div>
                  </Card>
                ))}
              </div>
              {!loading && images.length < total ? (
                <div style={{ textAlign: "center", marginTop: 16 }}>
                  <Button block onClick={() => void fetchFeed(page + 1, false)}>
                    加载更多
                  </Button>
                </div>
              ) : null}
            </>
          )}
        </Spin>
      </Card>

      <Modal open={Boolean(preview)} footer={null} onCancel={() => setPreview(null)} width={860}>
        {preview ? (
          <Space direction="vertical" style={{ width: "100%" }}>
            <div style={{ textAlign: "center", background: "#14181f" }}>
              <img
                src={absoluteUrl(preview.url)}
                alt=""
                style={{ maxWidth: "100%", maxHeight: 520, objectFit: "contain" }}
              />
            </div>
            {preview.album ? <Text type="secondary">{preview.album.name}</Text> : null}
          </Space>
        ) : null}
      </Modal>
    </div>
  );
}
