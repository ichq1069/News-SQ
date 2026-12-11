import axios from "axios";
import { useCallback, useEffect, useState } from "react";
import { ArrowLeftOutlined } from "@ant-design/icons";
import { Alert, Button, Card, Col, Empty, Image, Pagination, Row, Space, Spin, Tag, Typography, message } from "antd";
import { useNavigate, useParams } from "react-router-dom";

const { Text, Title } = Typography;

type PublicImage = {
  _id: string;
  name?: string;
  thumb?: string;
  url?: string;
  width?: number;
  height?: number;
  mediaType?: string;
};

type PublicAlbumDetail = {
  _id: string;
  name?: string;
  permission?: string;
  user?: { username?: string } | string;
  allowTouristUpload?: boolean;
};

const publicHttp = axios.create({ baseURL: "/api/stb" });

function ownerName(value?: { username?: string } | string): string {
  if (!value) return "-";
  if (typeof value === "string") return value;
  return value.username || "-";
}

export function StbSiteAlbumPage() {
  const { albumId } = useParams();
  const navigate = useNavigate();
  const [album, setAlbum] = useState<PublicAlbumDetail | null>(null);
  const [images, setImages] = useState<PublicImage[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(false);
  const [denied, setDenied] = useState<{ reason: string; hasPassword: boolean } | null>(null);

  const load = useCallback(
    async (nextPage = page) => {
      if (!albumId) return;
      setLoading(true);
      setDenied(null);
      try {
        const { data } = await publicHttp.post<{
          images: PublicImage[];
          total: number;
          album: PublicAlbumDetail;
        }>(`/public/albums/${albumId}/images`, {
          page: nextPage,
          limit: 24,
          sort: "desc",
          sortField: "capturedAt",
          mediaType: "all",
        });
        setAlbum(data.album || null);
        setImages(data.images || []);
        setTotal(data.total || 0);
        setPage(nextPage);
      } catch (error) {
        const axiosError = error as { response?: { status?: number; data?: { detail?: unknown } } };
        const status = axiosError.response?.status;
        const payload = axiosError.response?.data;
        const detail = typeof payload?.detail === "string" ? { reason: payload.detail, hasPassword: false } : payload?.detail;
        if (status === 404) {
          setDenied({ reason: "not_found", hasPassword: false });
        } else if (status === 401 && detail && typeof detail === "object") {
          const reason = (detail as { reason?: string }).reason || "login_required";
          setDenied({ reason, hasPassword: Boolean((detail as { hasPassword?: boolean }).hasPassword) });
        } else if (status === 401) {
          setDenied({ reason: "login_required", hasPassword: false });
        } else {
          message.error("读取相册图片失败");
        }
      } finally {
        setLoading(false);
      }
    },
    [albumId, page]
  );

  useEffect(() => {
    void load(1);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [albumId]);

  return (
    <div style={{ minHeight: "100vh", background: "#f5f7fa" }}>
      <div style={{ background: "#fff", borderBottom: "1px solid #e5e7eb", padding: "12px 16px" }}>
        <div style={{ maxWidth: 1200, margin: "0 auto", display: "flex", alignItems: "center", gap: 12 }}>
          <Button icon={<ArrowLeftOutlined />} onClick={() => navigate("/stb/site")}>
            返回图集
          </Button>
          <Title level={4} style={{ margin: 0, flex: 1 }}>
            {album?.name || "相册"}
          </Title>
          {album?.permission && <Tag color={album.permission === "public" ? "green" : "orange"}>{album.permission}</Tag>}
        </div>
      </div>

      <div style={{ maxWidth: 1200, margin: "0 auto", padding: "24px 16px 48px" }}>
        {denied ? (
          <Alert
            type="warning"
            showIcon
            message={
              denied.reason === "password_required"
                ? "该相册需要访问密码"
                : denied.reason === "request_pending"
                ? "访问申请审核中"
                : denied.reason === "request"
                ? "该相册需要申请访问"
                : denied.reason === "not_found"
                ? "相册不存在或不是公开相册"
                : "请登录后访问该相册"
            }
            description={
              denied.reason === "login_required"
                ? "请使用 STB 对外站点登录后查看受限相册。"
                : "该相册为受限内容，需要相册所有者授权。"
            }
            action={
              <Button size="small" onClick={() => window.open("/stb-app/", "_blank", "noopener,noreferrer")}>
                打开 STB 站点
              </Button>
            }
          />
        ) : (
          <Spin spinning={loading}>
            {images.length ? (
              <Row gutter={[12, 12]}>
                {images.map((image) => (
                  <Col xs={12} sm={8} md={6} lg={4} key={image._id}>
                    <Card size="small" hoverable bodyStyle={{ padding: 8 }}>
                      {image.thumb || image.url ? (
                        <Image
                          src={image.thumb || image.url}
                          alt={image.name || "image"}
                          style={{ width: "100%", height: 160, objectFit: "cover", borderRadius: 4 }}
                        />
                      ) : (
                        <div style={{ height: 160, background: "#eef2f7", borderRadius: 4 }} />
                      )}
                      <Text ellipsis style={{ fontSize: 12, display: "block", marginTop: 6 }}>
                        {image.name || "-"}
                      </Text>
                    </Card>
                  </Col>
                ))}
              </Row>
            ) : (
              <Empty description="相册暂无图片" />
            )}
            <div style={{ textAlign: "center", marginTop: 24 }}>
              <Pagination current={page} pageSize={24} total={total} showSizeChanger={false} onChange={(next) => void load(next)} />
            </div>
          </Spin>
        )}
      </div>
    </div>
  );
}
