import axios from "axios";
import { useCallback, useEffect, useState } from "react";
import {
  Button,
  Card,
  Empty,
  Input,
  Pagination,
  Select,
  Space,
  Spin,
  Tag,
  Typography,
  message,
} from "antd";
import { AppstoreOutlined, PictureOutlined, SearchOutlined } from "@ant-design/icons";
import { useNavigate } from "react-router-dom";

const { Text, Title } = Typography;

type PublicAlbum = {
  _id: string;
  name: string;
  permission?: string;
  coverImage?: { thumb?: string; url?: string } | null;
  coverFallback?: { thumb?: string; url?: string } | null;
  imageCount?: number;
  followerCount?: number;
  viewCount?: number;
  allowTouristUpload?: boolean;
  user?: string;
};

const publicHttp = axios.create({ baseURL: "/api/stb" });

function coverOf(album: PublicAlbum): string {
  const cover = album.coverImage || album.coverFallback;
  return cover?.thumb || cover?.url || "";
}

export function StbSitePage() {
  const navigate = useNavigate();
  const [albums, setAlbums] = useState<PublicAlbum[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [keyword, setKeyword] = useState("");
  const [sort, setSort] = useState("updatedAt");
  const [loading, setLoading] = useState(false);

  const load = useCallback(
    async (nextPage = page, nextKeyword = keyword, nextSort = sort) => {
      setLoading(true);
      try {
        const { data } = await publicHttp.post<{ albums: PublicAlbum[]; total: number }>("/public/albums", {
          page: nextPage,
          limit: 24,
          keyword: nextKeyword || undefined,
          sort: nextSort,
        });
        setAlbums(data.albums || []);
        setTotal(data.total || 0);
        setPage(nextPage);
      } catch {
        message.error("读取公开相册失败");
      } finally {
        setLoading(false);
      }
    },
    [keyword, page, sort]
  );

  useEffect(() => {
    void load(1);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sort]);

  return (
    <div style={{ minHeight: "100vh", background: "#f5f7fa" }}>
      <div
        style={{
          background: "linear-gradient(135deg, #0ea5e9 0%, #6366f1 100%)",
          color: "#fff",
          padding: "64px 24px 48px",
          textAlign: "center",
        }}
      >
        <Title level={2} style={{ color: "#fff", marginBottom: 8 }}>
          STB 图床
        </Title>
        <Text style={{ color: "rgba(255,255,255,.85)", fontSize: 16 }}>
          公开图集与相册浏览，支持游客上传
        </Text>
        <div style={{ maxWidth: 640, margin: "28px auto 0" }}>
          <Input.Search
            size="large"
            placeholder="搜索公开相册"
            enterButton={<SearchOutlined />}
            value={keyword}
            onChange={(event) => setKeyword(event.target.value)}
            onSearch={(value) => void load(1, value)}
          />
        </div>
      </div>

      <div style={{ maxWidth: 1200, margin: "0 auto", padding: "24px 16px 48px" }}>
        <Card
          title={
            <Space>
              <AppstoreOutlined />
              <span>公开图集</span>
              <Text type="secondary">共 {total} 个</Text>
            </Space>
          }
          extra={
            <Select
              value={sort}
              style={{ width: 150 }}
              options={[
                { label: "最近更新", value: "updatedAt" },
                { label: "最新创建", value: "createdAt" },
                { label: "图片最多", value: "imageCount" },
                { label: "关注最多", value: "followerCount" },
              ]}
              onChange={(value) => setSort(value)}
            />
          }
        >
          <Spin spinning={loading}>
            {albums.length ? (
              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(240px, 1fr))", gap: 16 }}>
                {albums.map((album) => (
                  <Card
                    key={album._id}
                    hoverable
                    onClick={() => navigate(`/stb/site/album/${album._id}`)}
                    cover={
                      coverOf(album) ? (
                        <img
                          alt={album.name}
                          src={coverOf(album)}
                          style={{ height: 180, objectFit: "cover", width: "100%" }}
                        />
                      ) : (
                        <div
                          style={{
                            height: 180,
                            display: "flex",
                            alignItems: "center",
                            justifyContent: "center",
                            background: "#eef2f7",
                            color: "#94a3b8",
                          }}
                        >
                          <PictureOutlined style={{ fontSize: 36 }} />
                        </div>
                      )
                    }
                  >
                    <Card.Meta
                      title={
                        <Space wrap>
                          <span>{album.name}</span>
                          {album.permission === "restricted" && <Tag color="orange">受限</Tag>}
                          {album.allowTouristUpload && <Tag color="blue">可游客上传</Tag>}
                        </Space>
                      }
                      description={
                        <Space split="|" size={4}>
                          <span>{album.imageCount ?? 0} 张</span>
                          <span>{album.viewCount ?? 0} 浏览</span>
                          <span>{album.followerCount ?? 0} 关注</span>
                        </Space>
                      }
                    />
                  </Card>
                ))}
              </div>
            ) : (
              <Empty description="暂无公开相册" />
            )}
          </Spin>
          <div style={{ textAlign: "center", marginTop: 24 }}>
            <Pagination
              current={page}
              pageSize={24}
              total={total}
              showSizeChanger={false}
              onChange={(next) => void load(next)}
            />
          </div>
        </Card>
      </div>
    </div>
  );
}
