import { GlobalOutlined, InboxOutlined, LinkOutlined, UserOutlined } from "@ant-design/icons";
import {
  Alert,
  Button,
  Card,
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
import { fetchDouyinAccounts, fetchDouyinUserWorks } from "../../../lib/api";
import { formatDate } from "../../../lib/datetime";
import type { DouyinAccount, DouyinUserWorksResult, DouyinWorkRow } from "../../../types";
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

export function DouyinCrawlPage() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const [accounts, setAccounts] = useState<DouyinAccount[]>([]);
  const [accountId, setAccountId] = useState<number | undefined>(undefined);
  const [userUrl, setUserUrl] = useState("");
  const [items, setItems] = useState<DouyinWorkRow[]>([]);
  const [maxCursor, setMaxCursor] = useState("");
  const [hasMore, setHasMore] = useState(0);
  const [isLoading, setIsLoading] = useState(false);
  const [result, setResult] = useState<DouyinUserWorksResult | null>(null);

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
    () =>
      accounts.map((a) => ({
        value: a.id,
        label: a.nickname || a.external_user_id || `#${a.id}`,
      })),
    [accounts]
  );

  const loadPage = useCallback(
    async (cursor: string, append: boolean) => {
      if (!accountId || !userUrl.trim()) {
        message.warning(append ? "没有更多可加载" : "请选择账号并填写主页链接");
        return;
      }
      setIsLoading(true);
      try {
        const page = await fetchDouyinUserWorks({ account_id: accountId, user_url: userUrl.trim(), max_cursor: cursor, save: true });
        setItems((prev) => (append ? [...prev, ...page.items] : page.items));
        setMaxCursor(page.max_cursor);
        setHasMore(page.has_more);
        setResult(page);
      } catch (caught) {
        message.error(errText(caught));
      } finally {
        setIsLoading(false);
      }
    },
    [accountId, userUrl]
  );

  const first = userUrl.trim() !== "" && items.length === 0;

  return (
    <div>
      <PageHeader
        eyebrow="Spider Douyin"
        title="主页采集"
        description="输入抖音主页链接，分页加载该作者的作品并入库。"
        action={
          <Button icon={<InboxOutlined />} onClick={() => navigate("/platforms/douyin/works")}>
            前往作品库
          </Button>
        }
      />

      <Card size="small" style={{ borderColor: "#303030", marginBottom: 16 }} styles={{ body: { padding: 16 } }}>
        <Space direction="vertical" style={{ width: "100%" }} size="middle">
          <div style={{ display: "flex", gap: 12, flexWrap: "wrap", alignItems: "flex-end" }}>
            <div style={{ minWidth: 200 }}>
              <Text type="secondary" style={{ fontSize: 12 }}>
                采集账号
              </Text>
              <Select
                value={accountId}
                onChange={setAccountId}
                options={accountOptions}
                placeholder="选择抖音账号"
                style={{ width: "100%", marginTop: 4 }}
                suffixIcon={<UserOutlined />}
              />
            </div>
            <div style={{ flex: 1, minWidth: 260 }}>
              <Text type="secondary" style={{ fontSize: 12 }}>
                作者主页链接或 sec_uid
              </Text>
              <Input
                value={userUrl}
                onChange={(e) => setUserUrl(e.target.value)}
                placeholder="https://www.douyin.com/user/MS4wLjABAAAA... 或 sec_uid"
                prefix={<LinkOutlined />}
                style={{ marginTop: 4 }}
                allowClear
              />
            </div>
            <Button type="primary" icon={<GlobalOutlined />} loading={isLoading} onClick={() => void loadPage("", false)}>
              {first ? "开始采集" : "重新采集"}
            </Button>
            {!first && hasMore ? (
              <Button loading={isLoading} onClick={() => void loadPage(maxCursor, true)}>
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

          {result ? (
            <Space size="large">
              <Statistic title="本次新增" value={result.created} />
              <Statistic title="已存在跳过" value={result.skipped} />
              <Statistic title="资产下载失败" value={result.assets_failed} />
              <Statistic title="累计作品" value={items.length} suffix={<Tag color={hasMore ? "blue" : "default"}>{hasMore ? "有更多" : "已到底"}</Tag>} />
            </Space>
          ) : null}
        </Space>
      </Card>

      {items.length === 0 ? (
        <Empty description={isLoading ? "正在采集…" : "填写链接后点击「开始采集」"} />
      ) : (
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(200px, 1fr))", gap: 16 }}>
          {items.map((work) => (
            <DouyinWorkCard
              key={`${work.work_url || work.note_id}-${work.create_time}`}
              work={work}
              extra={
                <Text type="secondary" style={{ fontSize: 12 }}>
                  {work.create_time ? formatDate(work.create_time) : ""}
                </Text>
              }
            />
          ))}
        </div>
      )}
    </div>
  );
}
