import { CheckSquareOutlined, InboxOutlined, SearchOutlined, UserOutlined } from "@ant-design/icons";
import {
  Alert,
  Button,
  Card,
  Checkbox,
  Empty,
  Input,
  message,
  Select,
  Space,
  Statistic,
  Tag,
  Typography,
} from "antd";
import axios from "axios";
import { useCallback, useEffect, useMemo, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";

import { PageHeader } from "../../../components/layout/app-shell";
import { fetchDouyinAccounts, ingestDouyinWorks, searchDouyinWorks } from "../../../lib/api";
import type { DouyinAccount, DouyinSearchResult, DouyinWorkRow } from "../../../types";
import { DouyinWorkCard } from "./douyin-work-card";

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

const SORT_OPTIONS = [
  { value: "0", label: "综合排序" },
  { value: "1", label: "最多点赞" },
  { value: "2", label: "最新发布" },
];

const TIME_OPTIONS = [
  { value: "0", label: "不限时间" },
  { value: "1", label: "最近一天" },
  { value: "7", label: "最近一周" },
  { value: "180", label: "最近半年" },
];

const TYPE_OPTIONS = [
  { value: "0", label: "不限" },
  { value: "1", label: "视频" },
  { value: "2", label: "图文" },
];

export function DouyinSearchPage() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const [accounts, setAccounts] = useState<DouyinAccount[]>([]);
  const [accountId, setAccountId] = useState<number | undefined>(undefined);
  const [query, setQuery] = useState("");
  const [sortType, setSortType] = useState("0");
  const [publishTime, setPublishTime] = useState("0");
  const [contentType, setContentType] = useState("0");

  const [items, setItems] = useState<DouyinWorkRow[]>([]);
  const [offset, setOffset] = useState("");
  const [hasMore, setHasMore] = useState(0);
  const [isLoading, setIsLoading] = useState(false);
  const [selected, setSelected] = useState<Map<string, DouyinWorkRow>>(new Map());
  const [ingestResult, setIngestResult] = useState<{ created: number; skipped: number; assets_failed: number } | null>(null);
  const [ingesting, setIngesting] = useState(false);

  useEffect(() => {
    void (async () => {
      try {
        const list = await fetchDouyinAccounts();
        setAccounts(list);
        const fromQuery = Number(searchParams.get("account_id"));
        if (fromQuery && list.some((a) => a.id === fromQuery)) {
          setAccountId(fromQuery);
        } else if (list.length > 0 && accountId === undefined) {
          setAccountId(list[0].id);
        }
      } catch (caught) {
        message.error(errText(caught));
      }
    })();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [searchParams]);

  const accountOptions = useMemo(
    () => accounts.map((a) => ({ value: a.id, label: a.nickname || a.external_user_id || `#${a.id}` })),
    [accounts]
  );

  function keyOf(work: DouyinWorkRow): string {
    return work.note_id || work.work_url;
  }

  const doSearch = useCallback(
    async (nextOffset: string, append: boolean) => {
      if (!accountId || !query.trim()) {
        message.warning("请选择账号并输入关键词");
        return;
      }
      setIsLoading(true);
      try {
        const page: DouyinSearchResult = await searchDouyinWorks({
          account_id: accountId,
          query: query.trim(),
          offset: nextOffset,
          sort_type: sortType,
          publish_time: publishTime,
          content_type: contentType,
        });
        setItems((prev) => (append ? [...prev, ...page.items] : page.items));
        setOffset(page.offset);
        setHasMore(page.has_more);
      } catch (caught) {
        message.error(errText(caught));
      } finally {
        setIsLoading(false);
      }
    },
    [accountId, query, sortType, publishTime, contentType]
  );

  function toggle(work: DouyinWorkRow) {
    const key = keyOf(work);
    setSelected((prev) => {
      const next = new Map(prev);
      if (next.has(key)) {
        next.delete(key);
      } else {
        next.set(key, work);
      }
      return next;
    });
  }

  async function ingestSelected() {
    if (!accountId || selected.size === 0) {
      message.warning("请先勾选作品");
      return;
    }
    setIngesting(true);
    try {
      const res = await ingestDouyinWorks({ account_id: accountId, rows: Array.from(selected.values()) });
      setIngestResult(res);
      message.success(`入库完成：新增 ${res.created}，跳过 ${res.skipped}`);
      setSelected(new Map());
    } catch (caught) {
      message.error(errText(caught));
    } finally {
      setIngesting(false);
    }
  }

  return (
    <div>
      <PageHeader
        eyebrow="Spider Douyin"
        title="关键词采集"
        description="按关键词搜索抖音作品，勾选后入库到作品库。"
        action={
          <Button icon={<InboxOutlined />} onClick={() => navigate("/platforms/douyin/works")}>
            前往作品库
          </Button>
        }
      />

      <Card size="small" style={{ borderColor: "#303030", marginBottom: 16 }} styles={{ body: { padding: 16 } }}>
        <Space direction="vertical" style={{ width: "100%" }} size="middle">
          <div style={{ display: "flex", gap: 12, flexWrap: "wrap", alignItems: "flex-end" }}>
            <div style={{ minWidth: 180 }}>
              <Text type="secondary" style={{ fontSize: 12 }}>
                采集账号
              </Text>
              <Select
                value={accountId}
                onChange={setAccountId}
                options={accountOptions}
                placeholder="选择账号"
                style={{ width: "100%", marginTop: 4 }}
                suffixIcon={<UserOutlined />}
              />
            </div>
            <div style={{ flex: 1, minWidth: 200 }}>
              <Text type="secondary" style={{ fontSize: 12 }}>
                关键词
              </Text>
              <Input
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="例如：爆炒腰花"
                prefix={<SearchOutlined />}
                style={{ marginTop: 4 }}
                allowClear
                onPressEnter={() => void doSearch("", false)}
              />
            </div>
            <div style={{ minWidth: 120 }}>
              <Text type="secondary" style={{ fontSize: 12 }}>
                排序
              </Text>
              <Select value={sortType} onChange={setSortType} options={SORT_OPTIONS} style={{ width: "100%", marginTop: 4 }} />
            </div>
            <div style={{ minWidth: 120 }}>
              <Text type="secondary" style={{ fontSize: 12 }}>
                时间
              </Text>
              <Select value={publishTime} onChange={setPublishTime} options={TIME_OPTIONS} style={{ width: "100%", marginTop: 4 }} />
            </div>
            <div style={{ minWidth: 120 }}>
              <Text type="secondary" style={{ fontSize: 12 }}>
                类型
              </Text>
              <Select value={contentType} onChange={setContentType} options={TYPE_OPTIONS} style={{ width: "100%", marginTop: 4 }} />
            </div>
            <Button type="primary" icon={<SearchOutlined />} loading={isLoading} onClick={() => void doSearch("", false)}>
              搜索
            </Button>
            {hasMore ? (
              <Button loading={isLoading} onClick={() => void doSearch(offset, true)}>
                加载更多
              </Button>
            ) : null}
          </div>

          {accounts.length === 0 ? (
            <Alert
              type="warning"
              showIcon
              message="还没有可用账号，请先在「账号」页添加登录态。"
              action={
                <Button size="small" type="link" onClick={() => navigate("/platforms/douyin/accounts")}>
                  去添加
                </Button>
              }
            />
          ) : null}

          <Space align="center" wrap>
            <Button
              icon={<CheckSquareOutlined />}
              onClick={() => setSelected(new Map(items.map((w) => [keyOf(w), w])))}
              disabled={items.length === 0}
            >
              全选本页
            </Button>
            <Button onClick={() => setSelected(new Map())} disabled={selected.size === 0}>
              清空选择
            </Button>
            <Button type="primary" icon={<InboxOutlined />} loading={ingesting} onClick={() => void ingestSelected()} disabled={selected.size === 0}>
              入选入库（{selected.size}）
            </Button>
            {ingestResult ? (
              <Space size="middle">
                <Statistic title="新增" value={ingestResult.created} />
                <Statistic title="跳过" value={ingestResult.skipped} />
                <Statistic title="资产失败" value={ingestResult.assets_failed} />
              </Space>
            ) : null}
          </Space>
        </Space>
      </Card>

      {items.length === 0 ? (
        <Empty description={isLoading ? "正在搜索…" : "输入关键词后点击「搜索」"} />
      ) : (
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(200px, 1fr))", gap: 16 }}>
          {items.map((work) => {
            const key = keyOf(work);
            return (
              <div key={key} style={{ position: "relative" }}>
                <Checkbox
                  checked={selected.has(key)}
                  onChange={() => toggle(work)}
                  style={{ position: "absolute", zIndex: 2, top: 8, left: 8, background: "rgba(0,0,0,0.6)", borderRadius: 4, padding: "2px 6px" }}
                />
                <DouyinWorkCard work={work} extra={work.digg_count ? <Tag color="volcano">赞 {work.digg_count}</Tag> : undefined} />
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
