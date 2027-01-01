import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Alert,
  Button,
  Card,
  Col,
  Input,
  message,
  Modal,
  Row,
  Select,
  Space,
  Spin,
  Statistic,
  Table,
  Tag,
  Typography,
} from "antd";
import type { ColumnsType } from "antd/es/table";
import axios from "axios";

import { fetchViralAnalysis, generateNoteWithAi } from "../../../lib/api";
import type { ViralAnalysis, ViralNoteItem } from "../../../lib/api";
import type { Draft } from "../../../types";
import { formatDateTime } from "../../../lib/datetime";
import { thumbMediaUrl } from "../../../lib/media";

const { Text } = Typography;

const errorText = (caught: unknown) => {
  if (axios.isAxiosError(caught)) {
    const detail = caught.response?.data?.detail;
    if (typeof detail === "string" && detail) return detail;
  }
  return "请求失败，请稍后重试";
};

const PLATFORM_OPTIONS = [
  { value: "", label: "全部平台" },
  { value: "xhs", label: "小红书" },
  { value: "douyin", label: "抖音" },
  { value: "weibo", label: "微博" },
  { value: "x", label: "X" },
  { value: "ins", label: "Instagram" },
];

const PLATFORM_LABELS: Record<string, string> = {
  xhs: "小红书",
  douyin: "抖音",
  weibo: "微博",
  x: "X",
  twitter: "X",
  ins: "Instagram",
  instagram: "Instagram",
};

const AI_PLATFORM: Record<string, "xhs" | "douyin" | "weibo"> = {
  xhs: "xhs",
  douyin: "douyin",
  weibo: "weibo",
};

const fmt = (value: number) => Number(value || 0).toLocaleString("zh-CN");

