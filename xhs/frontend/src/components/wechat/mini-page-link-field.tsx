import { Button, Input, InputNumber, Select, Space, Typography, message } from "antd";
import { CopyOutlined } from "@ant-design/icons";
import { useEffect, useState } from "react";

import { fetchSavedNotes } from "../../lib/api";
import type { SavedNote, WechatAlbumBinding, WechatMiniPageDoc } from "../../types";

const { Text } = Typography;

type LinkMode = "none" | "album" | "note" | "page" | "url" | "custom";
type PageTarget = "index" | "unlock" | "webview" | "diy";

type ParsedLink = {
  mode: LinkMode;
  bindingId?: number;
  noteId?: number;
  page?: PageTarget;
  pageKey?: string;
  url?: string;
  path?: string;
  query?: string;
};

const UNLOCK_PREFIX = "/pages/unlock/unlock";
const WEBVIEW_PREFIX = "/pages/webview/webview";
const INDEX_PAGE = "/pages/index/index";
const DIY_PREFIX = "/pages/diy/diy";

function parseQuery(raw: string): URLSearchParams {
  try {
    return new URLSearchParams(raw);
  } catch {
    return new URLSearchParams();
  }
}

export function parseMiniLink(value: string): ParsedLink {
  const raw = (value || "").trim();
  if (!raw) return { mode: "none" };
  if (raw.startsWith("album:")) {
    const bindingId = Number(raw.slice(6));
    return { mode: "album", bindingId: Number.isFinite(bindingId) ? bindingId : undefined };
  }
  if (raw.startsWith("note:")) {
    const noteId = Number(raw.slice(5));
    return { mode: "note", noteId: Number.isFinite(noteId) ? noteId : undefined };
  }
  if (/^https?:\/\//i.test(raw)) {
    return { mode: "url", url: raw };
  }
  if (raw === INDEX_PAGE) {
    return { mode: "page", page: "index" };
  }
  if (raw === UNLOCK_PREFIX || raw.startsWith(`${UNLOCK_PREFIX}?`)) {
    const params = parseQuery(raw.includes("?") ? raw.slice(UNLOCK_PREFIX.length + 1) : "");
    const bindingId = Number(params.get("bindingId") || "");
    return { mode: "page", page: "unlock", bindingId: Number.isFinite(bindingId) ? bindingId : undefined };
  }
  if (raw.startsWith(`${WEBVIEW_PREFIX}?`)) {
    const params = parseQuery(raw.slice(WEBVIEW_PREFIX.length + 1));
    return { mode: "page", page: "webview", url: params.get("url") || "" };
  }
  if (raw === DIY_PREFIX || raw.startsWith(`${DIY_PREFIX}?`)) {
    const params = parseQuery(raw.includes("?") ? raw.slice(DIY_PREFIX.length + 1) : "");
    return { mode: "page", page: "diy", pageKey: params.get("pageKey") || "home" };
  }
  const [path, query = ""] = raw.split("?", 2);
  return { mode: "custom", path, query };
}

function buildMiniLink(parsed: ParsedLink, bindings: WechatAlbumBinding[]): string {
  if (parsed.mode === "none") return "";
  if (parsed.mode === "album") {
    return parsed.bindingId ? `album:${parsed.bindingId}` : "";
  }
  if (parsed.mode === "note") {
    return parsed.noteId ? `note:${parsed.noteId}` : "";
  }
  if (parsed.mode === "url") {
    return parsed.url || "";
  }
  if (parsed.mode === "page") {
    if (parsed.page === "index") return INDEX_PAGE;
    if (parsed.page === "unlock") {
      const binding = bindings.find((item) => item.id === parsed.bindingId);
      if (!binding) return UNLOCK_PREFIX;
      return `${UNLOCK_PREFIX}?bindingId=${binding.id}&name=${encodeURIComponent(binding.album_name || "")}`;
    }
    if (parsed.page === "webview") {
      return parsed.url ? `${WEBVIEW_PREFIX}?url=${encodeURIComponent(parsed.url)}` : "";
    }
    if (parsed.page === "diy") {
      return `${DIY_PREFIX}?pageKey=${encodeURIComponent(parsed.pageKey || "home")}`;
    }
  }
  const path = (parsed.path || "").trim();
  if (!path) return "";
  const normalized = path.startsWith("/") ? path : `/${path}`;
  return parsed.query ? `${normalized}?${parsed.query.replace(/^\?/, "")}` : normalized;
}

function defaultLink(mode: LinkMode, bindings: WechatAlbumBinding[]): string {
  if (mode === "none") return "";
  if (mode === "album") {
    return bindings[0] ? `album:${bindings[0].id}` : "album:";
  }
  if (mode === "note") return "note:";
  if (mode === "page") return INDEX_PAGE;
  if (mode === "url") return "https://";
  return INDEX_PAGE;
}

