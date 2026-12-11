import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Button,
  Card,
  Descriptions,
  Input,
  Modal,
  Popconfirm,
  Select,
  Space,
  Table,
  Tag,
  Typography,
  message,
} from "antd";
import type { ColumnsType } from "antd/es/table";
import {
  DeleteOutlined,
  DownloadOutlined,
  EditOutlined,
  PictureOutlined,
  ReloadOutlined,
} from "@ant-design/icons";

import { stbErrorMessage, stbGet, stbPost, stbPatch, stbDelete, stbHttp } from "../../lib/stb-api";
import { formatDateTime } from "../../lib/datetime";

const { Text } = Typography;
const PAGE_SIZE = 20;

type StbImageRow = {
  _id: string;
  name?: string;
  filename?: string;
  url?: string;
  thumb?: string;
  size?: number;
  type?: string;
  mediaType?: string;
  tags?: string[];
  remarks?: string;
  isPublic?: boolean;
  status?: string;
  user?: { username?: string } | string;
  album?: { _id?: string; name?: string } | string;
  date?: string | number | null;
  createdAt?: string | null;
};

type AlbumOption = { _id: string; name: string };
type Facets = { tags: string[]; albums: AlbumOption[]; types: string[] };

function formatSize(value?: number): string {
  const num = Number(value || 0);
  if (!num) return "0 B";
  const units = ["B", "KB", "MB", "GB", "TB"];
  const index = Math.min(Math.floor(Math.log(num) / Math.log(1024)), units.length - 1);
  return `${(num / 1024 ** index).toFixed(index === 0 ? 0 : 2)} ${units[index]}`;
}

function ownerName(value?: { username?: string } | string): string {
  if (!value) return "-";
  if (typeof value === "string") return value;
  return value.username || "-";
}

function albumName(value?: { name?: string } | string): string {
  if (!value) return "未加入相册";
  if (typeof value === "string") return value;
  return value.name || "-";
}

