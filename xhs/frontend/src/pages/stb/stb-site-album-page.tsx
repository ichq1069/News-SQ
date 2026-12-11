import axios from "axios";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  Alert,
  Button,
  Card,
  Col,
  Descriptions,
  Empty,
  Image,
  Input,
  Modal,
  Pagination,
  Row,
  Segmented,
  Select,
  Space,
  Spin,
  Tag,
  Typography,
  Upload,
  message,
} from "antd";
import { ArrowLeftOutlined, InboxOutlined } from "@ant-design/icons";
import { useNavigate, useParams } from "react-router-dom";
import { fetchQtbStbSessionToken } from "../../lib/api";

const { Text, Title } = Typography;

type PublicImage = {
  _id: string;
  name?: string;
  thumb?: string;
  url?: string;
  width?: number;
  height?: number;
  mediaType?: string;
  createdAt?: string | null;
};

type PublicAlbumDetail = {
  _id: string;
  name?: string;
  permission?: string;
  user?: { username?: string } | string;
  allowTouristUpload?: boolean;
};

type Stats = { photos: number; videos: number; followers: number; viewCount: number };

const publicHttp = axios.create({ baseURL: "/api/stb" });

const PAGE_SIZE = 24;

function ownerName(value?: { username?: string } | string): string {
  if (!value) return "-";
  if (typeof value === "string") return value;
  return value.username || "-";
}

function deviceFingerprint(): string {
  const key = "qtbAlbumFingerprint";
  let value = localStorage.getItem(key) || "";
  if (value.length < 8) {
    value = Array.from({ length: 16 }, () => Math.floor(Math.random() * 16).toString(16)).join("");
    localStorage.setItem(key, value);
  }
  return value;
}