let noteCache: SavedNote[] | null = null;
let noteCachePromise: Promise<SavedNote[]> | null = null;

function loadNotes(): Promise<SavedNote[]> {
  if (noteCache) return Promise.resolve(noteCache);
  if (!noteCachePromise) {
    noteCachePromise = fetchSavedNotes({ platform: "xhs", page_size: 100 })
      .then((data) => {
        noteCache = data.items || [];
        return noteCache;
      })
      .catch(() => {
        noteCachePromise = null;
        return [];
      });
  }
  return noteCachePromise;
}

export function MiniPageLinkField({
  value,
  onChange,
  bindings,
  pages = [],
  label = "点击跳转",
  compact = false,
}: {
  value: string;
  onChange: (value: string) => void;
  bindings: WechatAlbumBinding[];
  pages?: WechatMiniPageDoc[];
  label?: string;
  compact?: boolean;
}) {
  const parsed = parseMiniLink(value);
  const [notes, setNotes] = useState<SavedNote[]>(noteCache || []);
  const [notesLoading, setNotesLoading] = useState(false);
  const controlSize = compact ? "small" : "middle";
  useEffect(() => {
    if (parsed.mode !== "note" || noteCache) return;
    let cancelled = false;
    setNotesLoading(true);
    void loadNotes().then((items) => {
      if (!cancelled) setNotes(items);
    }).finally(() => {
      if (!cancelled) setNotesLoading(false);
    });
    return () => { cancelled = true; };
  }, [parsed.mode]);
  const update = (patch: Partial<ParsedLink>) => {
    onChange(buildMiniLink({ ...parsed, ...patch }, bindings));
  };
  const switchMode = (mode: LinkMode) => {
    if (mode === parsed.mode) return;
    onChange(defaultLink(mode, bindings));
  };
  const bindingOptions = bindings.map((item) => ({
    value: item.id,
    label: `${item.album_name || item.album_id} (#${item.id})`,
  }));
  const finalLink = buildMiniLink(parsed, bindings);
  const pageOptions = pages.map((item) => ({
    value: item.page_key,
    label: `${item.title || item.page_key} (${item.page_key})`,
  }));
  const currentPageKey = parsed.pageKey || "home";
  if (parsed.page === "diy" && !pageOptions.some((item) => item.value === currentPageKey)) {
    pageOptions.unshift({ value: currentPageKey, label: `当前页面 (${currentPageKey})` });
  }
  const copyLink = async () => {
    if (!finalLink) {
      message.info("当前未设置跳转");
      return;
    }
    try {
      await navigator.clipboard.writeText(finalLink);
      message.success("最终路径已复制");
    } catch {
      message.warning("复制失败，请手动选择路径");
    }
  };

  return (
    <Space direction="vertical" size={compact ? 4 : 6} style={{ width: "100%" }}>
      {compact ? null : <Text type="secondary" style={{ fontSize: 12 }}>{label}</Text>}
      <Space wrap size={compact ? 4 : 8} style={{ width: "100%" }}>
        <Select
          size={controlSize}
          value={parsed.mode}
          onChange={(next) => switchMode(next as LinkMode)}
          style={{ width: compact ? 116 : 150 }}
          options={[
            { value: "none", label: "不跳转" },
            { value: "album", label: "打开相册" },
            { value: "note", label: "笔记详情" },
            { value: "page", label: "小程序页面" },
            { value: "url", label: "外部网页" },
            { value: "custom", label: "自定义路径" },
          ]}
        />

        {parsed.mode === "album" ? (
          <Select
            size={controlSize}
            value={parsed.bindingId}
            onChange={(bindingId) => update({ bindingId })}
            style={{ minWidth: compact ? 180 : 240, flex: 1 }}
            placeholder={bindings.length ? "选择相册" : "请先添加相册绑定"}
            options={bindingOptions}
            notFoundContent="暂无相册绑定"
          />
        ) : null}

        {parsed.mode === "note" ? (
          <Space.Compact style={{ minWidth: compact ? 220 : 300, flex: 1 }}>
            <Select
              size={controlSize}
              showSearch
              allowClear
              loading={notesLoading}
              value={parsed.noteId}
              onChange={(noteId) => update({ noteId })}
              style={{ flex: 1 }}
              placeholder="搜索并选择笔记"
              optionFilterProp="label"
              options={notes.map((note) => ({
                value: note.id,
                label: `${note.title || "未命名"} · ${note.author_name || note.platform}`,
              }))}
              notFoundContent={notesLoading ? "加载中" : "暂无笔记"}
            />
            <InputNumber
              size={controlSize}
              min={1}
              value={parsed.noteId}
              placeholder="笔记 ID"
              onChange={(value) => update({ noteId: Number(value || 0) || undefined })}
              style={{ width: 120 }}
            />
          </Space.Compact>
        ) : null}

        {parsed.mode === "page" && parsed.page === "index" ? (
          <Text type="secondary" style={{ fontSize: 12 }}>打开小程序首页</Text>
        ) : null}

        {parsed.mode === "page" && parsed.page === "unlock" ? (
          <Select
            size={controlSize}
            value={parsed.bindingId}
            onChange={(bindingId) => update({ bindingId })}
            style={{ minWidth: compact ? 180 : 240, flex: 1 }}
            placeholder="选择要解锁的相册"
            options={bindingOptions}
            notFoundContent="暂无相册绑定"
          />
        ) : null}

        {parsed.mode === "page" && parsed.page === "webview" ? (
          <Input
            size={controlSize}
            value={parsed.url || ""}
            placeholder="https:// 网页地址"
            onChange={(event) => update({ url: event.target.value })}
            style={{ minWidth: compact ? 200 : 280, flex: 1 }}
          />
        ) : null}

        {parsed.mode === "url" ? (
          <Input
            size={controlSize}
            value={parsed.url || ""}
            placeholder="https:// 外部链接，点击后复制"
            onChange={(event) => update({ url: event.target.value })}
            style={{ minWidth: compact ? 200 : 280, flex: 1 }}
          />
        ) : null}

        {parsed.mode === "custom" ? (
          <Space.Compact style={{ minWidth: compact ? 220 : 320, flex: 1 }}>
            <Input
              size={controlSize}
              value={parsed.path || ""}
              placeholder="/pages/index/index"
              onChange={(event) => update({ path: event.target.value })}
            />
            <Input
              size={controlSize}
              value={parsed.query || ""}
              placeholder="参数 a=1&b=2"
              onChange={(event) => update({ query: event.target.value })}
            />
          </Space.Compact>
        ) : null}
      </Space>

      {parsed.mode === "album" && !bindings.length && !compact ? (
        <Text type="secondary" style={{ fontSize: 11 }}>还没有相册绑定，请先在账号绑定里添加相册。</Text>
      ) : null}

      {parsed.mode === "page" ? (
        <Select
          size={controlSize}
          value={parsed.page || "index"}
          onChange={(page) => {
            if (page === "index") {
              onChange(INDEX_PAGE);
              return;
            }
            if (page === "unlock") {
              const binding = bindings.find((item) => item.id === parsed.bindingId) || bindings[0];
              onChange(binding ? `${UNLOCK_PREFIX}?bindingId=${binding.id}&name=${encodeURIComponent(binding.album_name || "")}` : UNLOCK_PREFIX);
              return;
            }
            if (page === "diy") {
              const target = pages.find((item) => item.page_key !== "home") || pages[0];
              onChange(`${DIY_PREFIX}?pageKey=${encodeURIComponent(target?.page_key || "home")}`);
              return;
            }
            onChange(`${WEBVIEW_PREFIX}?url=`);
          }}
          style={{ width: compact ? 180 : 220 }}
          options={[
            { value: "index", label: "首页" },
            { value: "unlock", label: "相册解锁页" },
            { value: "webview", label: "网页容器" },
            { value: "diy", label: "万能页面" },
          ]}
        />
      ) : null}

      {parsed.mode === "page" && parsed.page === "diy" ? (
        <Select
          size={controlSize}
          value={parsed.pageKey || "home"}
          onChange={(pageKey) => onChange(`${DIY_PREFIX}?pageKey=${encodeURIComponent(pageKey)}`)}
          style={{ minWidth: compact ? 180 : 240, flex: 1 }}
          placeholder="选择万能页面"
          options={pageOptions}
          notFoundContent="请先创建万能页面"
        />
      ) : null}

      {parsed.mode === "custom" && !compact ? (
        <Text type="secondary" style={{ fontSize: 11 }}>路径需以 /pages/ 开头，参数会拼到问号后。</Text>
      ) : null}

      <Space size={4} wrap align="center">
        <Text type="secondary" style={{ fontSize: 11 }}>最终路径：</Text>
        <Text code style={{ fontSize: 11 }}>{finalLink || "未设置跳转"}</Text>
        {!compact && finalLink ? (
          <Button size="small" type="link" icon={<CopyOutlined />} onClick={() => void copyLink()}>
            复制
          </Button>
        ) : null}
      </Space>
    </Space>
  );
}
