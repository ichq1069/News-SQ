import { useCallback, useEffect, useState } from "react";
import {
  Button,
  Card,
  Divider,
  Empty,
  Form,
  Input,
  Modal,
  Pagination,
  Popconfirm,
  Select,
  Space,
  Spin,
  Switch,
  Tag,
  Typography,
  message,
} from "antd";
import { ArrowLeftOutlined, CheckOutlined } from "@ant-design/icons";
import { useNavigate, useParams } from "react-router-dom";
import { stbDelete, stbErrorMessage, stbGet, stbPatch, stbPost } from "../../lib/stb-api";

const { Text } = Typography;

type AlbumDetail = {
  _id: string;
  name?: string;
  permission?: string;
  allowTouristUpload?: boolean;
  coverImage?: { _id?: string; thumb?: string; url?: string } | string | null;
  coverFallback?: { thumb?: string; url?: string } | null;
  whitelist?: { _id: string; username?: string }[];
};

type ManageImage = {
  _id: string;
  thumb?: string;
  url?: string;
  filename?: string;
  isPublic?: boolean;
};

type AccessRequest = {
  _id: string;
  message?: string;
  createdAt?: string | null;
  user?: { username?: string } | string;
};

type TouristUpload = {
  _id: string;
  thumb?: string;
  filename?: string;
  uploaderEmail?: string;
  createdAt?: string | null;
};

const PAGE_SIZE = 24;
const COVER_PAGE_SIZE = 12;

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

function formatDate(value?: string | null): string {
  if (!value) return "-";
  return String(value).replace("T", " ").slice(0, 16);
}

const PERMISSION_OPTIONS = [
  { value: "public", label: "公开" },
  { value: "restricted", label: "私域" },
  { value: "private", label: "私有" },
];