export function XhsViralPage() {
  const [platform, setPlatform] = useState("");
  const [keyword, setKeyword] = useState("");
  const [days, setDays] = useState(0);
  const [limit, setLimit] = useState(20);
  const [data, setData] = useState<ViralAnalysis | null>(null);
  const [loading, setLoading] = useState(false);
  const [draftingId, setDraftingId] = useState<number | null>(null);
  const [generated, setGenerated] = useState<{ source: ViralNoteItem; draft: Draft } | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const resp = await fetchViralAnalysis({ platform, keyword, days, limit });
      setData(resp);
    } catch (error) {
      message.error(errorText(error));
    } finally {
      setLoading(false);
    }
  }, [platform, keyword, days, limit]);

  useEffect(() => {
    void load();
  }, [load]);

  const generateDraft = async (item: ViralNoteItem) => {
    setDraftingId(item.id);
    try {
      const draft = await generateNoteWithAi({
        // 后端支持 douyin/weibo，前端 GenerateNotePayload 类型暂只声明 xhs
        platform: (AI_PLATFORM[item.platform] || "xhs") as "xhs",
        topic: item.title || item.content_head || item.note_id,
        reference: item.content_head || "",
        instruction: "参考爆款结构，换一个角度重写",
      });
      setGenerated({ source: item, draft });
    } catch (error) {
      message.error(errorText(error));
    } finally {
      setDraftingId(null);
    }
  };

  const copyText = async (value: string, tip = "已复制") => {
    try {
      await navigator.clipboard.writeText(value);
      message.success(tip);
    } catch {
      message.error("复制失败，请手动选择文本");
    }
  };

  const columns: ColumnsType<ViralNoteItem> = [
    {
      title: "#",
      key: "rank",
      width: 50,
      render: (_, __, index) => index + 1,
    },
    {
      title: "封面",
      dataIndex: "cover",
      width: 80,
      render: (value: string, row) =>
        value ? (
          <img
            src={thumbMediaUrl(value, row.platform, 160)}
            alt=""
            style={{ width: 56, height: 56, objectFit: "cover", borderRadius: 6, background: "#eef1f8" }}
          />
        ) : (
          <div style={{ width: 56, height: 56, borderRadius: 6, background: "#eef1f8" }} />
        ),
    },
    {
      title: "标题 / 标签",
      dataIndex: "title",
      render: (value: string, row) => (
        <Space direction="vertical" size={2}>
          <Space size={6} wrap>
            {row.url ? (
              <a href={row.url} target="_blank" rel="noreferrer">
                {value || row.note_id || "未命名"}
              </a>
            ) : (
              <Text>{value || row.note_id || "未命名"}</Text>
            )}
            <Tag>{PLATFORM_LABELS[row.platform] || row.platform || "未知"}</Tag>
            <Tag color={row.media_type === "video" ? "purple" : "blue"}>
              {row.media_type === "video" ? "视频" : "图文"}
            </Tag>
            {!row.has_metrics ? <Tag color="orange">互动数据缺失</Tag> : null}
          </Space>
          <Space size={4} wrap>
            {(row.tags || []).map((tag) => (
              <Tag key={tag} color="geekblue">
                #{tag}
              </Tag>
            ))}
          </Space>
        </Space>
      ),
    },
    { title: "作者", dataIndex: "author_name", width: 130, render: (v: string) => v || "-" },
    {
      title: "互动",
      dataIndex: "engagement",
      width: 100,
      sorter: (a, b) => a.engagement - b.engagement,
      render: (value: number) => <Text strong>{fmt(value)}</Text>,
    },
    { title: "赞", dataIndex: "likes", width: 80, render: fmt },
    { title: "藏", dataIndex: "collects", width: 80, render: fmt },
    { title: "评", dataIndex: "comments", width: 80, render: fmt },
    { title: "转", dataIndex: "shares", width: 80, render: fmt },
    {
      title: "标题特征",
      key: "title_features",
      width: 170,
      render: (_, row) => {
        const f = row.title_features || ({} as ViralNoteItem["title_features"]);
        const flags: string[] = [];
        if (f.has_number) flags.push("数字");
        if (f.has_question) flags.push("疑问");
        if (f.has_exclaim) flags.push("感叹");
        if (f.has_emoji) flags.push("emoji");
        if (f.has_bracket) flags.push("括号");
        return (
          <Space direction="vertical" size={0}>
            <Text style={{ fontSize: 12 }}>长度 {row.title_len}</Text>
            <Space size={2} wrap>
              {flags.map((flag) => (
                <Tag key={flag} style={{ marginInlineEnd: 2 }}>
                  {flag}
                </Tag>
              ))}
            </Space>
          </Space>
        );
      },
    },
    {
      title: "发布时间",
      dataIndex: "published_at",
      width: 150,
      render: (value: string) => (value ? formatDateTime(value) : "-"),
    },
    {
      title: "操作",
      key: "actions",
      width: 110,
      render: (_, row) => (
        <Button
          size="small"
          type="primary"
          loading={draftingId === row.id}
          onClick={() => void generateDraft(row)}
        >
          生成文案
        </Button>
      ),
    },
  ];

  const tagColumns: ColumnsType<{ tag: string; count: number; avg_engagement: number }> = [
    { title: "标签", dataIndex: "tag", render: (v: string) => `#${v}` },
    { title: "出现次数", dataIndex: "count", width: 90 },
    {
      title: "平均互动",
      dataIndex: "avg_engagement",
      width: 100,
      render: (v: number) => fmt(v),
    },
  ];

  const authorColumns: ColumnsType<{ author: string; count: number; total_engagement: number; avg_engagement: number }> = [
    { title: "作者", dataIndex: "author" },
    { title: "篇数", dataIndex: "count", width: 80 },
    { title: "总互动", dataIndex: "total_engagement", width: 110, render: fmt },
    { title: "平均互动", dataIndex: "avg_engagement", width: 100, render: fmt },
  ];

  const summary = data?.summary;
  const features = data?.features;
  const maxHour = useMemo(
    () => Math.max(1, ...((features?.hours || []).map((item) => item.count) || [1])),
    [features]
  );

  return (
    <Space direction="vertical" size={16} style={{ width: "100%" }}>
      <Card
        title="爆款拆解"
        extra={
          <Space wrap>
            <Select value={platform} onChange={setPlatform} options={PLATFORM_OPTIONS} style={{ width: 130 }} />
            <Input.Search
              placeholder="关键词（标题/正文/作者）"
              value={keyword}
              onChange={(event) => setKeyword(event.target.value)}
              onSearch={() => void load()}
              allowClear
              style={{ width: 220 }}
            />
            <Select
              value={days}
              onChange={setDays}
              style={{ width: 110 }}
              options={[
                { value: 0, label: "不限时间" },
                { value: 7, label: "近 7 天" },
                { value: 30, label: "近 30 天" },
                { value: 90, label: "近 90 天" },
              ]}
            />
            <Select
              value={limit}
              onChange={setLimit}
              style={{ width: 100 }}
              options={[
                { value: 20, label: "Top 20" },
                { value: 50, label: "Top 50" },
                { value: 100, label: "Top 100" },
              ]}
            />
            <Button loading={loading} onClick={() => void load()}>
              刷新
            </Button>
          </Space>
        }
      >
        <Spin spinning={loading}>
          <Space direction="vertical" size={16} style={{ width: "100%" }}>
            <Alert
              type="info"
              showIcon
              message="按互动量（赞+藏+评+转）排序拆解高互动内容；缺失互动字段的笔记会标注「互动数据缺失」，不计入排序参考。"
            />
            <Row gutter={16}>
              <Col xs={12} md={4}>
                <Statistic title="样本笔记" value={summary?.total_notes ?? 0} />
              </Col>
              <Col xs={12} md={4}>
                <Statistic title="有互动数据" value={summary?.with_metrics ?? 0} />
              </Col>
              <Col xs={12} md={4}>
                <Statistic title="互动缺失" value={summary?.missing_metrics ?? 0} />
              </Col>
              <Col xs={12} md={4}>
                <Statistic title="总互动" value={summary?.total_engagement ?? 0} />
              </Col>
              <Col xs={12} md={4}>
                <Statistic title="平均互动" value={summary?.avg_engagement ?? 0} />
              </Col>
              <Col xs={12} md={4}>
                <Statistic title="最高互动" value={summary?.max_engagement ?? 0} />
              </Col>
            </Row>
          </Space>
        </Spin>
      </Card>

      <Card title={`爆款列表（Top ${limit}）`} loading={loading && !data}>
        <Table
          rowKey="id"
          size="small"
          columns={columns}
          dataSource={data?.items || []}
          pagination={false}
          scroll={{ x: 1250 }}
          locale={{ emptyText: "暂无数据，可调整平台/关键词/时间筛选" }}
        />
      </Card>

      <Row gutter={16}>
        <Col xs={24} lg={12}>
          <Card title="高频标签 Top 15" loading={loading && !data}>
            <Table
              rowKey="tag"
              size="small"
              columns={tagColumns}
              dataSource={features?.tags || []}
              pagination={false}
              locale={{ emptyText: "暂无标签数据" }}
            />
          </Card>
        </Col>
        <Col xs={24} lg={12}>
          <Card title="标题特征" loading={loading && !data}>
            {features ? (
              <Space direction="vertical" size={12} style={{ width: "100%" }}>
                <Row gutter={16}>
                  <Col span={6}>
                    <Statistic title="平均标题长度" value={features.title.avg_len} />
                  </Col>
                  <Col span={6}>
                    <Statistic title="含数字" value={features.title.has_number} />
                  </Col>
                  <Col span={6}>
                    <Statistic title="疑问句" value={features.title.has_question} />
                  </Col>
                  <Col span={6}>
                    <Statistic title="感叹句" value={features.title.has_exclaim} />
                  </Col>
                </Row>
                <Row gutter={16}>
                  <Col span={6}>
                    <Statistic title="含 emoji" value={features.title.has_emoji} />
                  </Col>
                  <Col span={6}>
                    <Statistic title="含括号" value={features.title.has_bracket} />
                  </Col>
                  <Col span={6}>
                    <Statistic
                      title="图文 / 视频"
                      value={`${features.media?.image?.count ?? 0} / ${features.media?.video?.count ?? 0}`}
                    />
                  </Col>
                  <Col span={6}>
                    <Statistic
                      title="视频均互动"
                      value={features.media?.video?.avg_engagement ?? 0}
                    />
                  </Col>
                </Row>
                <Table
                  rowKey="label"
                  size="small"
                  pagination={false}
                  columns={[
                    { title: "标题长度", dataIndex: "label", width: 120 },
                    { title: "篇数", dataIndex: "count" },
                  ]}
                  dataSource={features.title.buckets}
                />
              </Space>
            ) : null}
          </Card>
        </Col>
      </Row>

      <Row gutter={16}>
        <Col xs={24} lg={12}>
          <Card title="发布时段分布（0–23 点）" loading={loading && !data}>
            <div style={{ display: "flex", alignItems: "flex-end", gap: 4, height: 160 }}>
              {(features?.hours || []).map((item) => (
                <div key={item.hour} style={{ flex: 1, display: "flex", flexDirection: "column", alignItems: "center", gap: 4 }}>
                  <div
                    title={`${item.hour} 点：${item.count} 篇`}
                    style={{
                      width: "100%",
                      height: Math.max(2, (item.count / maxHour) * 120),
                      background: item.count ? "#5b5bf0" : "#e6e9f2",
                      borderRadius: 3,
                    }}
                  />
                  <span style={{ fontSize: 10, color: "#7c89a3" }}>{item.hour % 3 === 0 ? item.hour : ""}</span>
                </div>
              ))}
            </div>
          </Card>
        </Col>
        <Col xs={24} lg={12}>
          <Card title="高互动作者 Top 10" loading={loading && !data}>
            <Table
              rowKey="author"
              size="small"
              columns={authorColumns}
              dataSource={features?.authors || []}
              pagination={false}
              locale={{ emptyText: "暂无作者数据" }}
            />
          </Card>
        </Col>
      </Row>

      <Modal
        open={Boolean(generated)}
        title="AI 文案草稿"
        width={640}
        footer={
          <Space>
            <Button onClick={() => setGenerated(null)}>关闭</Button>
            <Button
              type="primary"
              onClick={() => void copyText(`${generated?.draft.title || ""}\n\n${generated?.draft.body || ""}`)}
            >
              复制文案
            </Button>
          </Space>
        }
        onCancel={() => setGenerated(null)}
      >
        {generated ? (
          <Space direction="vertical" size={10} style={{ width: "100%" }}>
            <Text type="secondary" style={{ fontSize: 12 }}>
              参考爆款：{generated.source.title || generated.source.note_id}
            </Text>
            <Text strong style={{ fontSize: 16 }}>
              {generated.draft.title || "（无标题）"}
            </Text>
            <Text style={{ whiteSpace: "pre-wrap" }}>{generated.draft.body || ""}</Text>
          </Space>
        ) : null}
      </Modal>
    </Space>
  );
}
