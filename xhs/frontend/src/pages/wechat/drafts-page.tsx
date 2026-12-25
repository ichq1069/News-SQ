import { AutoComplete, Button, Card, Checkbox, Col, DatePicker, Empty, Form, Input, InputNumber, Modal, Row, Select, Space, Spin, Switch, Table, Tabs, Tag, Typography, message } from "antd";
import { DeleteOutlined, EditOutlined, PlusOutlined, ReloadOutlined, SendOutlined, SettingOutlined, SyncOutlined } from "@ant-design/icons";
import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import dayjs from "dayjs";

import {
  adoptWechatDraft,
  createWechatDraft,
  createWechatDraftAutoFromAlbums,
  createWechatDraftFromNotes,
  deleteWechatDraft,
  fetchSavedNotes,
  fetchWechatAccounts,
  fetchWechatDraft,
  fetchWechatDraftConfig,
  fetchWechatDrafts,
  suggestWechatDraftConfig,
  syncWechatDraftStatus,
  updateWechatDraftConfig,
} from "../../lib/api";
import type { WechatDraftAiSuggest } from "../../lib/api";
import { WechatDraftPool } from "../../components/wechat/draft-pool";
import { WechatDraftSchedulePanel } from "../../components/wechat/draft-schedule";
import { WechatDraftUsed } from "../../components/wechat/draft-used";
import { formatDateTime } from "../../lib/datetime";
import type { SavedNote, WechatAccount, WechatDraft, WechatDraftConfig } from "../../types";

const { Text, Title } = Typography;

const KEYWORD_PRESETS = ["男生壁纸", "型男壁纸", "高清壁纸", "锁屏壁纸", "氛围感壁纸", "体育生壁纸", "肌肉壁纸", "白袜男生", "雄性荷尔蒙"];
const TAG_PRESETS = ["男生壁纸", "型男", "体育生", "荷尔蒙", "雄性", "雄性激素", "白袜", "肌肉", "胸肌", "运动", "野性", "帅哥", "诱惑", "锁屏壁纸", "高清壁纸", "氛围感", "手机壁纸", "电脑壁纸"];
const DIGEST_TEMPLATES = [
  "每日精选{date}｜{title}，高清男生壁纸合集，适配手机与电脑，喜欢欢迎关注收藏。",
  "今日份{title}，一组氛围感男生壁纸分享，喜欢自取。",
];

type FromNotesForm = {
  account_id: number;
  article_type: "news" | "newspic" | "single_multi";
  limit: number;
  business_day?: dayjs.Dayjs;
};

const todayDayjs = () => dayjs();

type CreateForm = {
  account_id: number;
  article_type: "news" | "newspic" | "single_multi";
  title: string;
  business_day?: dayjs.Dayjs;
};

const TYPE_LABELS: Record<string, string> = {
  news: "文章模式",
  newspic: "图集模式",
  single_multi: "单（多图）模式",
};

const platformLabels: Record<string, string> = {
  xhs: "小红书",
  douyin: "抖音",
  weibo: "微博",
  ins: "Instagram",
  x: "X",
};

const LAYOUT_LABELS: Record<string, string> = {
  single: "单图",
  grid: "宫格图",
  sliding: "滑动图",
  concatenated: "连体图",
  big_multi: "大多图",
  newspic: "文章（一大图+多小图）",
  single_multi: "单（多图）",
};

const statusColor: Record<string, string> = {
  local: "default",
  submitted: "blue",
  published: "green",
  failed: "red",
};