export function StbSiteAlbumPage() {
  const { albumId } = useParams();
  const navigate = useNavigate();

  const [album, setAlbum] = useState<PublicAlbumDetail | null>(null);
  const [stats, setStats] = useState<Stats | null>(null);
  const [images, setImages] = useState<PublicImage[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [mediaType, setMediaType] = useState<"all" | "image" | "video">("all");
  const [sortField, setSortField] = useState<"capturedAt" | "createdAt">("capturedAt");
  const [sortDir, setSortDir] = useState<"asc" | "desc">("desc");
  const [loading, setLoading] = useState(false);
  const [current, setCurrent] = useState<PublicImage | null>(null);

  const [denied, setDenied] = useState<{ reason: string; hasPassword: boolean } | null>(null);
  const [password, setPassword] = useState("");
  const [unlocking, setUnlocking] = useState(false);
  const [accessToken, setAccessToken] = useState("");

  const [requestMessage, setRequestMessage] = useState("");
  const [requestSubmitting, setRequestSubmitting] = useState(false);
  const [requestSubmitted, setRequestSubmitted] = useState(false);

  const [touristOpen, setTouristOpen] = useState(false);
  const [touristFiles, setTouristFiles] = useState<File[]>([]);
  const [touristEmail, setTouristEmail] = useState("");
  const [touristUploading, setTouristUploading] = useState(false);

  const accessRef = useRef(accessToken);
  accessRef.current = accessToken;

  const load = useCallback(
    async (nextPage = 1, nextType = mediaType, nextField = sortField, nextDir = sortDir) => {
      if (!albumId) return;
      setLoading(true);
      setDenied(null);
      try {
        const { data } = await publicHttp.post<{
          images: PublicImage[];
          total: number;
          album: PublicAlbumDetail;
          stats: Stats | null;
        }>(`/public/albums/${albumId}/images`, {
          page: nextPage,
          limit: PAGE_SIZE,
          sort: nextDir,
          sortField: nextField,
          mediaType: nextType,
        }, {
          headers: accessRef.current ? { "x-album-access-token": accessRef.current } : undefined,
        });
        setAlbum(data.album || null);
        setImages(data.images || []);
        setTotal(data.total || 0);
        setStats(data.stats || null);
        setPage(nextPage);
      } catch (error) {
        const axiosError = error as { response?: { status?: number; data?: { detail?: unknown } } };
        const status = axiosError.response?.status;
        const payload = axiosError.response?.data;
        const detail = payload?.detail;
        if (status === 404) {
          setDenied({ reason: "not_found", hasPassword: false });
        } else if (status === 401 && detail && typeof detail === "object") {
          const record = detail as { reason?: string; hasPassword?: boolean };
          setDenied({ reason: record.reason || "login_required", hasPassword: Boolean(record.hasPassword) });
        } else if (status === 401) {
          setDenied({ reason: "login_required", hasPassword: false });
        } else {
          message.error("读取相册图片失败");
        }
      } finally {
        setLoading(false);
      }
    },
    [albumId, mediaType, sortField, sortDir]
  );

  useEffect(() => {
    setAccessToken("");
    setRequestSubmitted(false);
    void load(1, mediaType, sortField, sortDir);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [albumId]);

  const reportView = useCallback(async () => {
    if (!albumId) return;
    try {
      await publicHttp.post(`/public/albums/${albumId}/view`, { fingerprint: deviceFingerprint() });
    } catch {
      // 浏览计数失败不阻塞
    }
  }, [albumId]);

  useEffect(() => {
    if (images.length > 0) {
      void reportView();
    }
  }, [images.length, reportView]);

  useEffect(() => {
    const albumKey = albumId;
    const token = accessRef.current;
    const startedAt = Date.now();
    return () => {
      const seconds = Math.round((Date.now() - startedAt) / 1000);
      if (!albumKey || !token || seconds < 5) return;
      const payload = JSON.stringify({ seconds, token });
      if (navigator.sendBeacon) {
        navigator.sendBeacon(`/api/stb/public/albums/${albumKey}/stay`, new Blob([payload], { type: "application/json" }));
      }
    };
  }, [albumId, accessToken]);

  const unlock = async () => {
    if (!albumId || !password) return;
    setUnlocking(true);
    try {
      const { data } = await publicHttp.post<{ token: string }>(`/public/albums/${albumId}/unlock`, { password });
      setAccessToken(data.token);
      setPassword("");
      message.success("解锁成功");
      await load(1);
    } catch (error) {
      const detail = (error as { response?: { data?: { detail?: string } } }).response?.data?.detail;
      message.error(typeof detail === "string" ? detail : "访问密码错误");
    } finally {
      setUnlocking(false);
    }
  };

  const submitRequest = async () => {
    if (!albumId) return;
    setRequestSubmitting(true);
    try {
      const session = await fetchQtbStbSessionToken();
      await publicHttp.post(
        `/public/albums/${albumId}/access-request`,
        { message: requestMessage },
        { headers: { Authorization: `Bearer ${session.token}` } }
      );
      setRequestSubmitted(true);
      message.success("申请已提交，等待相册创建者审批");
    } catch (error) {
      const detail = (error as { response?: { data?: { detail?: string } } }).response?.data?.detail;
      message.error(typeof detail === "string" ? detail : "申请提交失败");
    } finally {
      setRequestSubmitting(false);
    }
  };

  const uploadTourist = async () => {
    if (!albumId || touristFiles.length === 0) return;
    const email = touristEmail.trim();
    if (!email) {
      message.warning("请填写QQ号或邮箱");
      return;
    }
    setTouristUploading(true);
    let success = 0;
    for (const file of touristFiles) {
      const formData = new FormData();
      formData.append("image", file);
      formData.append("albumId", albumId);
      formData.append("email", email);
      try {
        await publicHttp.post("/tourist/upload", formData, {
          headers: { "Content-Type": "multipart/form-data" },
        });
        success += 1;
      } catch (error) {
        const detail = (error as { response?: { data?: { detail?: string } } }).response?.data?.detail;
        message.error(`${file.name}: ${typeof detail === "string" ? detail : "上传失败"}`);
      }
    }
    setTouristUploading(false);
    if (success > 0) {
      message.success(`${success} 个文件已提交，等待审核`);
      setTouristOpen(false);
      setTouristFiles([]);
    }
  };

  const permissionTag = album?.permission ? (
    <Tag color={album.permission === "public" ? "green" : album.permission === "private" ? "red" : "orange"}>
      {album.permission === "public" ? "公开" : album.permission === "private" ? "私有" : "私域"}
    </Tag>
  ) : null;

  const renderDenied = () => {
    if (!denied) return null;
    if (denied.reason === "not_found") {
      return <Alert type="warning" showIcon message="相册不存在或不是公开相册" />;
    }
    if (denied.reason === "password_required") {
      return (
        <Card style={{ maxWidth: 420, margin: "40px auto" }}>
          <Space direction="vertical" style={{ width: "100%" }}>
            <Title level={4} style={{ margin: 0 }}>
              该相册需要访问密码
            </Title>
            <Text type="secondary">请输入相册密码解锁，解锁后 12 小时内有效</Text>
            <Input.Password
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              placeholder="访问密码"
              onPressEnter={() => void unlock()}
            />
            <Button type="primary" loading={unlocking} onClick={() => void unlock()}>
              解锁
            </Button>
          </Space>
        </Card>
      );
    }
    if (denied.reason === "request_pending" || denied.reason === "request" || denied.reason === "login_required") {
      const pending = denied.reason === "request_pending";
      return (
        <Card style={{ maxWidth: 480, margin: "40px auto" }}>
          <Space direction="vertical" style={{ width: "100%" }}>
            <Title level={4} style={{ margin: 0 }}>
              {pending ? "访问申请审核中" : "该相册需要申请访问"}
            </Title>
            {pending ? (
              <Text type="secondary">你的访问申请正在等待相册创建者审批。</Text>
            ) : requestSubmitted ? (
              <Text type="secondary">申请已提交，等待相册创建者审批。</Text>
            ) : (
              <>
                <Text type="secondary">提交申请后，由相册创建者审批通过即可访问。</Text>
                <Input.TextArea
                  value={requestMessage}
                  onChange={(event) => setRequestMessage(event.target.value)}
                  placeholder="申请留言（可选）"
                  rows={3}
                />
                <Button type="primary" loading={requestSubmitting} onClick={() => void submitRequest()}>
                  提交申请
                </Button>
              </>
            )}
          </Space>
        </Card>
      );
    }
    return <Alert type="warning" showIcon message="请登录后访问该相册" />;
  };

  return (
    <div style={{ minHeight: "100vh", background: "#f5f7fa" }}>
      <div style={{ background: "#fff", borderBottom: "1px solid #e5e7eb", padding: "12px 16px" }}>
        <div style={{ maxWidth: 1200, margin: "0 auto", display: "flex", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
          <Button icon={<ArrowLeftOutlined />} onClick={() => navigate("/stb/site")}>
            返回图集
          </Button>
          <Title level={4} style={{ margin: 0 }}>
            {album?.name || "相册"}
          </Title>
          {permissionTag}
          {stats ? (
            <Text type="secondary">
              图片 {stats.photos} · 视频 {stats.videos} · 关注 {stats.followers} · 浏览 {stats.viewCount}
            </Text>
          ) : null}
          <div style={{ flex: 1 }} />
          {album?.allowTouristUpload && !denied ? (
            <Button type="primary" onClick={() => setTouristOpen(true)}>
              上传到此相册
            </Button>
          ) : null}
        </div>
      </div>

      <div style={{ maxWidth: 1200, margin: "0 auto", padding: "24px 16px 48px" }}>
        {denied ? (
          renderDenied()
        ) : (
          <Spin spinning={loading}>
            <div style={{ marginBottom: 16, display: "flex", gap: 12, flexWrap: "wrap" }}>
              <Segmented
                value={mediaType}
                onChange={(value) => {
                  const next = value as "all" | "image" | "video";
                  setMediaType(next);
                  void load(1, next, sortField, sortDir);
                }}
                options={[
                  { label: "全部", value: "all" },
                  { label: "图片", value: "image" },
                  { label: "视频", value: "video" },
                ]}
              />
              <Select
                value={sortField}
                style={{ width: 140 }}
                options={[
                  { label: "拍摄时间", value: "capturedAt" },
                  { label: "上传时间", value: "createdAt" },
                ]}
                onChange={(value) => {
                  const next = value as "capturedAt" | "createdAt";
                  setSortField(next);
                  void load(1, mediaType, next, sortDir);
                }}
              />
              <Segmented
                value={sortDir}
                onChange={(value) => {
                  const next = value as "asc" | "desc";
                  setSortDir(next);
                  void load(1, mediaType, sortField, next);
                }}
                options={[
                  { label: "降序", value: "desc" },
                  { label: "升序", value: "asc" },
                ]}
              />
            </div>

            {images.length ? (
              <Row gutter={[12, 12]}>
                {images.map((image) => (
                  <Col xs={12} sm={8} md={6} lg={4} key={image._id}>
                    <Card size="small" hoverable bodyStyle={{ padding: 8 }} onClick={() => setCurrent(image)}>
                      {image.mediaType === "video" ? (
                        <video
                          src={`${image.url || ""}#t=0.1`}
                          preload="metadata"
                          muted
                          playsInline
                          style={{ width: "100%", height: 160, objectFit: "cover", borderRadius: 4, background: "#14181f" }}
                        />
                      ) : image.thumb || image.url ? (
                        <Image
                          src={image.thumb || image.url}
                          alt={image.name || "image"}
                          preview={false}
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
              <Pagination
                current={page}
                pageSize={PAGE_SIZE}
                total={total}
                showSizeChanger={false}
                onChange={(next) => void load(next)}
              />
            </div>
          </Spin>
        )}
      </div>

      <Modal open={Boolean(current)} onCancel={() => setCurrent(null)} footer={null} width={860}>
        {current ? (
          <div style={{ textAlign: "center", background: "#14181f" }}>
            {current.mediaType === "video" ? (
              <video src={current.url} controls autoPlay style={{ maxWidth: "100%", maxHeight: 520 }} />
            ) : (
              <img src={current.url} alt={current.name || ""} style={{ maxWidth: "100%", maxHeight: 520, objectFit: "contain" }} />
            )}
          </div>
        ) : null}
      </Modal>

      <Modal
        open={touristOpen}
        onCancel={() => setTouristOpen(false)}
        title="游客上传"
        onOk={() => void uploadTourist()}
        confirmLoading={touristUploading}
        okText="上传"
      >
        <Space direction="vertical" style={{ width: "100%" }}>
          <Upload.Dragger
            multiple
            beforeUpload={() => false}
            fileList={undefined}
            onChange={({ fileList }) => {
              setTouristFiles(fileList.map((item) => item.originFileObj as File).filter(Boolean));
            }}
          >
            <p className="ant-upload-drag-icon">
              <InboxOutlined />
            </p>
            <p className="ant-upload-text">点击或拖拽文件到此处上传</p>
            <p className="ant-upload-hint">上传后进入待审核，由相册创建者审核</p>
          </Upload.Dragger>
          {touristFiles.length ? <Text>{touristFiles.length} 个文件待上传</Text> : null}
          <Input
            value={touristEmail}
            onChange={(event) => setTouristEmail(event.target.value)}
            placeholder="请填写QQ号或邮箱（用于审核通知）"
          />
        </Space>
      </Modal>
    </div>
  );
}
