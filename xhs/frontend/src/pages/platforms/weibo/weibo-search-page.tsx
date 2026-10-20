import { FireOutlined, ReloadOutlined, SearchOutlined } from "@ant-design/icons";
import {
  Alert,
  Button,
  Card,
  Empty,
  Input,
  message,
  Select,
  Space,
  Table,
  Tag,
  Typography,
} from "antd";
import axios from "axios";
import { useCallback, useEffect, useMemo, useState } from "react";

import { PageHeader } from "../../../components/layout/app-shell";
import { fetchAccounts, weiboHotSearch, weiboSearch } from "../../../lib/api";
import type { PlatformAccount, WeiboHotSearchItem, WeiboWorkRow } from "../../../types";
import { weiboThumbUrl } from "../../../lib/image-url";

const { Text } = Typography;

function errText(caught: unknown): string {
  if (axios.isAxiosError(caught)) {
    const detail = caught.response?.data?.detail;
    if (typeof detail === "string" && detail) {
      return detail;
    }
  }
  return "请求失败，请稍后重试。";
}

export function WeiboSearchPage() {
  const [accounts, setAccounts] = useState<PlatformAccount[]>([]);
  const [accountId, setAccountId] = useState<number | undefined>();
  const [keyword, setKeyword] = useState("");
  const [items, setItems] = useState<WeiboWorkRow[]>([]);
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [warning, setWarning] = useState("");
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [hotItems, setHotItems] = useState<WeiboHotSearchItem[]>([]);
  const [hotLoaded, setHotLoaded] = useState(false);

  useEffect(() => {
    void fetchAccounts("weibo").then((list) => {
      setAccounts(list);
      const firstActive = list.find((a) => a.status === "active") ?? list[0];
      if (firstActive) setAccountId(firstActive.id);
    }).catch(() => setAccounts([]));
  }, []);

  const loadHot = useCallback(async (word = "") => {
    try {
      const result = await weiboHotSearch(word);
      setHotItems(result.items);
      setHotLoaded(true);
      if (result.warning) message.info(result.warning);
    } catch (caught) {
      message.error(errText(caught));
    }
  }, []);

  useEffect(() => {
    void loadHot();
  }, [loadHot]);

  const hotOptions = useMemo(
    () => hotItems.filter((h) => h.word).map((h) => ({ value: h.word, label: h.word })),
    [hotItems],
  );

  const runSearch = useCallback(
    async (page: number, saveIds: string[]) => {
      if (!accountId || !keyword.trim()) {
        message.warning("请选择账号并输入关键词");
        return;
      }
      saveIds.length ? setSaving(true) : setLoading(true);
      try {
        const result = await weiboSearch({
          account_id: accountId,
          keyword: keyword.trim(),
          page,
          save_ids: saveIds,
        });
        if (saveIds.length) {
          message.success(`入库完成：新增 ${result.created}，跳过 ${result.skipped}，资产失败 ${result.assets_failed}`);
          setSelectedIds([]);
          return;
        }
        setItems(result.items);
        setWarning(result.warning);
        setSelectedIds([]);
        if (result.warning) message.warning(result.warning);
      } catch (caught) {
        message.error(errText(caught));
      } finally {
        saveIds.length ? setSaving(false) : setLoading(false);
      }
    },
    [accountId, keyword],
  );

  const columns = [
    {
      title: "内容",
      key: "content",
      render: (_: unknown, row: WeiboWorkRow) => (
        <Space align="start">
          {row.cover_url ? (
            <img src={weiboThumbUrl(row.cover_url, "orj360")} alt="" style={{ width: 56, height: 56, objectFit: "cover", borderRadius: 6, flexShrink: 0 }} referrerPolicy="no-referrer" onError={(e) => { if (e.currentTarget.src !== row.cover_url) e.currentTarget.src = row.cover_url; }} />
          ) : null}
          <div style={{ minWidth: 0 }}>
            <Text ellipsis style={{ maxWidth: 420 }}>{row.content || row.title}</Text>
            <div>
              <Tag color={row.work_type === "video" ? "red" : "blue"}>{row.work_type}</Tag>
              {row.topics?.slice(0, 3).map((t) => <Tag key={t}>#{t}#</Tag>)}
            </div>
          </div>
        </Space>
      ),
    },
    { title: "作者", dataIndex: "author_name", key: "author_name", width: 130 },
    {
      title: "互动",
      key: "stats",
      width: 150,
      render: (_: unknown, row: WeiboWorkRow) => (
        <Text type="secondary" style={{ fontSize: 12 }}>
          赞 {row.digg_count} · 评 {row.comment_count} · 转 {row.repost_count}
        </Text>
      ),
    },
    {
      title: "链接",
      key: "link",
      width: 90,
      render: (_: unknown, row: WeiboWorkRow) =>
        row.work_url ? <a href={row.work_url} target="_blank" rel="noreferrer">原微博</a> : null,
    },
  ];

  return (
    <div style={{ maxWidth: 1280 }}>
      <PageHeader
        eyebrow="WEIBO SEARCH"
        title="关键词采集"
        description="关键词搜索微博作品并勾选入库；搜索需要登录态，空结果时可能触发风控"
      />

      <Card style={{ borderColor: "#303030", marginBottom: 16 }}>
        <Space.Compact style={{ width: "100%" }}>
          <Select
            style={{ width: 200 }}
            placeholder="选择账号"
            value={accountId}
            onChange={setAccountId}
            options={accounts.map((a) => ({ value: a.id, label: a.nickname || a.external_user_id || String(a.id) }))}
          />
          <Input
            prefix={<SearchOutlined />}
            placeholder="输入关键词"
            value={keyword}
            onChange={(e) => setKeyword(e.target.value)}
            onPressEnter={() => void runSearch(1, [])}
            allowClear
          />
          <Button type="primary" loading={loading} onClick={() => void runSearch(1, [])}>
            搜索
          </Button>
          <Button
            loading={saving}
            disabled={selectedIds.length === 0}
            onClick={() => void runSearch(1, selectedIds)}
          >
            入库所选（{selectedIds.length}）
          </Button>
        </Space.Compact>
        <Space style={{ marginTop: 12 }} wrap>
          <FireOutlined style={{ color: "#e6162d" }} />
          <Text type="secondary">热搜/联想选词：</Text>
          <Select
            showSearch
            allowClear
            style={{ minWidth: 280 }}
            placeholder="从热搜选择或直接搜索联想"
            options={hotOptions}
            onSearch={(value) => setKeyword(value)}
            onChange={(value) => setKeyword(value)}
            filterOption={false}
          />
          <Button size="small" icon={<ReloadOutlined />} onClick={() => void loadHot()}>
            刷新热搜
          </Button>
          {hotLoaded && <Text type="secondary" style={{ fontSize: 12 }}>共 {hotItems.length} 条</Text>}
        </Space>
        {warning && <Alert style={{ marginTop: 12 }} type="warning" showIcon message={warning} />}
      </Card>

      <Card style={{ borderColor: "#303030" }} title={`搜索结果（${items.length}）`}>
        {items.length === 0 ? (
          <Empty description="输入关键词开始搜索" />
        ) : (
          <Table
            rowKey="note_id"
            columns={columns}
            dataSource={items}
            pagination={false}
            size="small"
            rowSelection={{
              selectedRowKeys: selectedIds,
              onChange: (keys) => setSelectedIds(keys as string[]),
            }}
          />
        )}
      </Card>
    </div>
  );
}
