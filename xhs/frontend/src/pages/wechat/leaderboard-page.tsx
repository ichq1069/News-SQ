import { Avatar, Card, Empty, Segmented, Space, Table, Tag, Typography } from "antd";
import { ReloadOutlined, TrophyOutlined } from "@ant-design/icons";
import { useEffect, useMemo, useState } from "react";

import { fetchWechatMiniLeaderboard } from "../../lib/api";
import type {
  WechatLeaderboardItem,
  WechatLeaderboardKind,
  WechatLeaderboardPeriod,
  WechatLeaderboardResponse,
} from "../../types";

const { Title, Text } = Typography;

const KIND_OPTIONS: { label: string; value: WechatLeaderboardKind }[] = [
  { label: "解锁", value: "unlock" },
  { label: "登录", value: "login" },
  { label: "积分", value: "points" },
  { label: "激励广告", value: "ads" },
];

const PERIOD_OPTIONS: { label: string; value: WechatLeaderboardPeriod }[] = [
  { label: "今日", value: "today" },
  { label: "近 7 天", value: "7d" },
  { label: "近 30 天", value: "30d" },
  { label: "累计", value: "all" },
];

const VALUE_UNITS: Record<WechatLeaderboardKind, string> = {
  unlock: "次",
  login: "次",
  points: "分",
  ads: "次",
};

const VALUE_TITLES: Record<WechatLeaderboardKind, string> = {
  unlock: "解锁次数",
  login: "登录次数",
  points: "获得积分",
  ads: "广告观看",
};

const RANK_COLORS = ["#f5b301", "#a3a3a3", "#c47a3a"];

function RankBadge({ rank }: { rank: number }) {
  if (rank <= 3) {
    return <Tag color={RANK_COLORS[rank - 1]} style={{ minWidth: 32, textAlign: "center" }}>{rank}</Tag>;
  }
  return <Text type="secondary">{rank}</Text>;
}

export function WechatLeaderboardPage() {
  const [kind, setKind] = useState<WechatLeaderboardKind>("unlock");
  const [period, setPeriod] = useState<WechatLeaderboardPeriod>("7d");
  const [data, setData] = useState<WechatLeaderboardResponse | null>(null);
  const [loading, setLoading] = useState(false);

  const load = async () => {
    setLoading(true);
    try {
      const payload = await fetchWechatMiniLeaderboard({ kind, period, limit: 50 });
      setData(payload);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [kind, period]);

  const unit = VALUE_UNITS[kind];
  const valueTitle = VALUE_TITLES[kind];

  const columns = useMemo(() => [
    { title: "排名", dataIndex: "rank", width: 90, render: (value: number) => <RankBadge rank={value} /> },
    {
      title: "用户",
      dataIndex: "nickname",
      render: (_: string, row: WechatLeaderboardItem) => (
        <Space>
          <Avatar src={row.avatar_url || undefined}>{row.nickname.slice(0, 1)}</Avatar>
          <Space direction="vertical" size={0}>
            <Text strong>{row.nickname}</Text>
            {row.uid ? <Text type="secondary" style={{ fontSize: 12 }}>{row.uid}</Text> : null}
          </Space>
        </Space>
      ),
    },
    {
      title: valueTitle,
      dataIndex: "value",
      width: 140,
      align: "right" as const,
      render: (value: number) => <Text strong>{value} {unit}</Text>,
    },
  ], [unit, valueTitle]);

  return (
    <Space direction="vertical" size="middle" style={{ width: "100%" }}>
      <Card>
        <Space wrap style={{ justifyContent: "space-between", width: "100%" }}>
          <Space>
            <TrophyOutlined style={{ fontSize: 22, color: "#f5b301" }} />
            <div>
              <Title level={4} style={{ margin: 0 }}>用户排行榜</Title>
              <Text type="secondary" style={{ fontSize: 12 }}>
                小程序用户按解锁、登录、积分与激励广告活跃度排名
              </Text>
            </div>
          </Space>
          <Space wrap>
            <Segmented options={KIND_OPTIONS} value={kind} onChange={(value) => setKind(value as WechatLeaderboardKind)} />
            <Segmented
              options={PERIOD_OPTIONS}
              value={period}
              onChange={(value) => setPeriod(value as WechatLeaderboardPeriod)}
            />
            <ReloadOutlined onClick={() => void load()} style={{ cursor: "pointer" }} />
          </Space>
        </Space>
      </Card>

      <Card title={data ? `${data.kind_label} · ${data.period_label}` : "排行榜"}>
        <Table<WechatLeaderboardItem>
          rowKey={(row) => `${row.rank}-${row.user_id}-${row.uid}`}
          loading={loading}
          dataSource={data?.items || []}
          columns={columns}
          pagination={false}
          locale={{ emptyText: <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无排行数据" /> }}
        />
      </Card>
    </Space>
  );
}
