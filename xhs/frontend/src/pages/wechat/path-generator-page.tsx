import { Button, Card, Col, Form, Input, Row, Select, Space, Typography, message } from "antd";
import { CopyOutlined, LinkOutlined } from "@ant-design/icons";
import { useEffect, useMemo, useState } from "react";

import {
  fetchSavedNotes,
  fetchWechatAccounts,
  fetchWechatAlbumBindings,
  fetchWechatMiniPages,
} from "../../lib/api";
import type { SavedNote, WechatAlbumBinding, WechatMiniPageDoc } from "../../types";

const { Title, Text } = Typography;

type TargetKind =
  | "index"
  | "album"
  | "unlock"
  | "webview"
  | "diy"
  | "note"
  | "custom";

const INDEX_PATH = "/pages/index/index";
const ALBUM_PATH = "/pages/album/album";
const UNLOCK_PATH = "/pages/unlock/unlock";
const WEBVIEW_PATH = "/pages/webview/webview";
const DIY_PATH = "/pages/diy/diy";
const NOTE_PATH = "/pages/note/note";

function encodeQuery(params: Record<string, string | number | undefined>): string {
  const parts: string[] = [];
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === "" || value === null) continue;
    parts.push(`${encodeURIComponent(key)}=${encodeURIComponent(String(value))}`);
  }
  return parts.join("&");
}

