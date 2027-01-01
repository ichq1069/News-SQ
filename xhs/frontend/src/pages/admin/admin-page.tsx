import { useCallback, useEffect, useMemo, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import {
  Alert,
  Avatar,
  Button,
  Card,
  Col,
  Descriptions,
  Drawer,
  Empty,
  Input,
  message,
  Popconfirm,
  Row,
  Segmented,
  Select,
  Space,
  Spin,
  Statistic,
  Table,
  Tag,
  Typography,
} from "antd";
import type { ColumnsType } from "antd/es/table";
import {
  CheckOutlined,
  CheckSquareOutlined,
  DeleteOutlined,
  EyeInvisibleOutlined,
  ReloadOutlined,
  SearchOutlined,
  TeamOutlined,
} from "@ant-design/icons";

import { useAuth } from "../../hooks/use-auth";
import { StbAlbumsPage } from "./stb-albums-page";
import { StbFusionPage } from "./stb-fusion-page";
import { IntermediatePage } from "./intermediate-page";
import { RandomImagePage } from "./random-image-page";
import { OpenApiPage } from "./openapi-page";
import { ThumbSettingsPanel } from "./thumb-settings-panel";
import { StbStoragePage } from "../stb/stb-storage-page";
import {
  deleteAdminAsset,
  adminBatchTidyAssets,
  exportAdminAppLogs,
  fetchAdminAssets,
  fetchAdminAppLogs,
  fetchAdminNoteDetail,
  fetchAdminNotes,
  fetchAdminOverview,
  fetchAdminUserDetail,
  fetchAdminUsers,
  uploadAdminAppLogs,
  updateAdminUserRole,
} from "../../lib/api";
import type { AppLogRecord } from "../../lib/api";
import { formatDateTime } from "../../lib/datetime";
import { thumbMediaUrl, thumbWidth } from "../../lib/media";
import type {
  AdminAsset,
  AdminNote,
  AdminNoteDetail,
  AdminOverview,
  AdminUserSummary,
} from "../../types";

const { Text, Paragraph } = Typography;

const PLATFORM_LABELS: Record<string, string> = {
  xhs: "小红书",
  douyin: "抖音",
  weibo: "微博",
  ins: "Instagram",
  x: "X",
};

const platformLabel = (platform: string) => PLATFORM_LABELS[platform] ?? (platform || "未知");

const platformOptions = [
  { value: "", label: "全部平台" },
  { value: "xhs", label: "小红书" },
  { value: "douyin", label: "抖音" },
  { value: "weibo", label: "微博" },
  { value: "ins", label: "Instagram" },
  { value: "x", label: "X" },
];

const formatTime = (value: string | null) => (value ? formatDateTime(value) : "-");

export function AdminPage() {
  const auth = useAuth();
  const isAdmin = (auth.user?.role ?? "user") === "admin";
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();

  const handleImpersonate = async (record: AdminUserSummary) => {
    if (record.role === "admin" && record.id === auth.user?.id) {
      message.info("不能切换进入自己");
      return;
    }
    try {
      await auth.enterImpersonation(record.id);
      message.success(`已切换进入 ${record.username}`);
      navigate("/platforms/xhs/library");
    } catch (error) {
      const detail = (error as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      message.error(typeof detail === "string" ? detail : "切换进入失败");
    }
  };

  const rawTab = searchParams.get("tab") || "overview";
  const tab = ["overview", "users", "notes", "assets", "albums", "fusion", "intermediate", "random-image", "openapi", "logs", "settings"].includes(rawTab) ? rawTab : "overview";
  useEffect(() => {
    if (rawTab === "notices") navigate("/wechat/mini-notices", { replace: true });
    if (rawTab === "app-manage") navigate("/app/manage", { replace: true });
    if (rawTab === "app-stats") navigate("/app/stats", { replace: true });
  }, [navigate, rawTab]);
  const windowOptions = [
    { value: "recent_1m", label: "最近 1 分钟" },
    { value: "recent_5m", label: "最近 5 分钟" },
    { value: "recent_1h", label: "最近 1 小时" },
    { value: "recent_1d", label: "最近 1 天" },
    { value: "recent_3d", label: "最近 3 天" },
  ];
  const categoryOptions = [
    { value: "", label: "全部类别" },
    { value: "operation", label: "操作日志" },
    { value: "runtime", label: "运行日志" },
    { value: "crash", label: "崩溃日志" },
  ];
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [overview, setOverview] = useState<AdminOverview | null>(null);

  const [users, setUsers] = useState<AdminUserSummary[]>([]);
  const [userTotal, setUserTotal] = useState(0);
  const [userPage, setUserPage] = useState(1);
  const [userQuery, setUserQuery] = useState("");
  const [userDetail, setUserDetail] = useState<AdminUserSummary | null>(null);

  const [notes, setNotes] = useState<AdminNote[]>([]);
  const [noteTotal, setNoteTotal] = useState(0);
  const [notePage, setNotePage] = useState(1);
  const [noteQuery, setNoteQuery] = useState("");
  const [notePlatform, setNotePlatform] = useState("");
  const [noteUserId, setNoteUserId] = useState<number | undefined>(undefined);
  const [noteOwners, setNoteOwners] = useState<AdminUserSummary[]>([]);
  const [noteDetail, setNoteDetail] = useState<AdminNoteDetail | null>(null);

  const [assets, setAssets] = useState<AdminAsset[]>([]);
  const [assetTotal, setAssetTotal] = useState(0);
  const [assetPage, setAssetPage] = useState(1);
  const [assetPlatform, setAssetPlatform] = useState("");
  const [assetType, setAssetType] = useState<"" | "image" | "video">("");
  const [assetTidyMode, setAssetTidyMode] = useState(false);
  const [assetExcludeTidied, setAssetExcludeTidied] = useState(false);
  const [assetSelectedIds, setAssetSelectedIds] = useState<Set<number>>(new Set());
  const [assetTidyLoading, setAssetTidyLoading] = useState(false);

  const [logWindow, setLogWindow] = useState("recent_1m");
  const [logCategory, setLogCategory] = useState("");
  const [logs, setLogs] = useState<AppLogRecord[]>([]);
  const [logsLoading, setLogsLoading] = useState(false);
  const [logsWindow, setLogsWindow] = useState<{ start: string; until: string } | null>(null);
  const [logTotal, setLogTotal] = useState(0);
  const [logPage, setLogPage] = useState(1);
  const logColumns: ColumnsType<AppLogRecord> = [
    { title: "ID", dataIndex: "id", width: 70 },
    {
      title: "APP",
      dataIndex: "app_id",
      width: 180,
      render: (value: string) => <Text ellipsis>{value || "-"}</Text>,
    },
    { title: "类别", dataIndex: "category", width: 100, render: (value: string) => <Tag>{value || "操作"}</Tag> },
    {
      title: "内容",
      dataIndex: "content",
      render: (value: string) => (
        <div>
          <Text ellipsis style={{ display: "block", maxWidth: 420 }} title={value}>
            {value || "-"}
          </Text>
        </div>
      ),
    },
    { title: "时间", dataIndex: "created_at", width: 190, render: (value: string) => (value ? formatTime(value) : "-") },
  ];

  const loadOverview = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setOverview(await fetchAdminOverview());
    } catch {
      setError("总览加载失败，请确认当前账号具备管理员权限。");
    } finally {
      setLoading(false);
    }
  }, []);

  const loadLogs = useCallback(async () => {
    setLogsLoading(true);
    setLogTotal(0);
    setLogs([]);
    setLogPage(1);
    try {
      const data = await fetchAdminAppLogs({ page: 1, page_size: 50, window: logWindow, category: logCategory });
      setLogs(data.items);
      setLogTotal(data.total);
      setLogsWindow(data.window ? { start: data.window.start, until: data.window.until } : null);
    } catch {
      setError("APP 日志加载失败。");
    } finally {
      setLogsLoading(false);
    }
  }, [logWindow, logCategory]);

  const loadUsers = useCallback(async () => {
    setLoading(true);
    try {
      const data = await fetchAdminUsers({ q: userQuery || undefined, page: userPage, page_size: 20 });
      setUsers(data.items);
      setUserTotal(data.total);
    } catch {
      setError("用户列表加载失败。");
    } finally {
      setLoading(false);
    }
  }, [userQuery, userPage]);

  const loadNotes = useCallback(async () => {
    setLoading(true);
    try {
      const data = await fetchAdminNotes({
        q: noteQuery || undefined,
        platform: notePlatform || undefined,
        user_id: noteUserId,
        page: notePage,
        page_size: 20,
      });
      setNotes(data.items);
      setNoteTotal(data.total);
    } catch {
      setError("笔记列表加载失败。");
    } finally {
      setLoading(false);
    }
  }, [noteQuery, notePlatform, noteUserId, notePage]);

  const loadAssets = useCallback(async () => {
    setLoading(true);
    try {
      const data = await fetchAdminAssets({
        platform: assetPlatform || undefined,
        asset_type: assetType || undefined,
        exclude_tidied: assetExcludeTidied || undefined,
        page: assetPage,
        page_size: 24,
      });
      setAssets(data.items);
      setAssetTotal(data.total);
    } catch {
      setError("素材列表加载失败。");
    } finally {
      setLoading(false);
    }
  }, [assetPlatform, assetType, assetExcludeTidied, assetPage]);

  useEffect(() => {
    if (!isAdmin || tab !== "notes" || noteOwners.length > 0) return;
    void fetchAdminUsers({ page: 1, page_size: 100 })
      .then((data) => setNoteOwners(data.items))
      .catch(() => setNoteOwners([]));
  }, [isAdmin, tab, noteOwners.length]);

  useEffect(() => {
    if (!isAdmin) return;
    if (tab === "overview") void loadOverview();
    if (tab === "users") void loadUsers();
    if (tab === "notes") void loadNotes();
    if (tab === "assets") void loadAssets();
    if (tab === "logs") void loadLogs();
  }, [isAdmin, tab, loadOverview, loadUsers, loadNotes, loadAssets, loadLogs]);

  const handleRoleChange = async (user: AdminUserSummary, role: "user" | "admin") => {
    try {
      await updateAdminUserRole(user.id, role);
      message.success(`已将 ${user.username} 设为${role === "admin" ? "管理员" : "普通用户"}`);
      void loadUsers();
    } catch {
      message.error("角色更新失败");
    }
  };

  const handleUserDetail = async (userId: number) => {
    try {
      setUserDetail(await fetchAdminUserDetail(userId));
    } catch {
      message.error("用户详情加载失败");
    }
  };

  const handleNoteDetail = async (noteId: number) => {
    try {
      setNoteDetail(await fetchAdminNoteDetail(noteId));
    } catch {
      message.error("笔记详情加载失败");
    }
  };

  const handleDeleteAsset = async (assetId: number) => {
    try {
      await deleteAdminAsset(assetId);
      message.success("素材已移入回收站");
      void loadAssets();
    } catch {
      message.error("删除失败");
    }
  };

  const handleBatchTidy = async () => {
    if (assetSelectedIds.size === 0) return;
    setAssetTidyLoading(true);
    try {
      const result = await adminBatchTidyAssets(Array.from(assetSelectedIds));
      message.success(`已标记 ${result.updated} 张为已整理`);
      setAssetSelectedIds(new Set());
      void loadAssets();
    } catch {
      message.error("批量整理失败");
    } finally {
      setAssetTidyLoading(false);
    }
  };

  const handleBatchDelete = async () => {
    if (assetSelectedIds.size === 0) return;
    setAssetTidyLoading(true);
    try {
      for (const id of assetSelectedIds) {
        await deleteAdminAsset(id);
      }
      message.success(`已删除 ${assetSelectedIds.size} 张素材`);
      setAssetSelectedIds(new Set());
      void loadAssets();
    } catch {
      message.error("批量删除失败");
    } finally {
      setAssetTidyLoading(false);
    }
  };

  const userColumns: ColumnsType<AdminUserSummary> = useMemo(
    () => [
      { title: "ID", dataIndex: "id", width: 70 },
      { title: "用户名", dataIndex: "username" },
      {
        title: "角色",
        dataIndex: "role",
        width: 120,
        render: (role: string) => <Tag color={role === "admin" ? "gold" : "default"}>{role === "admin" ? "管理员" : "用户"}</Tag>,
      },
      { title: "笔记", dataIndex: "note_count", width: 90 },
      { title: "素材", dataIndex: "asset_count", width: 90 },
      { title: "账号", dataIndex: "account_count", width: 90 },
      { title: "注册时间", dataIndex: "created_at", width: 190, render: formatTime },
      {
        title: "操作",
        key: "actions",
        width: 280,
        render: (_, record) => (
          <Space>
            <Button size="small" onClick={() => void handleUserDetail(record.id)}>
              详情
            </Button>
            <Button size="small" type="primary" ghost onClick={() => void handleImpersonate(record)}>
              切换进入
            </Button>
            <Select
              size="small"
              value={record.role === "admin" ? "admin" : "user"}
              style={{ width: 100 }}
              options={[
                { value: "user", label: "用户" },
                { value: "admin", label: "管理员" },
              ]}
              onChange={(value) => void handleRoleChange(record, value as "user" | "admin")}
            />
          </Space>
        ),
      },
    ],
    // eslint-disable-next-line react-hooks/exhaustive-deps
    []
  );

  const noteColumns: ColumnsType<AdminNote> = [
    { title: "ID", dataIndex: "id", width: 70 },
    { title: "归属用户", dataIndex: "username", width: 120 },
    { title: "平台", dataIndex: "platform", width: 110, render: platformLabel },
    { title: "标题", dataIndex: "title", ellipsis: true },
    { title: "作者", dataIndex: "author_name", width: 140, ellipsis: true },
    { title: "素材", dataIndex: "asset_count", width: 80 },
    {
      title: "云存",
      dataIndex: "cloud_marked",
      width: 80,
      render: (value: boolean) => (value ? <Tag color="green">已存</Tag> : <Tag>未存</Tag>),
    },
    { title: "采集时间", dataIndex: "created_at", width: 190, render: formatTime },
    {
      title: "操作",
      key: "actions",
      width: 90,
      render: (_, record) => (
        <Button size="small" onClick={() => void handleNoteDetail(record.id)}>
          详情
        </Button>
      ),
    },
  ];

  if (!isAdmin) {
    return (
      <Alert
        type="warning"
        showIcon
        message="无访问权限"
        description="总管理后台仅向管理员开放，请使用管理员账号登录。"
      />
    );
  }

  const overviewTab = (
    <Spin spinning={loading}>
      <Space direction="vertical" size={16} style={{ width: "100%" }}>
        <Row gutter={16}>
          <Col xs={12} md={6}>
            <Card>
              <Statistic title="用户" value={overview?.users ?? 0} prefix={<TeamOutlined />} />
            </Card>
          </Col>
          <Col xs={12} md={6}>
            <Card>
              <Statistic title="笔记" value={overview?.notes ?? 0} />
            </Card>
          </Col>
          <Col xs={12} md={6}>
            <Card>
              <Statistic title="素材" value={overview?.assets ?? 0} />
            </Card>
          </Col>
          <Col xs={12} md={6}>
            <Card>
              <Statistic title="社交账号" value={overview?.accounts ?? 0} />
            </Card>
          </Col>
        </Row>
        <Card title="各平台笔记分布" size="small">
          {overview?.platform_notes?.length ? (
            <Space wrap>
              {overview.platform_notes.map((item) => (
                <Tag key={item.platform} color="blue">
                  {platformLabel(item.platform)} · {item.count}
                </Tag>
              ))}
            </Space>
          ) : (
            <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无数据" />
          )}
        </Card>
        <Card title="最新用户" size="small">
          <Table
            size="small"
            rowKey="id"
            pagination={false}
            dataSource={overview?.recent_users ?? []}
            columns={[
              { title: "ID", dataIndex: "id", width: 80 },
              { title: "用户名", dataIndex: "username" },
              {
                title: "角色",
                dataIndex: "role",
                width: 120,
                render: (role: string) => (role === "admin" ? <Tag color="gold">管理员</Tag> : <Tag>用户</Tag>),
              },
              { title: "注册时间", dataIndex: "created_at", width: 200, render: formatTime },
            ]}
          />
        </Card>
      </Space>
    </Spin>
  );

  const usersTab = (
    <Space direction="vertical" size={12} style={{ width: "100%" }}>
      <Space wrap>
        <Input
          allowClear
          prefix={<SearchOutlined />}
          placeholder="搜索用户名"
          style={{ width: 240 }}
          value={userQuery}
          onChange={(event) => {
            setUserQuery(event.target.value);
            setUserPage(1);
          }}
        />
        <Button icon={<ReloadOutlined />} onClick={() => void loadUsers()}>
          刷新
        </Button>
      </Space>
      <Table
        rowKey="id"
        size="small"
        loading={loading}
        dataSource={users}
        columns={userColumns}
        pagination={{
          current: userPage,
          pageSize: 20,
          total: userTotal,
          showTotal: (total) => `共 ${total} 人`,
          onChange: setUserPage,
        }}
      />
    </Space>
  );

  const notesTab = (
    <Space direction="vertical" size={12} style={{ width: "100%" }}>
      <Space wrap>
        <Input
          allowClear
          prefix={<SearchOutlined />}
          placeholder="搜索标题或作者"
          style={{ width: 240 }}
          value={noteQuery}
          onChange={(event) => {
            setNoteQuery(event.target.value);
            setNotePage(1);
          }}
        />
        <Select
          style={{ width: 140 }}
          value={notePlatform}
          options={platformOptions}
          onChange={(value) => {
            setNotePlatform(value);
            setNotePage(1);
          }}
        />
        <Select
          allowClear
          showSearch
          optionFilterProp="label"
          placeholder="归属用户"
          style={{ width: 180 }}
          value={noteUserId}
          options={noteOwners.map((user) => ({
            value: user.id,
            label: `${user.username} (#${user.id})`,
          }))}
          onChange={(value) => {
            setNoteUserId(value);
            setNotePage(1);
          }}
        />
        <Button icon={<ReloadOutlined />} onClick={() => void loadNotes()}>
          刷新
        </Button>
      </Space>
      <Table
        rowKey="id"
        size="small"
        loading={loading}
        dataSource={notes}
        columns={noteColumns}
        pagination={{
          current: notePage,
          pageSize: 20,
          total: noteTotal,
          showTotal: (total) => `共 ${total} 条`,
          onChange: setNotePage,
        }}
      />
    </Space>
  );

  const assetsTab = (
    <Space direction="vertical" size={12} style={{ width: "100%" }}>
      <Space wrap>
        <Select
          style={{ width: 140 }}
          value={assetPlatform}
          options={platformOptions}
          onChange={(value) => {
            setAssetPlatform(value);
            setAssetPage(1);
          }}
        />
        <Segmented
          value={assetType}
          options={[
            { value: "", label: "全部" },
            { value: "image", label: "图片" },
            { value: "video", label: "视频" },
          ]}
          onChange={(value) => {
            setAssetType(value as "" | "image" | "video");
            setAssetPage(1);
          }}
        />
        <Button
          type={assetTidyMode ? "primary" : "default"}
          icon={<CheckSquareOutlined />}
          onClick={() => {
            setAssetTidyMode(!assetTidyMode);
            setAssetSelectedIds(new Set());
          }}
        >
          {assetTidyMode ? "退出整理" : "批量整理"}
        </Button>
        {assetTidyMode && (
          <Button
            icon={<EyeInvisibleOutlined />}
            onClick={() => {
              setAssetExcludeTidied(!assetExcludeTidied);
              setAssetPage(1);
            }}
          >
            {assetExcludeTidied ? "显示已整理" : "隐藏已整理"}
          </Button>
        )}
        {assetTidyMode && assetSelectedIds.size > 0 && (
          <>
            <Button
              type="primary"
              icon={<CheckOutlined />}
              loading={assetTidyLoading}
              onClick={() => void handleBatchTidy()}
            >
              标记已整理 {assetSelectedIds.size}
            </Button>
            <Popconfirm
              title={`删除选中的 ${assetSelectedIds.size} 张素材？`}
              description="素材将移入回收站，可通过回收站恢复。"
              okText="删除"
              cancelText="取消"
              onConfirm={() => void handleBatchDelete()}
            >
              <Button danger icon={<DeleteOutlined />} loading={assetTidyLoading}>
                批量删除
              </Button>
            </Popconfirm>
          </>
        )}
        <Button icon={<ReloadOutlined />} onClick={() => void loadAssets()}>
          刷新
        </Button>
      </Space>
      {assetTidyMode && (
        <Text type="secondary" style={{ fontSize: 12 }}>
          整理模式：勾选图片后点击「标记已整理」，已整理的素材将不再出现在列表中。
        </Text>
      )}
      <Spin spinning={loading}>
        {assets.length ? (
          <Row gutter={[assetTidyMode ? 6 : 12, assetTidyMode ? 6 : 12]}>
            {assets.map((asset) => (
              <Col key={asset.id} xs={assetTidyMode ? 8 : 12} sm={assetTidyMode ? 6 : 8} md={assetTidyMode ? 4 : 6} lg={assetTidyMode ? 3 : 4}>
                <Card
                  size="small"
                  styles={{ body: { padding: assetTidyMode ? 4 : 8 } }}
                  cover={
                    asset.asset_type === "video" ? (
                      <video
                        src={asset.url}
                        controls
                        style={{ width: "100%", height: assetTidyMode ? 100 : 160, objectFit: "cover", background: "#000" }}
                      />
                    ) : (
                      <div
                        style={{ position: "relative", cursor: assetTidyMode ? "pointer" : "default" }}
                        onClick={() => {
                          if (!assetTidyMode) return;
                          setAssetSelectedIds((prev) => {
                            const next = new Set(prev);
                            if (next.has(asset.id)) next.delete(asset.id);
                            else next.add(asset.id);
                            return next;
                          });
                        }}
                      >
                        <img
                          src={thumbMediaUrl(asset.url, "", assetTidyMode ? thumbWidth("small") : thumbWidth("list"))}
                          alt={`asset-${asset.id}`}
                          style={{
                            width: "100%",
                            height: assetTidyMode ? 100 : 160,
                            objectFit: "cover",
                            border: assetTidyMode && assetSelectedIds.has(asset.id) ? "2px solid #52c41a" : "none",
                          }}
                        />
                        {assetTidyMode && assetSelectedIds.has(asset.id) && (
                          <div
                            style={{
                              position: "absolute",
                              top: 4,
                              right: 4,
                              width: 20,
                              height: 20,
                              borderRadius: 4,
                              background: "#52c41a",
                              color: "#fff",
                              display: "grid",
                              placeItems: "center",
                              fontSize: 12,
                            }}
                          >
                            ✓
                          </div>
                        )}
                        {asset.tidied && (
                          <Tag
                            color="green"
                            style={{ position: "absolute", top: 4, left: 4, fontSize: 10, lineHeight: "16px", padding: "0 4px" }}
                          >
                            已整理
                          </Tag>
                        )}
                      </div>
                    )
                  }
                  actions={
                    assetTidyMode
                      ? []
                      : [
                          <Popconfirm
                            key="delete"
                            title="删除该素材？"
                            description="素材将移入回收站，可通过回收站恢复。"
                            okText="删除"
                            cancelText="取消"
                            onConfirm={() => void handleDeleteAsset(asset.id)}
                          >
                            <DeleteOutlined />
                          </Popconfirm>,
                        ]
                  }
                >
                  {!assetTidyMode && (
                    <>
                      <Text ellipsis style={{ display: "block" }} title={asset.note_title}>
                        {asset.note_title || `笔记 #${asset.note_id}`}
                      </Text>
                      <Space size={4} wrap>
                        <Tag>{platformLabel(asset.platform)}</Tag>
                        <Text type="secondary" style={{ fontSize: 12 }}>
                          {asset.username}
                        </Text>
                      </Space>
                    </>
                  )}
                </Card>
              </Col>
            ))}
          </Row>
        ) : (
          <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无素材" />
        )}
      </Spin>
      <Space>
        <Button disabled={assetPage <= 1} onClick={() => setAssetPage((page) => Math.max(1, page - 1))}>
          上一页
        </Button>
        <Text type="secondary">
          第 {assetPage} 页 / 共 {assetTotal} 条
        </Text>
        <Button disabled={assetPage * 24 >= assetTotal} onClick={() => setAssetPage((page) => page + 1)}>
          下一页
        </Button>
      </Space>
    </Space>
  );

  const logsTab = (
    <Space direction="vertical" size={16} style={{ width: "100%" }}>
      <Row gutter={16}>
        <Col xs={24} md={12}>
          <Card size="small" title="筛选">
            <Space wrap>
              <Select
                style={{ width: 220 }}
                value={logWindow}
                options={windowOptions}
                onChange={(value) => {
                  setLogWindow(value);
                  void loadLogs();
                }}
              />
              <Select
                style={{ width: 160 }}
                value={logCategory}
                options={categoryOptions}
                onChange={(value) => {
                  setLogCategory(value);
                  void loadLogs();
                }}
              />
              <Button type="primary" size="small" onClick={() => void loadLogs()}>
                刷新
              </Button>
              <Button size="small" onClick={() => void exportAdminAppLogs({ window: logWindow, category: logCategory })}>
                导出
              </Button>
            </Space>
          </Card>
        </Col>
        <Col xs={24} md={12}>
          <Card size="small" title="APP 运行日志（含闪退）">
            <Spin spinning={logsLoading}>
              <Table
                rowKey="id"
                size="small"
                loading={logsLoading}
                dataSource={logs}
                columns={logColumns}
                pagination={{
                  current: logPage,
                  pageSize: 20,
                  total: logTotal,
                  showTotal: (total) => `共 ${total} 条`,
                  onChange: (current, pageSize) => {
                    setLogPage(current);
                    void fetchAdminAppLogs({ page: current, page_size: pageSize, window: logWindow, category: logCategory });
                  },
                }}
              />
            </Spin>
          </Card>
        </Col>
      </Row>
      {logsWindow && (
        <Text type="secondary" style={{ fontSize: 12 }}>
          采集窗口：{logWindow}；范围 {logsWindow.start} ~ {logsWindow.until}
        </Text>
      )}
    </Space>
  );

  return (
    <Space direction="vertical" size={16} style={{ width: "100%" }}>
      {error && <Alert type="error" showIcon message={error} closable onClose={() => setError(null)} />}
      {tab === "overview" && overviewTab}
      {tab === "users" && usersTab}
      {tab === "notes" && notesTab}
      {tab === "assets" && assetsTab}
      {tab === "albums" && <StbAlbumsPage />}
      {tab === "fusion" && <StbFusionPage />}
      {tab === "intermediate" && <IntermediatePage />}
      {tab === "random-image" && <RandomImagePage />}
      {tab === "openapi" && <OpenApiPage />}
      {tab === "storage" && <StbStoragePage />}
      {tab === "logs" && logsTab}
      {tab === "settings" && <ThumbSettingsPanel />}

      <Drawer width={560} open={Boolean(userDetail)} onClose={() => setUserDetail(null)} title="用户详情">
        {userDetail && (
          <Space direction="vertical" size={16} style={{ width: "100%" }}>
            <Descriptions column={1} size="small" bordered>
              <Descriptions.Item label="ID">{userDetail.id}</Descriptions.Item>
              <Descriptions.Item label="用户名">{userDetail.username}</Descriptions.Item>
              <Descriptions.Item label="角色">{userDetail.role === "admin" ? "管理员" : "用户"}</Descriptions.Item>
              <Descriptions.Item label="注册时间">{formatTime(userDetail.created_at)}</Descriptions.Item>
              <Descriptions.Item label="笔记 / 素材">
                {userDetail.note_count} / {userDetail.asset_count}
              </Descriptions.Item>
            </Descriptions>
            <Card size="small" title="社交账号">
              {userDetail.accounts?.length ? (
                <Space direction="vertical" style={{ width: "100%" }}>
                  {userDetail.accounts.map((account) => (
                    <Space key={account.id} align="start">
                      <Avatar src={account.avatar_url || undefined}>{account.nickname?.[0] ?? "?"}</Avatar>
                      <Space direction="vertical" size={0}>
                        <Space>
                          <Tag color="blue">{platformLabel(account.platform)}</Tag>
                          <Text>{account.nickname || account.external_user_id || `#${account.id}`}</Text>
                          <Tag color={account.status === "active" ? "green" : "default"}>{account.status}</Tag>
                        </Space>
                        {account.status_message && <Text type="secondary">{account.status_message}</Text>}
                      </Space>
                    </Space>
                  ))}
                </Space>
              ) : (
                <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无社交账号" />
              )}
            </Card>
          </Space>
        )}
      </Drawer>

      <Drawer width={720} open={Boolean(noteDetail)} onClose={() => setNoteDetail(null)} title="笔记详情">
        {noteDetail && (
          <Space direction="vertical" size={16} style={{ width: "100%" }}>
            <Descriptions column={2} size="small" bordered>
              <Descriptions.Item label="ID">{noteDetail.id}</Descriptions.Item>
              <Descriptions.Item label="归属用户">{noteDetail.username}</Descriptions.Item>
              <Descriptions.Item label="平台">{platformLabel(noteDetail.platform)}</Descriptions.Item>
              <Descriptions.Item label="作者">{noteDetail.author_name || "-"}</Descriptions.Item>
              <Descriptions.Item label="笔记 ID" span={2}>
                {noteDetail.note_id}
              </Descriptions.Item>
              <Descriptions.Item label="标题" span={2}>
                {noteDetail.title || "-"}
              </Descriptions.Item>
              <Descriptions.Item label="采集时间" span={2}>
                {formatTime(noteDetail.created_at)}
              </Descriptions.Item>
            </Descriptions>
            {noteDetail.content && (
              <Card size="small" title="正文">
                <Paragraph style={{ whiteSpace: "pre-wrap", marginBottom: 0 }}>{noteDetail.content}</Paragraph>
              </Card>
            )}
            <Card size="small" title={`素材（${noteDetail.assets.length}）`}>
              {noteDetail.assets.length ? (
                <Row gutter={[8, 8]}>
                  {noteDetail.assets.map((asset) => (
                    <Col key={asset.id} xs={12} sm={8}>
                      {asset.asset_type === "video" ? (
                        <video
                          src={asset.url}
                          controls
                          style={{ width: "100%", height: 120, objectFit: "cover", background: "#000" }}
                        />
                      ) : (
                        <img
                          src={thumbMediaUrl(asset.url, "", thumbWidth("select"))}
                          alt={`note-asset-${asset.id}`}
                          style={{ width: "100%", height: 120, objectFit: "cover" }}
                        />
                      )}
                    </Col>
                  ))}
                </Row>
              ) : (
                <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无素材" />
              )}
            </Card>
          </Space>
        )}
      </Drawer>
    </Space>
  );
}