export function StbAlbumManagePage() {
  const { albumId } = useParams();
  const navigate = useNavigate();

  const [album, setAlbum] = useState<AlbumDetail | null>(null);
  const [loading, setLoading] = useState(false);
  const [form] = Form.useForm();
  const [passwordInput, setPasswordInput] = useState("");
  const [savingBasic, setSavingBasic] = useState(false);

  const [whitelistUsername, setWhitelistUsername] = useState("");
  const [whitelistLoading, setWhitelistLoading] = useState(false);

  const [requests, setRequests] = useState<AccessRequest[]>([]);
  const [requestsLoading, setRequestsLoading] = useState(false);

  const [touristUploads, setTouristUploads] = useState<TouristUpload[]>([]);
  const [touristLoading, setTouristLoading] = useState(false);

  const [images, setImages] = useState<ManageImage[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [loadingImages, setLoadingImages] = useState(false);
  const [selectedIds, setSelectedIds] = useState<string[]>([]);

  const [coverVisible, setCoverVisible] = useState(false);
  const [coverImages, setCoverImages] = useState<ManageImage[]>([]);
  const [coverTotal, setCoverTotal] = useState(0);
  const [coverPage, setCoverPage] = useState(1);
  const [coverLoading, setCoverLoading] = useState(false);

  const coverId = typeof album?.coverImage === "object" ? album?.coverImage?._id : album?.coverImage;

  const loadAlbum = useCallback(async () => {
    if (!albumId) return;
    setLoading(true);
    try {
      const data = await stbGet<{ album: AlbumDetail }>(`/auth/albums/${albumId}`);
      setAlbum(data.album);
      form.setFieldsValue({
        name: data.album.name,
        permission: data.album.permission || "public",
        allowTouristUpload: Boolean(data.album.allowTouristUpload),
      });
      if (data.album.permission === "restricted") {
        void fetchRequests();
      }
    } catch (error) {
      message.error(stbErrorMessage(error, "相册不存在或无权访问"));
      navigate("/stb/albums");
    } finally {
      setLoading(false);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [albumId]);

  const fetchRequests = useCallback(async () => {
    if (!albumId) return;
    setRequestsLoading(true);
    try {
      const data = await stbGet<{ requests: AccessRequest[] }>(`/auth/albums/${albumId}/access-requests`, { status: "pending" });
      setRequests(data.requests || []);
    } catch {
      setRequests([]);
    } finally {
      setRequestsLoading(false);
    }
  }, [albumId]);

  const fetchTouristUploads = useCallback(async () => {
    if (!albumId) return;
    setTouristLoading(true);
    try {
      const data = await stbGet<{ images: TouristUpload[] }>(`/auth/albums/${albumId}/tourist-uploads`, { status: "pending" });
      setTouristUploads(data.images || []);
    } catch {
      setTouristUploads([]);
    } finally {
      setTouristLoading(false);
    }
  }, [albumId]);

  const fetchImages = useCallback(
    async (nextPage: number) => {
      if (!albumId) return;
      setLoadingImages(true);
      try {
        const data = await stbPost<{ images: ManageImage[]; total: number }>("/auth/my", {
          page: nextPage,
          limit: PAGE_SIZE,
          albumId,
        });
        setImages(data.images || []);
        setTotal(data.total || 0);
        setPage(nextPage);
        setSelectedIds([]);
      } catch (error) {
        message.error(stbErrorMessage(error, "获取相册图片失败"));
      } finally {
        setLoadingImages(false);
      }
    },
    [albumId]
  );

  useEffect(() => {
    void loadAlbum();
    void fetchTouristUploads();
    void fetchImages(1);
  }, [loadAlbum, fetchTouristUploads, fetchImages]);

  const saveBasic = async () => {
    const values = await form.validateFields();
    if (!albumId) return;
    setSavingBasic(true);
    try {
      const payload: Record<string, unknown> = {
        name: values.name,
        permission: values.permission,
        allowTouristUpload: values.allowTouristUpload,
      };
      if (values.permission === "restricted" && passwordInput) {
        payload.accessPassword = passwordInput;
      }
      await stbPatch(`/auth/albums/${albumId}`, payload);
      message.success("基本信息已保存");
      setPasswordInput("");
      await loadAlbum();
    } catch (error) {
      message.error(stbErrorMessage(error, "保存失败"));
    } finally {
      setSavingBasic(false);
    }
  };

  const clearPassword = async () => {
    if (!albumId) return;
    try {
      await stbPatch(`/auth/albums/${albumId}`, { accessPassword: null });
      message.success("访问密码已清除");
      await loadAlbum();
    } catch (error) {
      message.error(stbErrorMessage(error, "清除密码失败"));
    }
  };

  const addWhitelist = async () => {
    if (!albumId || !whitelistUsername.trim()) return;
    setWhitelistLoading(true);
    try {
      await stbPost(`/auth/albums/${albumId}/whitelist`, { username: whitelistUsername.trim() });
      message.success("已添加白名单");
      setWhitelistUsername("");
      await loadAlbum();
    } catch (error) {
      message.error(stbErrorMessage(error, "添加白名单失败"));
    } finally {
      setWhitelistLoading(false);
    }
  };

  const removeWhitelist = async (userId: string) => {
    if (!albumId) return;
    try {
      await stbDelete(`/auth/albums/${albumId}/whitelist/${userId}`);
      message.success("已移除");
      await loadAlbum();
    } catch (error) {
      message.error(stbErrorMessage(error, "移除失败"));
    }
  };

  const handleRequest = async (request: AccessRequest, action: "approve" | "reject") => {
    try {
      await stbPatch(`/auth/access-requests/${request._id}`, { action });
      message.success(action === "approve" ? "已通过" : "已驳回");
      await fetchRequests();
    } catch (error) {
      message.error(stbErrorMessage(error, "操作失败"));
    }
  };

  const handleTouristUpload = async (image: TouristUpload, action: "approve" | "reject") => {
    if (!albumId) return;
    try {
      await stbPost(`/auth/albums/${albumId}/tourist-uploads/${image._id}/${action}`);
      message.success(action === "approve" ? "已通过" : "已驳回");
      await fetchTouristUploads();
    } catch (error) {
      message.error(stbErrorMessage(error, "操作失败"));
    }
  };

  const setCover = async (imageId: string | null) => {
    if (!albumId) return;
    try {
      await stbPatch(`/auth/albums/${albumId}`, { coverImage: imageId });
      message.success(imageId ? "封面已更新" : "封面已移除");
      setCoverVisible(false);
      await loadAlbum();
    } catch (error) {
      message.error(stbErrorMessage(error, "封面设置失败"));
    }
  };

  const fetchCoverImages = useCallback(
    async (nextPage: number) => {
      if (!albumId) return;
      setCoverLoading(true);
      try {
        const data = await stbPost<{ images: ManageImage[]; total: number }>("/auth/my", {
          page: nextPage,
          limit: COVER_PAGE_SIZE,
          albumId,
        });
        setCoverImages(data.images || []);
        setCoverTotal(data.total || 0);
        setCoverPage(nextPage);
      } catch (error) {
        message.error(stbErrorMessage(error, "获取图片失败"));
      } finally {
        setCoverLoading(false);
      }
    },
    [albumId]
  );

  const openCoverSelect = () => {
    setCoverVisible(true);
    void fetchCoverImages(1);
  };

  const runBatch = async (promise: Promise<unknown>, successText: string) => {
    try {
      await promise;
      message.success(successText);
      setSelectedIds([]);
      await fetchImages(page);
      await loadAlbum();
    } catch (error) {
      message.error(stbErrorMessage(error, "批量操作失败"));
    }
  };

  const toggleSelect = (imageId: string) => {
    setSelectedIds((prev) =>
      prev.includes(imageId) ? prev.filter((id) => id !== imageId) : [...prev, imageId]
    );
  };

  const permission = Form.useWatch("permission", form);

  return (
    <Spin spinning={loading}>
      <Card
        title={
          <Space>
            <Button size="small" icon={<ArrowLeftOutlined />} onClick={() => navigate("/stb/albums")}>
              返回
            </Button>
            <span>{album?.name || "相册"}</span>
            {album?.permission ? (
              <Tag color={album.permission === "public" ? "success" : album.permission === "private" ? "error" : "warning"}>
                {album.permission}
              </Tag>
            ) : null}
          </Space>
        }
      >
        <Divider titlePlacement="left" style={{ marginTop: 0 }}>
          基本信息
        </Divider>
        <Form form={form} layout="vertical">
          <Space wrap align="start" style={{ width: "100%" }}>
            <Form.Item name="name" label="相册名称" rules={[{ required: true, message: "请输入相册名称" }]}>
              <Input placeholder="请输入相册名称" style={{ width: 280 }} />
            </Form.Item>
            <Form.Item name="permission" label="权限" style={{ minWidth: 160 }}>
              <Select options={PERMISSION_OPTIONS} />
            </Form.Item>
          </Space>
          {permission === "restricted" ? (
            <Form.Item label="访问密码">
              <Space>
                <Input.Password
                  value={passwordInput}
                  onChange={(event) => setPasswordInput(event.target.value)}
                  placeholder="留空保持当前密码不变，输入新密码则重设"
                  style={{ width: 320 }}
                />
                <Button danger disabled={passwordInput !== ""} onClick={() => void clearPassword()}>
                  清除密码
                </Button>
              </Space>
              <div>
                <Text type="secondary">访客可凭密码解锁，也可由你审批申请或加入白名单</Text>
              </div>
            </Form.Item>
          ) : null}
          <Form.Item name="allowTouristUpload" label="游客上传" valuePropName="checked">
            <Switch />
          </Form.Item>
          <Text type="secondary">开启后游客可向该相册上传图片，需填写邮箱，上传后进入待审核</Text>
          <Form.Item style={{ marginTop: 12 }}>
            <Button type="primary" loading={savingBasic} onClick={() => void saveBasic()}>
              保存基本信息
            </Button>
          </Form.Item>
        </Form>

        <Divider titlePlacement="left">封面图片</Divider>
        <Space align="center">
          <Button onClick={openCoverSelect}>选择封面</Button>
          {coverId ? (
            <Button danger onClick={() => void setCover(null)}>
              移除封面
            </Button>
          ) : null}
          {album?.coverImage || album?.coverFallback ? (
            <img
              src={absoluteUrl(
                (album.coverImage as { thumb?: string } | null)?.thumb ||
                  (album.coverImage as { url?: string } | null)?.url ||
                  album.coverFallback?.thumb ||
                  album.coverFallback?.url
              )}
              alt="封面"
              style={{ width: 96, height: 64, objectFit: "cover", borderRadius: 4 }}
            />
          ) : null}
        </Space>

        <Divider titlePlacement="left">用户管理</Divider>
        <Space style={{ marginBottom: 8 }}>
          <Input
            placeholder="输入注册用户名"
            style={{ width: 200 }}
            value={whitelistUsername}
            onChange={(event) => setWhitelistUsername(event.target.value)}
          />
          <Button type="primary" loading={whitelistLoading} onClick={() => void addWhitelist()}>
            添加白名单
          </Button>
        </Space>
        <div>
          {album?.whitelist?.length ? (
            <Space wrap>
              {album.whitelist.map((user) => (
                <Tag key={user._id} closable onClose={() => void removeWhitelist(user._id)}>
                  {user.username || user._id}
                </Tag>
              ))}
            </Space>
          ) : (
            <Text type="secondary">白名单为空</Text>
          )}
        </div>

        <div style={{ marginTop: 16, marginBottom: 8 }}>
          <Text strong>访问申请</Text>
        </div>
        <Spin spinning={requestsLoading}>
          {requests.length ? (
            <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
              {requests.map((request) => (
                <div key={request._id} style={{ display: "flex", alignItems: "center", gap: 12 }}>
                  <Text strong>{ownerName(request.user)}</Text>
                  {request.message ? <Text type="secondary">{request.message}</Text> : null}
                  <Text type="secondary">{formatDate(request.createdAt)}</Text>
                  <Space style={{ marginLeft: "auto" }}>
                    <Button size="small" type="primary" onClick={() => void handleRequest(request, "approve")}>
                      通过
                    </Button>
                    <Button size="small" danger onClick={() => void handleRequest(request, "reject")}>
                      驳回
                    </Button>
                  </Space>
                </div>
              ))}
            </div>
          ) : (
            <Text type="secondary">暂无待审批申请</Text>
          )}
        </Spin>

        <div style={{ marginTop: 16, marginBottom: 8 }}>
          <Text strong>游客上传审核</Text>
        </div>
        <Spin spinning={touristLoading}>
          {touristUploads.length ? (
            <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
              {touristUploads.map((upload) => (
                <div key={upload._id} style={{ display: "flex", alignItems: "center", gap: 12 }}>
                  <img
                    src={absoluteUrl(upload.thumb)}
                    alt={upload.filename || ""}
                    style={{ width: 48, height: 48, objectFit: "cover", borderRadius: 4 }}
                  />
                  <Text strong>{upload.uploaderEmail || "未知游客"}</Text>
                  <Text type="secondary">{formatDate(upload.createdAt)}</Text>
                  <Space style={{ marginLeft: "auto" }}>
                    <Button size="small" type="primary" onClick={() => void handleTouristUpload(upload, "approve")}>
                      通过
                    </Button>
                    <Button size="small" danger onClick={() => void handleTouristUpload(upload, "reject")}>
                      驳回
                    </Button>
                  </Space>
                </div>
              ))}
            </div>
          ) : (
            <Text type="secondary">暂无待审核游客上传</Text>
          )}
        </Spin>

        <Divider titlePlacement="left">图片</Divider>
        <div style={{ display: "flex", flexWrap: "wrap", gap: 8, marginBottom: 12, alignItems: "center" }}>
          <Button
            size="small"
            onClick={() => setSelectedIds(images.length === selectedIds.length ? [] : images.map((image) => image._id))}
          >
            {images.length > 0 && images.length === selectedIds.length ? "取消全选" : "全选本页"}
          </Button>
          <Text type="secondary">
            已选 {selectedIds.length} / {images.length} 张
          </Text>
          <Space wrap>
            <Button size="small" disabled={selectedIds.length !== 1} onClick={() => void setCover(selectedIds[0])}>
              设为封面
            </Button>
            <Button
              size="small"
              disabled={!selectedIds.length}
              onClick={() =>
                void runBatch(
                  stbPatch("/auth/images/album/batch", { imageIds: selectedIds, albumId: null }),
                  "已移出相册"
                )
              }
            >
              移出相册
            </Button>
            <Button
              size="small"
              disabled={!selectedIds.length}
              onClick={() =>
                void runBatch(
                  stbPatch("/auth/images/public/batch", { imageIds: selectedIds, isPublic: true }),
                  "已公开"
                )
              }
            >
              公开
            </Button>
            <Button
              size="small"
              disabled={!selectedIds.length}
              onClick={() =>
                void runBatch(
                  stbPatch("/auth/images/public/batch", { imageIds: selectedIds, isPublic: false }),
                  "已设为私密"
                )
              }
            >
              私密
            </Button>
            <Popconfirm
              title="确认删除选中的图片？"
              onConfirm={() =>
                void runBatch(
                  stbPost("/auth/images/delete/batch", { imageIds: selectedIds }),
                  "已删除"
                )
              }
            >
              <Button size="small" danger disabled={!selectedIds.length}>
                删除
              </Button>
            </Popconfirm>
            <Button size="small" disabled={!selectedIds.length} onClick={() => setSelectedIds([])}>
              取消选择
            </Button>
          </Space>
        </div>
        {!loadingImages && images.length === 0 ? <Empty description="暂无图片" /> : null}
        <div className="qtb-manage-grid">
          {images.map((image) => (
            <div
              key={image._id}
              className={`qtb-manage-cell${selectedIds.includes(image._id) ? " is-selected" : ""}`}
              onClick={() => toggleSelect(image._id)}
            >
              <img src={absoluteUrl(image.thumb || image.url)} alt={image.filename || ""} loading="lazy" />
              {coverId === image._id ? <span className="qtb-cell-badge">封面</span> : null}
              {image.isPublic === false ? <span className="qtb-cell-private">私密</span> : null}
              {selectedIds.includes(image._id) ? (
                <span className="qtb-cell-check">
                  <CheckOutlined />
                </span>
              ) : null}
            </div>
          ))}
        </div>
        <div style={{ textAlign: "center", marginTop: 16 }}>
          <Pagination current={page} pageSize={PAGE_SIZE} total={total} onChange={(next) => void fetchImages(next)} />
          <Text type="secondary">共 {total} 张</Text>
        </div>
      </Card>

      <Modal open={coverVisible} onCancel={() => setCoverVisible(false)} title="选择相册封面" width="80%" footer={null}>
        <Spin spinning={coverLoading}>
          {coverImages.length === 0 && !coverLoading ? <Empty description="暂无图片可选" /> : null}
          <div className="qtb-cover-select-grid">
            {coverImages.map((image) => (
              <div key={image._id} className="qtb-cover-select-item" onClick={() => void setCover(image._id)}>
                <img src={absoluteUrl(image.thumb || image.url)} alt={image.filename || ""} />
                <p>{image.filename}</p>
              </div>
            ))}
          </div>
          <div style={{ textAlign: "center", marginTop: 16 }}>
            <Pagination
              current={coverPage}
              pageSize={COVER_PAGE_SIZE}
              size="small"
              total={coverTotal}
              onChange={(next) => void fetchCoverImages(next)}
            />
          </div>
        </Spin>
      </Modal>
    </Spin>
  );
}