export function PathGeneratorPage() {
  const [accounts, setAccounts] = useState<{ id: number; name: string; app_id: string; account_type?: string }[]>([]);
  const [accountId, setAccountId] = useState<number>();
  const [bindings, setBindings] = useState<WechatAlbumBinding[]>([]);
  const [pages, setPages] = useState<WechatMiniPageDoc[]>([]);
  const [notes, setNotes] = useState<SavedNote[]>([]);
  const [notesLoading, setNotesLoading] = useState(false);
  const [form] = Form.useForm<{
    kind: TargetKind;
    bindingId?: number;
    pageKey?: string;
    url?: string;
    noteId?: number;
    customPath?: string;
    customQuery?: string;
    scene?: string;
  }>();

  const kind = Form.useWatch("kind", form) || "index";
  const bindingId = Form.useWatch("bindingId", form);
  const pageKey = Form.useWatch("pageKey", form);
  const url = Form.useWatch("url", form);
  const noteId = Form.useWatch("noteId", form);
  const customPath = Form.useWatch("customPath", form);
  const customQuery = Form.useWatch("customQuery", form);
  const scene = Form.useWatch("scene", form);

  useEffect(() => {
    void fetchWechatAccounts({ include_mini: true }).then((data) => {
      const list = data.items.filter((item) => item.enabled);
      setAccounts(list);
      setAccountId((current) => current ?? list[0]?.id);
    });
  }, []);

  useEffect(() => {
    if (!accountId) return;
    void fetchWechatAlbumBindings({ account_id: accountId })
      .then((data) => setBindings(data.items || []))
      .catch(() => setBindings([]));
    void fetchWechatAccounts({ include_mini: true })
      .then((data) => {
        const mini = data.items.find((item) => item.enabled && item.account_type === "mini");
        return mini ? fetchWechatMiniPages(mini.id) : { items: [] as WechatMiniPageDoc[] };
      })
      .then((data) => setPages(data.items || []))
      .catch(() => setPages([]));
  }, [accountId]);

  useEffect(() => {
    if (kind !== "note" || notes.length) return;
    setNotesLoading(true);
    void fetchSavedNotes({ platform: "xhs", page_size: 100 })
      .then((data) => setNotes(data.items || []))
      .catch(() => setNotes([]))
      .finally(() => setNotesLoading(false));
  }, [kind, notes.length]);

  const finalPath = useMemo(() => {
    switch (kind) {
      case "index":
        return INDEX_PATH;
      case "album": {
        if (!bindingId) return "";
        const query = encodeQuery({ bindingId });
        return query ? `${ALBUM_PATH}?${query}` : ALBUM_PATH;
      }
      case "unlock": {
        if (!bindingId) return "";
        const binding = bindings.find((item) => item.id === bindingId);
        const query = encodeQuery({
          bindingId,
          name: binding?.album_name || "",
        });
        return query ? `${UNLOCK_PATH}?${query}` : UNLOCK_PATH;
      }
      case "webview":
        return url ? `${WEBVIEW_PATH}?${encodeQuery({ url })}` : "";
      case "diy":
        return pageKey ? `${DIY_PATH}?${encodeQuery({ pageKey })}` : "";
      case "note":
        return noteId ? `${NOTE_PATH}?${encodeQuery({ noteId })}` : "";
      case "custom": {
        const path = (customPath || "").trim();
        if (!path) return "";
        const normalized = path.startsWith("/") ? path : `/${path}`;
        const q = (customQuery || "").trim().replace(/^\?/, "");
        if (scene) {
          const withScene = q ? `${q}&scene=${encodeURIComponent(scene)}` : `scene=${encodeURIComponent(scene)}`;
          return `${normalized}?${withScene}`;
        }
        return q ? `${normalized}?${q}` : normalized;
      }
      default:
        return "";
    }
  }, [kind, bindingId, bindings, url, pageKey, noteId, customPath, customQuery, scene]);

  const missingParam =
    (kind === "album" || kind === "unlock") && !bindingId
      ? "请选择相册绑定"
      : kind === "webview" && !url
        ? "请填写网页地址"
        : kind === "diy" && !pageKey
          ? "请选择万能页面"
          : kind === "note" && !noteId
            ? "请选择笔记"
            : kind === "custom" && !(customPath || "").trim()
              ? "请填写自定义路径"
              : "";

  const copyPath = async () => {
    if (!finalPath || missingParam) {
      message.info(missingParam || "路径未就绪");
      return;
    }
    try {
      await navigator.clipboard.writeText(finalPath);
      message.success("路径已复制");
    } catch {
      message.warning("复制失败，请手动选择路径");
    }
  };

  const bindingOptions = bindings.map((item) => ({
    value: item.id,
    label: `${item.album_name || item.album_id} (#${item.id})`,
  }));
  const pageOptions = pages.map((item) => ({
    value: item.page_key,
    label: `${item.title || item.page_key} (${item.page_key})`,
  }));
  if (kind === "diy" && pageKey && !pageOptions.some((item) => item.value === pageKey)) {
    pageOptions.unshift({ value: pageKey, label: `当前页面 (${pageKey})` });
  }

  return (
    <Space direction="vertical" size={16} style={{ width: "100%" }}>
      <Card>
        <Space direction="vertical" size={4}>
          <Title level={4} style={{ margin: 0 }}>
            <LinkOutlined /> 小程序路径生成器
          </Title>
          <Text type="secondary">选择页面与参数，自动生成可复制的小程序 path。</Text>
        </Space>
      </Card>

      <Row gutter={[16, 16]}>
        <Col xs={24} lg={14}>
          <Card title="生成配置">
            <Form form={form} layout="vertical" initialValues={{ kind: "index" }}>
              <Row gutter={12}>
                <Col xs={24} md={12}>
                  <Form.Item name="accountId" label="公众号（用于相册/万能页）" style={{ display: "none" }}>
                    <Input readOnly />
                  </Form.Item>
                  <Form.Item label="目标页面">
                    <Select
                      value={accountId}
                      onChange={setAccountId}
                      options={accounts.map((item) => ({
                        value: item.id,
                        label: item.name || item.app_id,
                      }))}
                      style={{ width: "100%" }}
                    />
                  </Form.Item>
                </Col>
                <Col xs={24} md={12}>
                  <Form.Item name="kind" label="页面类型" rules={[{ required: true }]}>
                    <Select
                      options={[
                        { value: "index", label: "首页" },
                        { value: "album", label: "相册页" },
                        { value: "unlock", label: "相册解锁页" },
                        { value: "webview", label: "网页容器" },
                        { value: "diy", label: "万能页面" },
                        { value: "note", label: "笔记详情" },
                        { value: "custom", label: "自定义路径" },
                      ]}
                    />
                  </Form.Item>
                </Col>

                {kind === "album" || kind === "unlock" ? (
                  <Col xs={24}>
                    <Form.Item
                      name="bindingId"
                      label="相册绑定"
                      rules={[{ required: true, message: "请选择相册绑定" }]}
                    >
                      <Select
                        showSearch
                        optionFilterProp="label"
                        placeholder="选择相册"
                        options={bindingOptions}
                        notFoundContent={bindings.length ? "无匹配" : "请先在账号绑定里添加相册"}
                      />
                    </Form.Item>
                  </Col>
                ) : null}

                {kind === "webview" ? (
                  <Col xs={24}>
                    <Form.Item
                      name="url"
                      label="网页地址"
                      rules={[{ required: true, message: "请填写 https 网址" }]}
                    >
                      <Input placeholder="https://example.com" allowClear />
                    </Form.Item>
                  </Col>
                ) : null}

                {kind === "diy" ? (
                  <Col xs={24}>
                    <Form.Item name="pageKey" label="万能页面" rules={[{ required: true, message: "请选择万能页面" }]}>
                      <Select
                        showSearch
                        optionFilterProp="label"
                        placeholder="选择 page_key"
                        options={pageOptions}
                        notFoundContent="请先创建万能页面"
                      />
                    </Form.Item>
                  </Col>
                ) : null}

                {kind === "note" ? (
                  <Col xs={24}>
                    <Form.Item name="noteId" label="笔记" rules={[{ required: true, message: "请选择笔记" }]}>
                      <Select
                        showSearch
                        loading={notesLoading}
                        placeholder="搜索并选择笔记"
                        optionFilterProp="label"
                        options={notes.map((note) => ({
                          value: note.id,
                          label: `${note.title || "未命名"} · ${note.author_name || note.platform}`,
                        }))}
                        notFoundContent={notesLoading ? "加载中" : "暂无笔记"}
                      />
                    </Form.Item>
                  </Col>
                ) : null}

                {kind === "custom" ? (
                  <>
                    <Col xs={24} md={14}>
                      <Form.Item
                        name="customPath"
                        label="路径"
                        rules={[{ required: true, message: "请填写路径" }]}
                      >
                        <Input placeholder="/pages/index/index" />
                      </Form.Item>
                    </Col>
                    <Col xs={24} md={10}>
                      <Form.Item name="customQuery" label="参数">
                        <Input placeholder="a=1&b=2" />
                      </Form.Item>
                    </Col>
                  </>
                ) : null}

                {kind === "custom" ? (
                  <Col xs={24}>
                    <Form.Item name="scene" label="scene（可选，会并入 query）">
                      <Input placeholder="例如 b2_20261126" maxLength={32} />
                    </Form.Item>
                  </Col>
                ) : null}
              </Row>
            </Form>
          </Card>
        </Col>

        <Col xs={24} lg={10}>
          <Card title="生成结果">
            <Space direction="vertical" size={12} style={{ width: "100%" }}>
              <div
                style={{
                  padding: 12,
                  borderRadius: 8,
                  background: "rgba(0,0,0,0.04)",
                  wordBreak: "break-all",
                  minHeight: 72,
                  fontFamily: "monospace",
                  fontSize: 13,
                }}
              >
                {finalPath || (missingParam || "选择参数后自动生成")}
              </div>
              {missingParam ? <Text type="warning">{missingParam}</Text> : null}
              <Button
                type="primary"
                icon={<CopyOutlined />}
                block
                disabled={!finalPath || Boolean(missingParam)}
                onClick={() => void copyPath()}
              >
                复制路径
              </Button>
              <Text type="secondary" style={{ fontSize: 12 }}>
                相册/解锁/万能页依赖当前公众号的绑定与页面配置；笔记列表来自素材库。
              </Text>
            </Space>
          </Card>
        </Col>
      </Row>
    </Space>
  );
}
