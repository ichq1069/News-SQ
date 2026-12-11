import { useCallback, useEffect, useState } from "react";
import { Avatar, Card, Empty, Pagination, Spin, Typography, message } from "antd";
import { UserOutlined } from "@ant-design/icons";
import { useParams } from "react-router-dom";
import { stbErrorMessage, stbPost } from "../../lib/stb-api";

const { Text } = Typography;

type PublicUser = {
  _id: string;
  username: string;
  avatar?: string;
  createdAt?: string | null;
};

type PublicAlbum = {
  _id: string;
  name: string;
  coverImage?: { thumb?: string } | null;
  coverFallback?: { thumb?: string } | null;
};

const PAGE_SIZE = 10;

function absoluteUrl(value?: string): string {
  if (!value) return "";
  if (/^https?:\/\//.test(value)) return value;
  return `${window.location.origin}${value}`;
}

function formatDate(value?: string | null): string {
  if (!value) return "-";
  return String(value).replace("T", " ").slice(0, 10);
}

export function StbUserPage() {
  const { userId } = useParams();
  const [user, setUser] = useState<PublicUser | null>(null);
  const [albums, setAlbums] = useState<PublicAlbum[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [loadingUser, setLoadingUser] = useState(false);
  const [loadingAlbums, setLoadingAlbums] = useState(false);

  const fetchUser = useCallback(async () => {
    if (!userId) return;
    setLoadingUser(true);
    setUser(null);
    try {
      const data = await stbPost<PublicUser>(`/public/users/${userId}`, {});
      setUser(data);
    } catch (error) {
      message.error(stbErrorMessage(error, "获取用户信息失败"));
    } finally {
      setLoadingUser(false);
    }
  }, [userId]);

  const fetchAlbums = useCallback(
    async (nextPage: number) => {
      if (!userId) return;
      setLoadingAlbums(true);
      try {
        const data = await stbPost<{ albums: PublicAlbum[]; total: number }>(
          `/public/users/${userId}/albums`,
          { page: nextPage, limit: PAGE_SIZE }
        );
        setAlbums(data.albums || []);
        setTotal(data.total || 0);
        setPage(nextPage);
      } catch (error) {
        message.error(stbErrorMessage(error, "获取公开相册列表失败"));
      } finally {
        setLoadingAlbums(false);
      }
    },
    [userId]
  );

  useEffect(() => {
    void fetchUser();
    void fetchAlbums(1);
  }, [fetchUser, fetchAlbums]);

  return (
    <div style={{ maxWidth: 800, margin: "0 auto", display: "flex", flexDirection: "column", gap: 20 }}>
      <Card>
        <Spin spinning={loadingUser}>
          {user ? (
            <div style={{ display: "flex", alignItems: "center", gap: 20 }}>
              <Avatar size={80} src={absoluteUrl(user.avatar)} icon={<UserOutlined />} />
              <div>
                <Typography.Title level={4} style={{ margin: 0 }}>
                  {user.username}
                </Typography.Title>
                <Text type="secondary">注册时间: {formatDate(user.createdAt)}</Text>
              </div>
            </div>
          ) : (
            <Empty description="用户不存在" />
          )}
        </Spin>
      </Card>

      {user ? (
        <Card title={`${user.username}的公开相册`}>
          <Spin spinning={loadingAlbums}>
            {albums.length === 0 && !loadingAlbums ? (
              <Empty description="暂无公开相册" />
            ) : (
              <div className="qtb-user-albums">
                {albums.map((album) => {
                  const cover = album.coverImage || album.coverFallback;
                  const src = cover?.thumb || "";
                  return (
                    <Card
                      key={album._id}
                      hoverable
                      cover={
                        <div className="qtb-user-album-cover">
                          {src ? (
                            <img src={absoluteUrl(src)} alt={album.name} loading="lazy" />
                          ) : (
                            <div className="qtb-user-album-none">无封面</div>
                          )}
                        </div>
                      }
                      onClick={() => window.open(`/stb/site/album/${album._id}`, "_blank")}
                    >
                      <Text ellipsis style={{ display: "block" }}>
                        {album.name}
                      </Text>
                    </Card>
                  );
                })}
              </div>
            )}
            {total > PAGE_SIZE ? (
              <div style={{ textAlign: "center", marginTop: 20 }}>
                <Pagination current={page} pageSize={PAGE_SIZE} total={total} onChange={(next) => void fetchAlbums(next)} />
              </div>
            ) : null}
          </Spin>
        </Card>
      ) : null}
    </div>
  );
}