export function StbImagesPage() {
  const [rows, setRows] = useState<StbImageRow[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(false);
  const [facets, setFacets] = useState<Facets>({ tags: [], albums: [], types: [] });
  const [search, setSearch] = useState("");
  const [albumId, setAlbumId] = useState<string | undefined>();
  const [typeFilter, setTypeFilter] = useState<string | undefined>();
  const [tagFilter, setTagFilter] = useState<string[]>([]);
  const [mediaType, setMediaType] = useState("all");
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [editing, setEditing] = useState<StbImageRow | null>(null);
  const [editRemarks, setEditRemarks] = useState("");
  const [editTags, setEditTags] = useState("");

  const albumIndex = useMemo(() => {
    const map = new Map<string, string>();
    facets.albums.forEach((album) => map.set(album._id, album.name));
    return map;
  }, [facets.albums]);

  const loadFacets = useCallback(async () => {
    try {
      const data = await stbPost<Facets>("/admin/images/facets");
      setFacets({ tags: data.tags || [], albums: data.albums || [], types: data.types || [] });
    } catch {
      // 忽略素材筛选加载失败
    }
  }, []);

  const load = useCallback(
    async (nextPage = page) => {
      setLoading(true);
      try {
        const data = await stbPost<{ images: StbImageRow[]; total: number }>("/admin/images", {
          page: nextPage,
          limit: PAGE_SIZE,
          searchQuery: search || undefined,
          albumId: albumId || undefined,
          type: typeFilter || undefined,
          tags: tagFilter.length ? tagFilter : undefined,
          mediaType,
        });
        setRows(data.images || []);
        setTotal(data.total || 0);
        setPage(nextPage);
        setSelectedIds([]);
      } catch (error) {
        message.error(stbErrorMessage(error, "读取 STB 图片失败"));
      } finally {
        setLoading(false);
      }
    },
    [albumId, mediaType, page, search, tagFilter, typeFilter]
  );

  useEffect(() => {
    void loadFacets();
  }, [loadFacets]);

  useEffect(() => {
    void load(1);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [albumId, mediaType, typeFilter, tagFilter]);

  const openEdit = (row: StbImageRow) => {
    setEditing(row);
    setEditRemarks(row.remarks || "");
    setEditTags((row.tags || []).join(", "));
  };

  const submitEdit = async () => {
    if (!editing) return;
    try {
      await stbPatch(`/admin/images/${editing._id}`, {
        remarks: editRemarks,
        tags: editTags
          .split(",")
          .map((tag) => tag.trim())
          .filter(Boolean),
      });
      message.success("图片信息已更新");
      setEditing(null);
      void load(page);
    } catch (error) {
      message.error(stbErrorMessage(error, "更新图片失败"));
    }
  };

  const removeImage = async (row: StbImageRow) => {
    try {
      await stbDelete(`/admin/images/${row._id}`);
      message.success("图片已删除");
      void load(page);
    } catch (error) {
      message.error(stbErrorMessage(error, "删除图片失败"));
    }
  };

  const batch = async (action: string, extra?: Record<string, unknown>) => {
    if (!selectedIds.length) {
      message.warning("请先选择图片");
      return;
    }
    try {
      await stbPost("/admin/images/batch", { action, ids: selectedIds, ...extra });
      message.success("批量操作完成");
      void load(page);
    } catch (error) {
      message.error(stbErrorMessage(error, "批量操作失败"));
    }
  };

  const exportLinks = async () => {
    try {
      const response = await stbHttp.post(
        "/admin/images/export-links",
        {
          albumId: albumId || undefined,
          tags: tagFilter.length ? tagFilter : undefined,
          type: typeFilter || undefined,
          mediaType,
          searchQuery: search || undefined,
          imageIds: selectedIds.length ? selectedIds : undefined,
        },
        { responseType: "blob" }
      );
      const blobUrl = URL.createObjectURL(response.data as Blob);
      const link = document.createElement("a");
      link.href = blobUrl;
      link.download = `stb-images-${Date.now()}.csv`;
      link.click();
      URL.revokeObjectURL(blobUrl);
    } catch (error) {
      message.error(stbErrorMessage(error, "导出链接失败"));
    }
  };

  const columns: ColumnsType<StbImageRow> = [
    {
      title: "预览",
      width: 88,
      render: (_, row) => {
        const src = row.thumb || row.url;
        return src ? (
          <img
            src={src}
            alt={row.name || row.filename || "image"}
            style={{ width: 64, height: 48, objectFit: "cover", borderRadius: 4 }}
          />
        ) : (
          <div style={{ width: 64, height: 48, background: "#f0f0f0", borderRadius: 4 }} />
        );
      },
    },
    {
      title: "名称",
      dataIndex: "name",
      render: (value: string, row) => (
        <Space direction="vertical" size={0}>
          <Text strong>{value || row.filename || "(未命名)"}</Text>
          <Text type="secondary" style={{ fontSize: 12 }}>
            {formatSize(row.size)} · {row.type || "-"}
          </Text>
        </Space>
      ),
    },
    {
      title: "相册",
      width: 180,
      render: (_, row) => {
        const albumObj = typeof row.album === "object" ? row.album : undefined;
        const name = albumObj?.name || (albumObj?._id ? albumIndex.get(albumObj._id) : undefined) || albumName(row.album);
        return <Text>{name}</Text>;
      },
    },
    { title: "上传者", width: 130, render: (_, row) => ownerName(row.user) },
    {
      title: "标签",
      width: 200,
      render: (_, row) =>
        (row.tags || []).length ? (
          <Space size={[4, 4]} wrap>
            {(row.tags || []).map((tag) => (
              <Tag key={tag}>{tag}</Tag>
            ))}
          </Space>
        ) : (
          "-"
        ),
    },
    {
      title: "状态",
      width: 100,
      render: (_, row) => (
        <Space direction="vertical" size={0}>
          <Tag color={row.isPublic ? "green" : "default"}>{row.isPublic ? "公开" : "私有"}</Tag>
          {row.status && row.status !== "approved" && <Tag color="orange">{row.status}</Tag>}
        </Space>
      ),
    },
    {
      title: "创建时间",
      width: 160,
      render: (_, row) => formatDateTime(row.createdAt || (typeof row.date === "string" ? row.date : null)),
    },
    {
      title: "操作",
      width: 140,
      render: (_, row) => (
        <Space>
          <Button size="small" icon={<EditOutlined />} onClick={() => openEdit(row)} />
          <Popconfirm title="删除这张图片？" onConfirm={() => void removeImage(row)}>
            <Button size="small" danger icon={<DeleteOutlined />} />
          </Popconfirm>
        </Space>
      ),
    },
  ];

  return (
    <Card
      title={
        <Space>
          <PictureOutlined />
          <span>STB 图片管理</span>
          <Text type="secondary" style={{ fontSize: 12 }}>
            共 {total} 张
          </Text>
        </Space>
      }
      extra={
        <Space>
          <Button icon={<DownloadOutlined />} onClick={() => void exportLinks()}>
            导出链接
          </Button>
          <Button icon={<ReloadOutlined />} onClick={() => void load(page)} loading={loading}>
            刷新
          </Button>
        </Space>
      }
    >
      <Space direction="vertical" size={12} style={{ width: "100%" }}>
        <Space wrap>
          <Input.Search
            allowClear
            placeholder="搜索名称 / 文件名 / MD5"
            style={{ width: 240 }}
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            onSearch={() => void load(1)}
          />
          <Select
            allowClear
            placeholder="相册"
            style={{ width: 200 }}
            value={albumId}
            options={[
              { label: "未加入相册", value: "standalone" },
              ...facets.albums.map((album) => ({ label: album.name, value: album._id })),
            ]}
            onChange={(value) => setAlbumId(value)}
          />
          <Select
            allowClear
            placeholder="存储类型"
            style={{ width: 140 }}
            value={typeFilter}
            options={facets.types.map((type) => ({ label: type, value: type }))}
            onChange={(value) => setTypeFilter(value)}
          />
          <Select
            mode="multiple"
            allowClear
            placeholder="标签"
            style={{ minWidth: 200 }}
            value={tagFilter}
            options={facets.tags.map((tag) => ({ label: tag, value: tag }))}
            onChange={(value) => setTagFilter(value)}
          />
          <Select
            style={{ width: 120 }}
            value={mediaType}
            options={[
              { label: "全部", value: "all" },
              { label: "图片", value: "image" },
              { label: "视频", value: "video" },
            ]}
            onChange={(value) => setMediaType(value)}
          />
        </Space>

        <Space wrap>
          <Text type="secondary">已选 {selectedIds.length} 张</Text>
          <Select
            placeholder="移动到相册"
            style={{ width: 200 }}
            value={undefined}
            options={facets.albums.map((album) => ({ label: album.name, value: album._id }))}
            onChange={(value) => void batch("move", { targetAlbumId: value })}
          />
          <Button onClick={() => void batch("remove-album")}>移出相册</Button>
          <Button onClick={() => void batch("public")}>设为公开</Button>
          <Button onClick={() => void batch("private")}>设为私有</Button>
          <Popconfirm title="删除所选图片？" onConfirm={() => void batch("delete")}>
            <Button danger>批量删除</Button>
          </Popconfirm>
        </Space>

        <Table<StbImageRow>
          rowKey="_id"
          size="small"
          loading={loading}
          columns={columns}
          dataSource={rows}
          rowSelection={{
            selectedRowKeys: selectedIds,
            onChange: (keys) => setSelectedIds(keys as string[]),
          }}
          pagination={{
            current: page,
            pageSize: PAGE_SIZE,
            total,
            showSizeChanger: false,
            onChange: (nextPage) => void load(nextPage),
          }}
          scroll={{ x: 1100 }}
        />
      </Space>

      <Modal
        open={Boolean(editing)}
        title="编辑图片信息"
        onCancel={() => setEditing(null)}
        onOk={() => void submitEdit()}
        okText="保存"
      >
        {editing && (
          <Space direction="vertical" size={12} style={{ width: "100%" }}>
            <Descriptions size="small" column={1}>
              <Descriptions.Item label="名称">{editing.name || editing.filename || "-"}</Descriptions.Item>
              <Descriptions.Item label="相册">{albumName(editing.album)}</Descriptions.Item>
              <Descriptions.Item label="大小">{formatSize(editing.size)}</Descriptions.Item>
            </Descriptions>
            <div>
              <Text type="secondary">备注</Text>
              <Input.TextArea
                rows={3}
                value={editRemarks}
                onChange={(event) => setEditRemarks(event.target.value)}
                placeholder="图片备注"
              />
            </div>
            <div>
              <Text type="secondary">标签（英文逗号分隔）</Text>
              <Input
                value={editTags}
                onChange={(event) => setEditTags(event.target.value)}
                placeholder="风景, 人像"
              />
            </div>
          </Space>
        )}
      </Modal>
    </Card>
  );
}