export function WechatDraftsPage() {
  const navigate = useNavigate();
  const [items, setItems] = useState<WechatDraft[]>([]);
  const [accounts, setAccounts] = useState<WechatAccount[]>([]);
  const [keyword, setKeyword] = useState("");
  const [loading, setLoading] = useState(false);
  const [open, setOpen] = useState(false);
  const [form] = Form.useForm<FromNotesForm>();
  const [createOpen, setCreateOpen] = useState(false);
  const [createForm] = Form.useForm<CreateForm>();
  const [notes, setNotes] = useState<SavedNote[]>([]);
  const [notesLoading, setNotesLoading] = useState(false);
  const [noteQuery, setNoteQuery] = useState("");
  const [notePlatform, setNotePlatform] = useState("");
  const [selectedNoteIds, setSelectedNoteIds] = useState<number[]>([]);
  const [selectedAssetIds, setSelectedAssetIds] = useState<number[]>([]);
  const [autoGenerating, setAutoGenerating] = useState(false);
  const [accountFilter, setAccountFilter] = useState<number>();
  const [syncing, setSyncing] = useState(false);
  const [cfgOpen, setCfgOpen] = useState(false);
  const [cfgSaving, setCfgSaving] = useState(false);
  const [cfgAccountId, setCfgAccountId] = useState<number>();
  const [cfg, setCfg] = useState<WechatDraftConfig | null>(null);
  const [copyrightEnabled, setCopyrightEnabled] = useState(true);
  const [copyrightIds, setCopyrightIds] = useState<number[]>([]);
  const [copyrightTexts, setCopyrightTexts] = useState<
    { id: number; text: string; enabled?: boolean; mode?: "image" | "text" }[]
  >([]);
  const [newCopyright, setNewCopyright] = useState("");
  const [editingCopyrightId, setEditingCopyrightId] = useState<number | null>(null);
  const [editingCopyrightText, setEditingCopyrightText] = useState("");
  const [defaultAuthor, setDefaultAuthor] = useState("");
  const [defaultDigest, setDefaultDigest] = useState("");
  const [titleKeyword, setTitleKeyword] = useState("");
  const [selectedTags, setSelectedTags] = useState<string[]>([]);
  const [aiDigestEnabled, setAiDigestEnabled] = useState(true);
  const [imageCaptionEnabled, setImageCaptionEnabled] = useState(false);
  const [aiSuggestions, setAiSuggestions] = useState<WechatDraftAiSuggest | null>(null);
  const [aiLoading, setAiLoading] = useState(false);
  const [aiError, setAiError] = useState("");
  const aiCacheRef = useRef<Record<number, WechatDraftAiSuggest>>({});
  const [mockupEnabled, setMockupEnabled] = useState(true);
  const [mockupMode, setMockupMode] = useState("lock");
  const [deleteLocal, setDeleteLocal] = useState(true);
  const articleType = Form.useWatch("article_type", form) ?? "news";

  const loadAiSuggestions = async (
    accountId?: number,
    keyword?: string,
    tags?: string[],
    force = false
  ) => {
    const targetId = accountId ?? cfgAccountId;
    if (!targetId) return;
    if (!force && aiCacheRef.current[targetId]) {
      setAiSuggestions(aiCacheRef.current[targetId]);
      setAiError("");
      return;
    }
    setAiLoading(true);
    setAiError("");
    try {
      const data = await suggestWechatDraftConfig(targetId, {
        title_keyword: keyword ?? titleKeyword,
        tags: tags ?? selectedTags,
      });
      const normalized: WechatDraftAiSuggest = {
        digests: Array.isArray(data.digests) ? data.digests : [],
        title_keywords: Array.isArray(data.title_keywords) ? data.title_keywords : [],
        tags: Array.isArray(data.tags) ? data.tags : [],
        sample_images: data.sample_images || 0,
      };
      aiCacheRef.current[targetId] = normalized;
      setAiSuggestions(normalized);
    } catch {
      delete aiCacheRef.current[targetId];
      setAiSuggestions(null);
      setAiError("AI 生成失败，请确认已配置默认文本模型，或直接点击下方预设选项。");
    } finally {
      setAiLoading(false);
    }
  };

  const toggleTag = (tag: string) => {
    setSelectedTags((prev) => {
      if (prev.includes(tag)) return prev.filter((item) => item !== tag);
      if (prev.length >= 10) {
        message.warning("最多选择 10 个标签");
        return prev;
      }
      return [...prev, tag];
    });
  };

  const openCfg = async (accountIdOverride?: number) => {
    const accountId =
      accountIdOverride ?? accountFilter ?? accounts.find((item) => item.enabled)?.id;
    if (!accountId) {
      message.warning("请先选择公众号");
      return;
    }
    setCfgAccountId(accountId);
    setCfgOpen(true);
    try {
      const data = await fetchWechatDraftConfig(accountId);
      setCfg(data);
      const strategy = data.strategy || {};
      setCopyrightEnabled(strategy.copyright_enabled !== false);
      const loadedTexts = Array.isArray(strategy.copyright_texts)
        ? strategy.copyright_texts.map((item) => ({
            ...item,
            mode: item.mode === "text" ? ("text" as const) : ("image" as const),
          }))
        : [];
      setCopyrightTexts(loadedTexts);
      setCopyrightIds(
        Array.isArray(strategy.copyright_ids)
          ? strategy.copyright_ids
          : loadedTexts.filter((t) => t.enabled !== false).map((t) => t.id)
      );
      setMockupEnabled(strategy.mockup_enabled !== false);
      setMockupMode(strategy.mockup_mode || "lock");
      setDeleteLocal(strategy.delete_local_after_draft !== false);
      setDefaultAuthor(data.default_author || "");
      setDefaultDigest(data.default_digest || "");
      setTitleKeyword(strategy.title_keyword || "");
      const loadedTags = Array.isArray(strategy.tags)
        ? strategy.tags
            .map((tag) => String(tag || "").trim().replace(/^#/, ""))
            .filter((tag) => tag)
            .slice(0, 10)
        : [];
      setSelectedTags(loadedTags);
      setAiDigestEnabled(strategy.ai_digest_enabled !== false);
      setImageCaptionEnabled(strategy.image_caption_enabled === true);
      setEditingCopyrightId(null);
      setEditingCopyrightText("");
      setAiError("");
      const cached = aiCacheRef.current[accountId];
      if (cached) {
        setAiSuggestions(cached);
      } else {
        setAiSuggestions(null);
        void loadAiSuggestions(accountId, strategy.title_keyword || "", loadedTags);
      }
    } catch {
      message.error("加载草稿设置失败");
    }
  };

  const saveCfg = async () => {
    if (!cfgAccountId) return;
    setCfgSaving(true);
    try {
      const next = await updateWechatDraftConfig(cfgAccountId, {
        strategy: {
          ...(cfg?.strategy || {}),
          copyright_enabled: copyrightEnabled,
          copyright_ids: copyrightIds,
          copyright_texts: copyrightTexts,
          mockup_enabled: mockupEnabled,
          mockup_mode: mockupMode,
          delete_local_after_draft: deleteLocal,
          title_keyword: titleKeyword.trim(),
          tags: selectedTags,
          ai_digest_enabled: aiDigestEnabled,
          image_caption_enabled: imageCaptionEnabled,
        },
        default_author: defaultAuthor.trim(),
        default_digest: defaultDigest.trim(),
      });
      setCfg(next);
      message.success("草稿设置已保存");
      setCfgOpen(false);
    } catch {
      message.error("保存草稿设置失败");
    } finally {
      setCfgSaving(false);
    }
  };

  const addCopyright = () => {
    const text = newCopyright.trim();
    if (!text) return;
    if (copyrightTexts.some((item) => item.text === text)) {
      message.warning("该版权说明已存在");
      return;
    }
    const id = Math.max(0, ...copyrightTexts.map((item) => item.id)) + 1;
    const list = [...copyrightTexts, { id, text, enabled: true, mode: "image" as const }];
    setCopyrightTexts(list);
    setCopyrightIds((prev) => [...prev, id]);
    setNewCopyright("");
  };

  const toggleCopyrightId = (id: number, checked: boolean) => {
    setCopyrightIds((prev) =>
      checked ? Array.from(new Set([...prev, id])) : prev.filter((item) => item !== id)
    );
  };

  const updateCopyrightMode = (id: number, mode: "image" | "text") => {
    setCopyrightTexts((prev) => prev.map((item) => (item.id === id ? { ...item, mode } : item)));
  };

  const startCopyrightEdit = (item: { id: number; text: string }) => {
    setEditingCopyrightId(item.id);
    setEditingCopyrightText(item.text);
  };

  const cancelCopyrightEdit = () => {
    setEditingCopyrightId(null);
    setEditingCopyrightText("");
  };

  const saveCopyrightEdit = (id: number) => {
    const text = editingCopyrightText.trim();
    if (!text) {
      message.warning("版权说明文案不能为空");
      return;
    }
    if (copyrightTexts.some((item) => item.id !== id && item.text === text)) {
      message.warning("该版权说明已存在");
      return;
    }
    setCopyrightTexts((prev) => prev.map((item) => (item.id === id ? { ...item, text } : item)));
    cancelCopyrightEdit();
  };

  const removeCopyright = (id: number) => {
    setCopyrightTexts((prev) => prev.filter((item) => item.id !== id));
    setCopyrightIds((prev) => prev.filter((item) => item !== id));
    if (editingCopyrightId === id) cancelCopyrightEdit();
  };

  const load = async () => {
    setLoading(true);
    try {
      const data = await fetchWechatDrafts({ keyword, account_id: accountFilter, page_size: 50 });
      setItems(data.items);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void fetchWechatAccounts().then((data) => setAccounts(data.items));
  }, []);

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [accountFilter]);

  const loadLibraryNotes = async (query = noteQuery, platform = notePlatform) => {
    setNotesLoading(true);
    try {
      const data = await fetchSavedNotes({ platform, q: query, page_size: 60 });
      setNotes(data.items);
    } finally {
      setNotesLoading(false);
    }
  };

  const openCreate = () => {
    createForm.setFieldsValue({
      account_id: accountFilter ?? accounts.find((item) => item.enabled)?.id,
      article_type: "news",
      title: "",
      business_day: todayDayjs(),
    });
    setCreateOpen(true);
  };

  const handleCreate = async () => {
    const values = await createForm.validateFields();
    const title = values.title?.trim() || "未命名草稿";
    const article = values.article_type === "news"
      ? {
          title,
          content_html: "",
          thumb_media_id: "",
          blocks: [
            { id: "block_text_1", type: "text", text: "" },
            { id: "block_grid_1", type: "grid", images: [], columns: 3 },
          ],
        }
      : { title, content_html: "", image_media_ids: [], image_urls: [] };
    const draft = await createWechatDraft({
      account_id: values.account_id,
      article_type: values.article_type,
      articles: [article],
      submit: false,
      business_day: values.business_day ? values.business_day.format("YYYY-MM-DD") : "",
    });
    message.success("草稿已创建");
    setCreateOpen(false);
    navigate(`/wechat/drafts/${draft.id}`);
  };

  const openFromNotes = () => {
    setSelectedNoteIds([]);
    setNoteQuery("");
    setNotePlatform("");
    form.setFieldsValue({
      account_id: accountFilter ?? accounts.find((item) => item.enabled)?.id,
      article_type: "news",
      limit: 8,
      business_day: todayDayjs(),
    });
    setOpen(true);
    void loadLibraryNotes("", "");
  };

  const toggleNote = (noteId: number) => {
    setSelectedNoteIds((current) =>
      current.includes(noteId) ? current.filter((id) => id !== noteId) : [...current, noteId]
    );
  };

  const toggleAsset = (assetId: number) => {
    setSelectedAssetIds((current) =>
      current.includes(assetId) ? current.filter((id) => id !== assetId) : [...current, assetId]
    );
  };

  const handleFromNotes = async () => {
    const values = await form.validateFields();
    const imageMode = values.article_type !== "news";
    if (imageMode && !selectedAssetIds.length) {
      message.error("请选择至少一张图片");
      return;
    }
    if (!imageMode && !selectedNoteIds.length) {
      message.error("请选择至少一篇内容");
      return;
    }
    try {
      const result = await createWechatDraftFromNotes({
        account_id: values.account_id,
        note_ids: imageMode ? undefined : selectedNoteIds,
        asset_ids: imageMode ? selectedAssetIds : undefined,
        article_type: values.article_type,
        limit: values.limit,
        business_day: values.business_day ? values.business_day.format("YYYY-MM-DD") : "",
      });
      if ((result as any).status === "generating") {
        message.loading("正在后台生成草稿，请稍候...", 0);
        const draftId = (result as any).id;
        pollForDraft(draftId, () => {
          message.destroy();
          message.success("草稿已生成");
          setOpen(false);
          setSelectedNoteIds([]);
          setSelectedAssetIds([]);
          navigate(`/wechat/drafts/${draftId}`);
        }, () => {
          message.destroy();
          message.error("草稿生成失败，请检查所选图片是否已下载");
        });
        return;
      }
      message.success("草稿已生成");
      setOpen(false);
      setSelectedNoteIds([]);
      setSelectedAssetIds([]);
      navigate(`/wechat/drafts/${result.id}`);
    } catch {
      message.error("生成草稿失败，请检查所选图片是否已下载");
    }
  };

  const resolveTargetAccount = () => {
    const enabled = accounts.filter((item) => item.enabled);
    if (accountFilter) {
      return enabled.find((item) => item.id === accountFilter);
    }
    return enabled.length === 1 ? enabled[0] : undefined;
  };

  const [autoBusinessDay, setAutoBusinessDay] = useState<dayjs.Dayjs | null>(() => todayDayjs());

  const handleAutoGenerate = async () => {
    const account = resolveTargetAccount();
    if (!account) {
      message.warning(accounts.some((item) => item.enabled) ? "请先在顶部选择公众号" : "请先启用一个公众号");
      return;
    }
    setAutoGenerating(true);
    try {
      const result = await createWechatDraftAutoFromAlbums({
        account_id: account.id,
        min_images: 8,
        max_images: 9,
        business_day: autoBusinessDay ? autoBusinessDay.format("YYYY-MM-DD") : "",
      });
      if ((result as any).status === "generating") {
        message.loading(`正在为「${account.name || account.app_id}」从已绑定相册随机取图生成草稿，请稍候...`, 0);
        const draftId = (result as any).id;
        pollForDraft(draftId, () => {
          message.destroy();
          message.success("草稿已生成");
          navigate(`/wechat/drafts/${draftId}`);
        }, () => {
          message.destroy();
          message.error("草稿生成失败，请检查相册是否有可用图片");
        });
        return;
      }
      message.success("草稿已生成");
      navigate(`/wechat/drafts/${result.id}`);
    } catch {
      message.error("自动生成草稿失败");
    } finally {
      setAutoGenerating(false);
    }
  };

  const handleAdopt = async (row: WechatDraft) => {
    await adoptWechatDraft(row.id, !row.is_adopted);
    message.success(row.is_adopted ? "已取消采用" : "已标记采用");
    await load();
  };

  const handleSync = async () => {
    const target = accountFilter ?? accounts.find((item) => item.enabled)?.id;
    if (!target) {
      message.error("请先选择公众号");
      return;
    }
    setSyncing(true);
    try {
      const result = await syncWechatDraftStatus(target);
      message.success(`同步完成：存在 ${result.exists}，缺失 ${result.missing}`);
      await load();
    } catch {
      message.error("同步失败，请检查公众号配置");
    } finally {
      setSyncing(false);
    }
  };

  const pollForDraft = (draftId: number, onSuccess: () => void, onError: () => void) => {
    let attempts = 0;
    const maxAttempts = 120;
    const interval = setInterval(async () => {
      attempts++;
      if (attempts > maxAttempts) {
        clearInterval(interval);
        onError();
        return;
      }
      try {
        const draft = await fetchWechatDraft(draftId);
        if (draft.status === "local" || draft.status === "submitted" || draft.status === "published") {
          clearInterval(interval);
          onSuccess();
        } else if (draft.status === "error") {
          clearInterval(interval);
          onError();
        }
      } catch {
        if (attempts > maxAttempts) {
          clearInterval(interval);
          onError();
        }
      }
    }, 2000);
  };

  return (
    <Card title={<Title level={4} style={{ margin: 0 }}>公众号草稿</Title>}>
      <Tabs
        items={[
          {
            key: "list",
            label: "草稿列表",
            children: (
              <Space direction="vertical" size={12} style={{ width: "100%" }}>
                <Row gutter={[12, 12]} align="middle">
                  <Col>
                    <Select
                      style={{ minWidth: 180 }}
                      placeholder="全部公众号"
                      allowClear
                      value={accountFilter}
                      onChange={setAccountFilter}
                      options={accounts.filter((item) => item.enabled).map((item) => ({ value: item.id, label: item.name || item.app_id }))}
                    />
                  </Col>
                  <Col>
                    <Input.Search placeholder="搜索标题" allowClear value={keyword} onChange={(event) => setKeyword(event.target.value)} onSearch={() => void load()} />
                  </Col>
                  <Col flex="auto" />
                  <Col>
                    <Space wrap>
                      <Button icon={<ReloadOutlined />} onClick={() => void load()}>刷新</Button>
                      <Button icon={<SettingOutlined />} onClick={() => void openCfg()}>草稿设置</Button>
                      <Button icon={<SyncOutlined />} loading={syncing} onClick={() => void handleSync()}>同步草稿箱</Button>
                      <Button icon={<SendOutlined />} onClick={() => navigate("/unified-publish")}>统发中心</Button>
                      <Button type="primary" icon={<PlusOutlined />} onClick={openCreate}>新建草稿</Button>
                      <Button icon={<PlusOutlined />} onClick={openFromNotes}>从内容库生成</Button>
                      <Space.Compact>
                        <DatePicker
                          value={autoBusinessDay}
                          onChange={(value) => setAutoBusinessDay(value)}
                          allowClear={false}
                          style={{ width: 130 }}
                        />
                        <Button loading={autoGenerating} onClick={() => void handleAutoGenerate()}>自动生成</Button>
                      </Space.Compact>
                    </Space>
                  </Col>
                </Row>
                <Table<WechatDraft>
        rowKey="id"
        loading={loading}
        dataSource={items}
        pagination={false}
        columns={[
          { title: "ID", dataIndex: "id", width: 70 },
          { title: "标题", dataIndex: "title", render: (value: string) => value || "未命名" },
          { title: "类型", dataIndex: "article_type", render: (value: string) => TYPE_LABELS[value] || value },
          {
            title: "布局",
            dataIndex: "layout",
            width: 100,
            render: (value: string) => (value ? LAYOUT_LABELS[value] || value : "-"),
          },
          { title: "篇数", dataIndex: "article_count", width: 70 },
          {
            title: "渠道码",
            dataIndex: "qr",
            width: 140,
            render: (qr?: WechatDraft["qr"]) =>
              qr && qr.count ? `扫码 ${qr.scan_count} / 解锁 ${qr.unlock_count}` : "-",
          },
          {
            title: "状态",
            dataIndex: "status",
            width: 100,
            render: (value: string) => <Tag color={statusColor[value] || "default"}>{value}</Tag>,
          },
          {
            title: "采用",
            dataIndex: "is_adopted",
            width: 90,
            render: (value: boolean) => (
              <Tag color={value ? "green" : "default"}>{value ? "已采用" : "未采用"}</Tag>
            ),
          },
          {
            title: "草稿箱",
            dataIndex: "sync_status",
            width: 90,
            render: (value: string) => {
              if (value === "exists") return <Tag color="blue">存在</Tag>;
              if (value === "missing") return <Tag color="red">已删除</Tag>;
              return <Tag>未同步</Tag>;
            },
          },
          {
            title: "错误",
            dataIndex: "wx_error_message",
            render: (value: string) => value || "-",
          },
          {
            title: "更新时间",
            dataIndex: "updated_at",
            render: (value?: string | null) => (value ? formatDateTime(value) : "-"),
          },
          {
            title: "操作",
            key: "actions",
            render: (_, row) => (
              <Space>
                <Button size="small" onClick={() => navigate(`/wechat/drafts/${row.id}`)}>编辑</Button>
                <Button
                  size="small"
                  icon={<SendOutlined />}
                  onClick={() =>
                    navigate("/unified-publish", {
                      state: {
                        source_type: "wechat_draft",
                        source_id: String(row.id),
                        title: row.title || "",
                      },
                    })
                  }
                >
                  同步发布
                </Button>
                <Button size="small" onClick={() => void handleAdopt(row)}>
                  {row.is_adopted ? "取消采用" : "采用"}
                </Button>
                {row.published_url ? (
                  <Button size="small" href={row.published_url} target="_blank">查看</Button>
                ) : null}
                <Button
                  size="small"
                  danger
                  onClick={() =>
                    Modal.confirm({
                      title: "删除草稿",
                      content: "将同时删除微信后台草稿，确认继续？",
                      onOk: async () => {
                        await deleteWechatDraft(row.id);
                        message.success("已删除");
                        await load();
                      },
                    })
                  }
                >
                  删除
                </Button>
              </Space>
            ),
          },
        ]}
        />
              </Space>
            ),
          },
          { key: "pool", label: "素材生成", children: <WechatDraftPool onCreated={load} /> },
          {
            key: "schedule",
            label: "定时任务",
            children: <WechatDraftSchedulePanel onOpenSettings={(id) => void openCfg(id)} />,
          },
          { key: "used", label: "已入稿库", children: <WechatDraftUsed onChange={load} /> },
        ]}
      />
      <Modal
        title="草稿设置（作者 / 摘要 / 关键词 / 标签 / 版权）"
        open={cfgOpen}
        onOk={() => void saveCfg()}
        onCancel={() => setCfgOpen(false)}
        confirmLoading={cfgSaving}
        width={720}
        destroyOnClose
      >
        <Space direction="vertical" size={16} style={{ width: "100%" }}>
          <div>
            <Text strong>默认作者</Text>
            <AutoComplete
              value={defaultAuthor}
              onChange={(value) => setDefaultAuthor(String(value || "").slice(0, 16))}
              options={Array.from(
                new Set([...accounts.map((item) => item.name || item.app_id || ""), defaultAuthor].filter((v) => v))
              ).map((value) => ({ value }))}
              placeholder="点击选择账号名称作为作者，也可手动输入"
              style={{ marginTop: 6, width: "100%" }}
            />
            <Space wrap size={6} style={{ marginTop: 6 }}>
              <Text type="secondary" style={{ fontSize: 12 }}>点击选择：</Text>
              {accounts
                .filter((item) => item.enabled)
                .map((item) => (
                  <Tag
                    key={item.id}
                    color={defaultAuthor === (item.name || "") ? "blue" : "default"}
                    style={{ cursor: "pointer" }}
                    onClick={() => setDefaultAuthor(item.name || "")}
                  >
                    {item.name || item.app_id}
                  </Tag>
                ))}
            </Space>
          </div>
          <div>
            <Space style={{ width: "100%", justifyContent: "space-between" }}>
              <Text strong>默认摘要（仅关闭 AI 自动摘要时使用）</Text>
              <Space>
                <Tag
                  color={aiDigestEnabled ? "green" : "default"}
                  style={{ cursor: "pointer" }}
                  onClick={() => setAiDigestEnabled((value) => !value)}
                >
                  AI 自动摘要（每篇实时）：{aiDigestEnabled ? "已开启" : "已关闭"}
                </Tag>
                <Button
                  size="small"
                  loading={aiLoading}
                  onClick={() => void loadAiSuggestions(undefined, undefined, undefined, true)}
                >
                  AI 重新生成
                </Button>
              </Space>
            </Space>
            <Input.TextArea
              value={defaultDigest}
              onChange={(event) => setDefaultDigest(event.target.value)}
              maxLength={120}
              autoSize={{ minRows: 1, maxRows: 3 }}
              showCount
              disabled={aiDigestEnabled}
              placeholder="开启 AI 自动摘要时，每篇草稿生成时按当篇图片实时生成摘要；关闭后可在这里填写固定默认摘要（支持 {date}、{title}、{tags}）"
              style={{ marginTop: 6 }}
            />
            <div style={{ marginTop: 4 }}>
              <Text type="secondary" style={{ fontSize: 12 }}>
                {aiDigestEnabled
                  ? "开启后每篇草稿生成时都会按当篇图片、标题和标签实时调用 AI 生成独立摘要，不使用下面的固定默认摘要。"
                  : "关闭 AI 自动摘要后，草稿会使用下面填写的固定默认摘要（支持 {date}、{title}、{tags}）。"}
              </Text>
            </div>
            {aiError ? (
              <div style={{ marginTop: 4 }}>
                <Text type="warning" style={{ fontSize: 12 }}>{aiError}</Text>
              </div>
            ) : null}
            {!aiDigestEnabled && aiSuggestions?.digests?.length ? (
              <div style={{ marginTop: 8 }}>
                <Text type="secondary" style={{ fontSize: 12 }}>
                  AI 摘要候选（点击填入，参考图片 {aiSuggestions.sample_images || 0} 张）：
                </Text>
                <Space direction="vertical" size={6} style={{ width: "100%", marginTop: 6 }}>
                  {aiSuggestions.digests.map((digest) => (
                    <Button
                      key={digest}
                      size="small"
                      type={defaultDigest === digest ? "primary" : "default"}
                      style={{ width: "100%", height: "auto", whiteSpace: "normal", textAlign: "left", padding: "6px 8px" }}
                      onClick={() => setDefaultDigest(digest.slice(0, 120))}
                    >
                      {digest}
                    </Button>
                  ))}
                </Space>
              </div>
            ) : aiLoading ? (
              <div style={{ marginTop: 6 }}>
                <Text type="secondary" style={{ fontSize: 12 }}>正在根据相册最近图片生成候选…</Text>
              </div>
            ) : null}
            {!aiDigestEnabled ? (
              <Space wrap size={6} style={{ marginTop: 8 }}>
                <Text type="secondary" style={{ fontSize: 12 }}>预设模板：</Text>
                {DIGEST_TEMPLATES.map((tpl, index) => (
                  <Tag key={tpl} style={{ cursor: "pointer" }} onClick={() => setDefaultDigest(tpl)}>
                    模板{index + 1}
                  </Tag>
                ))}
              </Space>
            ) : null}
          </div>
          <div>
            <Text strong>标题关键词</Text>
            <Input
              value={titleKeyword}
              onChange={(event) => setTitleKeyword(event.target.value)}
              maxLength={16}
              showCount
              placeholder="点击下方候选项选择，也可手动微调"
              style={{ marginTop: 6 }}
            />
            <Space wrap size={6} style={{ marginTop: 6 }}>
              <Text type="secondary" style={{ fontSize: 12 }}>点击选择（再点取消）：</Text>
              {Array.from(new Set([...(aiSuggestions?.title_keywords || []), ...KEYWORD_PRESETS]))
                .slice(0, 12)
                .map((keyword) => (
                  <Tag
                    key={keyword}
                    color={titleKeyword === keyword ? "blue" : "default"}
                    style={{ cursor: "pointer" }}
                    onClick={() => setTitleKeyword(titleKeyword === keyword ? "" : keyword)}
                  >
                    {keyword}
                  </Tag>
                ))}
            </Space>
          </div>
          <div>
            <Space style={{ width: "100%", justifyContent: "space-between" }}>
              <Text strong>搜索标签</Text>
              <Text type="secondary" style={{ fontSize: 12 }}>已选 {selectedTags.length}/10</Text>
            </Space>
            <div>
              <Text type="secondary" style={{ fontSize: 12 }}>
                点击多选，用于 AI 摘要和标题关键词参考；默认摘要模板可用 {"{tags}"} 插入。标签仅作草稿文案参考，不会写入正文。
              </Text>
            </div>
            <Space wrap size={6} style={{ marginTop: 6 }}>
              {Array.from(new Set([...(aiSuggestions?.tags || []), ...TAG_PRESETS, ...selectedTags])).map((tag) => (
                <Tag
                  key={tag}
                  color={selectedTags.includes(tag) ? "blue" : "default"}
                  style={{ cursor: "pointer" }}
                  onClick={() => toggleTag(tag)}
                >
                  {tag}
                </Tag>
              ))}
            </Space>
          </div>
          <div>
            <Space>
              <Text strong>每图描述词</Text>
              <Switch checked={imageCaptionEnabled} onChange={setImageCaptionEnabled} />
            </Space>
            <div>
              <Text type="secondary" style={{ fontSize: 12 }}>
                开启后每张正文图片下方显示灰色小字描述词（每张约 90–120 字，9 张图合计可超过 600 字）；采用单行左右滑动，不占高度。
              </Text>
            </div>
          </div>
          <div>
            <Space>
              <Text strong>文末版权说明</Text>
              <Switch checked={copyrightEnabled} onChange={setCopyrightEnabled} />
            </Space>
            <div>
              <Text type="secondary">
                生成草稿时按勾选顺序插入到日期码之后，居中显示；图片模式会自动生成版权说明图并上传微信素材，尽量减少正文文字。修改文案后，下次生成草稿会自动重新生成版权图片。
              </Text>
            </div>
          </div>
          <Space direction="vertical" size={10} style={{ width: "100%" }}>
            {copyrightTexts.map((item) => {
              const mode = item.mode === "text" ? "text" : "image";
              return (
                <div key={item.id} style={{ display: "flex", alignItems: "flex-start", gap: 8 }}>
                  <Checkbox
                    checked={copyrightIds.includes(item.id)}
                    disabled={!copyrightEnabled}
                    onChange={(event) => toggleCopyrightId(item.id, event.target.checked)}
                  />
                  {editingCopyrightId === item.id ? (
                    <Input
                      size="small"
                      value={editingCopyrightText}
                      onChange={(event) => setEditingCopyrightText(event.target.value)}
                      onPressEnter={() => saveCopyrightEdit(item.id)}
                      style={{ flex: 1 }}
                    />
                  ) : (
                    <span style={{ whiteSpace: "pre-wrap", flex: 1, lineHeight: 1.6 }}>{item.text}</span>
                  )}
                  <Select
                    size="small"
                    value={mode}
                    disabled={!copyrightEnabled}
                    style={{ width: 82, flexShrink: 0 }}
                    onChange={(value) => updateCopyrightMode(item.id, value as "image" | "text")}
                    options={[
                      { value: "image", label: "图片" },
                      { value: "text", label: "文字" },
                    ]}
                  />
                  {editingCopyrightId === item.id ? (
                    <>
                      <Button size="small" type="primary" onClick={() => saveCopyrightEdit(item.id)}>
                        保存
                      </Button>
                      <Button size="small" onClick={cancelCopyrightEdit}>
                        取消
                      </Button>
                    </>
                  ) : (
                    <>
                      <Button
                        size="small"
                        icon={<EditOutlined />}
                        title="编辑版权说明"
                        onClick={() => startCopyrightEdit(item)}
                        disabled={!copyrightEnabled}
                      />
                      <Button
                        size="small"
                        danger
                        icon={<DeleteOutlined />}
                        title="删除版权说明"
                        onClick={() => removeCopyright(item.id)}
                        disabled={!copyrightEnabled}
                      />
                    </>
                  )}
                </div>
              );
            })}
          </Space>
          <Space.Compact style={{ width: "100%" }}>
            <Input
              placeholder="新增版权说明文案（默认图片显示）"
              value={newCopyright}
              onChange={(event) => setNewCopyright(event.target.value)}
              onPressEnter={addCopyright}
              disabled={!copyrightEnabled}
            />
            <Button type="primary" onClick={addCopyright} disabled={!copyrightEnabled}>
              新增
            </Button>
          </Space.Compact>

          <div>
            <Space>
              <Text strong>草稿图套壳</Text>
              <Switch checked={mockupEnabled} onChange={setMockupEnabled} />
            </Space>
            <div>
              <Text type="secondary">上传微信素材前自动套样机壳；上传成功后删除本地原图。</Text>
            </div>
          </div>
          <Space wrap>
            <Select
              value={mockupMode}
              onChange={setMockupMode}
              disabled={!mockupEnabled}
              style={{ width: 180 }}
              options={[
                { value: "lock", label: "锁屏（默认）" },
                { value: "home", label: "桌面" },
                { value: "chat", label: "聊天" },
                { value: "redpacket", label: "红包" },
                { value: "bare", label: "仅样机" },
              ]}
            />
            <Checkbox
              checked={deleteLocal}
              onChange={(event) => setDeleteLocal(event.target.checked)}
              disabled={!mockupEnabled}
            >
              草稿创建成功后删除本地原图
            </Checkbox>
          </Space>
        </Space>
      </Modal>

      <Modal title="新建草稿" open={createOpen} onOk={() => void handleCreate()} onCancel={() => setCreateOpen(false)} destroyOnClose>
        <Form form={createForm} layout="vertical" initialValues={{ article_type: "news", title: "" }}>
          <Form.Item name="account_id" label="公众号" rules={[{ required: true, message: "请选择公众号" }]}>
            <Select options={accounts.filter((item) => item.enabled).map((item) => ({ value: item.id, label: item.name || item.app_id }))} />
          </Form.Item>
          <Form.Item name="article_type" label="草稿类型">
            <Select
              options={[
                { value: "news", label: "文章模式（合并为一篇，可用组件排版）" },
                { value: "newspic", label: "图集模式（一大图+多小图）" },
                { value: "single_multi", label: "单（多图）模式（首图可见，其余隐藏）" },
              ]}
            />
          </Form.Item>
          <Form.Item name="title" label="标题">
            <Input maxLength={64} placeholder="可稍后填写" />
          </Form.Item>
          <Form.Item name="business_day" label="业务日（日期小程序码）">
            <DatePicker allowClear={false} style={{ width: "100%" }} />
          </Form.Item>
        </Form>
      </Modal>

      <Modal title="从内容库生成草稿" open={open} onOk={() => void handleFromNotes()} onCancel={() => setOpen(false)} destroyOnClose>
        <Form form={form} layout="vertical" initialValues={{ article_type: "news", limit: 8, business_day: todayDayjs() }}>
          <Form.Item name="account_id" label="公众号" rules={[{ required: true, message: "请选择公众号" }]}>
            <Select options={accounts.filter((item) => item.enabled).map((item) => ({ value: item.id, label: item.name || item.app_id }))} />
          </Form.Item>
          <Form.Item name="business_day" label="业务日（按当日图片取内容 + 日期码）">
            <DatePicker allowClear={false} style={{ width: "100%" }} />
          </Form.Item>
          <Form.Item name="article_type" label="草稿类型">
            <Select
              options={[
                { value: "news", label: "文章模式（合并为一篇，可用组件排版）" },
                { value: "newspic", label: "图集模式（一大图+多小图）" },
                { value: "single_multi", label: "单（多图）模式（首图可见，其余隐藏）" },
              ]}
            />
          </Form.Item>
          <Form.Item name="limit" label="数量上限"><InputNumber min={1} max={20} style={{ width: "100%" }} /></Form.Item>
          <Form.Item
            label={articleType === "news" ? `选择内容（已选 ${selectedNoteIds.length} 篇）` : `选择图片（已选 ${selectedAssetIds.length} 张）`}
            required
          >
            <Space direction="vertical" style={{ width: "100%" }} size={8}>
              <Space wrap>
                <Select
                  style={{ width: 150 }}
                  value={notePlatform}
                  onChange={(value) => { setNotePlatform(value); void loadLibraryNotes(noteQuery, value); }}
                  options={[{ value: "", label: "全部平台" }, ...Object.entries(platformLabels).map(([value, label]) => ({ value, label }))]}
                />
                <Input.Search
                  style={{ width: 260 }}
                  placeholder="搜索标题、作者或笔记 ID"
                  allowClear
                  value={noteQuery}
                  onChange={(event) => setNoteQuery(event.target.value)}
                  onSearch={(value) => void loadLibraryNotes(value, notePlatform)}
                />
              </Space>
              <Spin spinning={notesLoading}>
                {notes.length ? (
                  articleType === "news" ? (
                  <div
                    style={{
                      maxHeight: 360,
                      overflowY: "auto",
                      display: "grid",
                      gridTemplateColumns: "repeat(auto-fill, minmax(132px, 1fr))",
                      gap: 10,
                    }}
                  >
                    {notes.map((note) => {
                      const selected = selectedNoteIds.includes(note.id);
                      const cover = note.cover_url || note.asset_urls?.[0] || "";
                      return (
                        <Card
                          key={note.id}
                          size="small"
                          hoverable
                          onClick={() => toggleNote(note.id)}
                          style={{
                            borderColor: selected ? "#1677ff" : undefined,
                            background: selected ? "rgba(22,119,255,0.08)" : undefined,
                          }}
                          styles={{ body: { padding: 8 } }}
                          cover={
                            cover ? (
                              <img
                                src={cover}
                                alt={note.title || note.note_id}
                                loading="lazy"
                                style={{ width: "100%", height: 100, objectFit: "cover", display: "block" }}
                                onError={(event) => { event.currentTarget.style.display = "none"; }}
                              />
                            ) : (
                              <div style={{ height: 100, display: "flex", alignItems: "center", justifyContent: "center", color: "#888", fontSize: 12 }}>
                                无预览图
                              </div>
                            )
                          }
                        >
                          <Text ellipsis style={{ fontSize: 12, display: "block" }} title={note.title}>
                            {note.title || note.content.slice(0, 24) || note.note_id}
                          </Text>
                          <Tag style={{ marginTop: 4 }}>{platformLabels[note.platform] || note.platform}</Tag>
                        </Card>
                      );
                    })}
                  </div>
                  ) : (
                  <div
                    style={{
                      maxHeight: 360,
                      overflowY: "auto",
                      display: "grid",
                      gridTemplateColumns: "repeat(auto-fill, minmax(132px, 1fr))",
                      gap: 10,
                    }}
                  >
                    {notes.flatMap((note) =>
                      (note.assets ?? [])
                        .filter((asset) => asset.asset_type === "image" && asset.url)
                        .map((asset) => {
                          const selected = selectedAssetIds.includes(asset.id);
                          return (
                            <Card
                              key={`${note.id}-${asset.id}`}
                              size="small"
                              hoverable
                              onClick={() => toggleAsset(asset.id)}
                              style={{
                                borderColor: selected ? "#1677ff" : undefined,
                                background: selected ? "rgba(22,119,255,0.08)" : undefined,
                              }}
                              styles={{ body: { padding: 8 } }}
                              cover={
                                <img
                                  src={asset.url}
                                  alt={note.title || note.note_id}
                                  loading="lazy"
                                  style={{ width: "100%", height: 100, objectFit: "cover", display: "block" }}
                                  onError={(event) => { event.currentTarget.style.display = "none"; }}
                                />
                              }
                            >
                              <Text ellipsis style={{ fontSize: 12, display: "block" }} title={note.title}>
                                {note.title || note.content.slice(0, 24) || note.note_id}
                              </Text>
                              <Tag color={selected ? "blue" : undefined} style={{ marginTop: 4 }}>
                                {selected ? "已选图片" : "点击选择"}
                              </Tag>
                            </Card>
                          );
                        })
                    )}
                    {notes.every((note) => !(note.assets ?? []).some((asset) => asset.asset_type === "image" && asset.url)) ? (
                      <Empty description="所选内容没有可用图片" image={Empty.PRESENTED_IMAGE_SIMPLE} />
                    ) : null}
                  </div>
                  )
                ) : (
                  <Empty description="没有匹配的内容" image={Empty.PRESENTED_IMAGE_SIMPLE} />
                )}
              </Spin>
            </Space>
          </Form.Item>
        </Form>
      </Modal>
    </Card>
  );
}
