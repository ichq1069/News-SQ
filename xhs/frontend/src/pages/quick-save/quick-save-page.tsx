import { useState } from "react";
import type { ClipboardEvent } from "react";
import { Alert, Button, Card, Col, Empty, Image, Input, message, Row, Space, Spin, Switch, Tag, Typography } from "antd";
import {
  ClearOutlined,
  CloudDownloadOutlined,
  LinkOutlined,
  SnippetsOutlined,
  ThunderboltOutlined,
} from "@ant-design/icons";
import { useNavigate } from "react-router-dom";

import { PageHeader } from "../../components/layout/app-shell";
import { quickSaveLink } from "../../lib/api";
import type { QuickSaveResult, QuickSaveResponse } from "../../types";

const { Text, Paragraph } = Typography;
const { TextArea } = Input;

const EXAMPLE_TEXT =
  "多跑步，不烧心 https://xhslink.cn/o/4w5PMayTFDK 先复制一下文字，再到【小红书】打开看笔记。";

const STATUS_META: Record<string, { label: string; color: string }> = {
  saved: { label: "已保存", color: "green" },
  exists: { label: "已存在", color: "gold" },
  queued: { label: "已入队", color: "blue" },
  error: { label: "失败", color: "red" },
  unsupported: { label: "不支持", color: "red" },
  resolved: { label: "已解析", color: "default" },
};

const PLATFORM_COLORS: Record<string, string> = {
  xhs: "red",
  douyin: "magenta",
  weibo: "orange",
  x: "default",
  ins: "purple",
};

export function QuickSavePage() {
  const [text, setText] = useState("");
  const [saving, setSaving] = useState(false);
  const [autoSave, setAutoSave] = useState(true);
  const [response, setResponse] = useState<QuickSaveResponse | null>(null);
  const navigate = useNavigate();

  const submit = async (value?: string) => {
    const content = (value ?? text).trim();
    if (!content) {
      message.warning("请先粘贴分享文本或链接");
      return;
    }
    setSaving(true);
    try {
      const r = await quickSaveLink(content);
      setResponse(r);
      if (!r.results.length) {
        message.warning(r.message || "没有识别到支持的链接");
        return;
      }
      if (r.failed > 0) message.warning(`处理完成：成功 ${r.saved}，已存在 ${r.skipped}，失败 ${r.failed}`);
      else if (r.saved > 0) message.success(`已保存 ${r.saved} 条内容`);
      else message.info(`链接均已处理：已存在 ${r.skipped} 条`);
    } catch (e) {
      message.error(e instanceof Error ? e.message : "保存失败");
    } finally {
      setSaving(false);
    }
  };

  const handlePaste = (event: ClipboardEvent<HTMLTextAreaElement>) => {
    const pasted = event.clipboardData.getData("text");
    if (!pasted.trim()) return;
    event.preventDefault();
    const next = text.trim() ? `${text.trim()}\n${pasted.trim()}` : pasted.trim();
    setText(next);
    if (autoSave) {
      window.setTimeout(() => void submit(pasted), 60);
    }
  };

  const pasteFromClipboard = async () => {
    try {
      const clipboard = await navigator.clipboard.readText();
      if (!clipboard.trim()) {
        message.warning("剪贴板为空");
        return;
      }
      setText(clipboard);
      if (autoSave) void submit(clipboard);
    } catch {
      message.warning("浏览器未授权读取剪贴板，请直接在输入框内粘贴");
    }
  };

  const resultCard = (r: QuickSaveResult, index: number) => {
    const meta = STATUS_META[r.status] || STATUS_META.error;
    return (
      <Card key={`${r.resolved_url}-${index}`} size="small" style={{ marginBottom: 12 }}>
        <Row gutter={16} align="top">
          {r.cover_url ? (
            <Col flex="96px">
              <Image src={r.cover_url} width={88} height={88} style={{ objectFit: "cover", borderRadius: 8 }} preview={false} />
            </Col>
          ) : null}
          <Col flex="auto" style={{ minWidth: 0 }}>
            <Space wrap size={[6, 6]} style={{ marginBottom: 6 }}>
              <Tag color={PLATFORM_COLORS[r.platform] || "blue"}>{r.platform_label}</Tag>
              <Tag color={meta.color}>{meta.label}</Tag>
              {r.account?.nickname ? <Tag>账号：{r.account.nickname}</Tag> : null}
              {r.note_id ? <Text type="secondary" style={{ fontSize: 12 }}>ID {r.note_id}</Text> : null}
            </Space>
            <Paragraph strong ellipsis={{ rows: 2 }} style={{ marginBottom: 4 }}>
              {r.title || r.message || "已识别链接"}
            </Paragraph>
            {r.author_name ? <Text type="secondary" style={{ display: "block", marginBottom: 4 }}>作者：{r.author_name}</Text> : null}
            {r.error ? <Alert type="error" showIcon message={r.error} style={{ marginTop: 8 }} /> : null}
            {!r.error && r.message ? <Text type="secondary" style={{ fontSize: 12 }}>{r.message}</Text> : null}
            <div style={{ marginTop: 8 }}>
              <Text type="secondary" style={{ fontSize: 11, wordBreak: "break-all" }}>{r.resolved_url}</Text>
            </div>
          </Col>
        </Row>
      </Card>
    );
  };

  return (
    <div>
      <PageHeader
        eyebrow="QUICK SAVE"
        title="链接速存"
        description="把平台分享文本整段粘进来，自动提取链接、还原短链、识别平台并保存到内容库。"
        action={
          <Space>
            <Text type="secondary">粘贴后自动保存</Text>
            <Switch checked={autoSave} onChange={setAutoSave} />
          </Space>
        }
      />

      <Row gutter={[16, 16]}>
        <Col xs={24} lg={15}>
          <Card
            title={<Space><LinkOutlined /><span>粘贴分享内容</span></Space>}
            extra={<Button size="small" type="link" onClick={() => { setText(""); setResponse(null); }} icon={<ClearOutlined />}>清空</Button>}
          >
            <TextArea
              value={text}
              onChange={(e) => setText(e.target.value)}
              onPaste={handlePaste}
              onKeyDown={(e) => {
                if ((e.metaKey || e.ctrlKey) && e.key === "Enter") void submit();
              }}
              placeholder={"例如：\n多跑步，不烧心 https://xhslink.cn/o/4w5PMayTFDK 先复制一下文字，再到【小红书】打开看笔记。"}
              autoSize={{ minRows: 6, maxRows: 12 }}
              style={{ fontSize: 14, lineHeight: 1.8 }}
            />
            <Space wrap style={{ marginTop: 12 }}>
              <Button type="primary" icon={<ThunderboltOutlined />} loading={saving} onClick={() => void submit()}>
                立即保存
              </Button>
              <Button icon={<SnippetsOutlined />} onClick={() => void pasteFromClipboard()} disabled={saving}>
                读取剪贴板并保存
              </Button>
              <Button type="link" onClick={() => setText(EXAMPLE_TEXT)} disabled={saving}>填入示例</Button>
              <Text type="secondary" style={{ fontSize: 12 }}>Ctrl / Cmd + Enter 快捷提交</Text>
            </Space>
            {saving ? (
              <Alert
                style={{ marginTop: 12 }}
                type="info"
                showIcon
                icon={<Spin size="small" />}
                message="正在解析链接并抓取保存，图片较多时最长约 1 分钟，请稍候。"
              />
            ) : null}
          </Card>

          {response ? (
            <Card
              style={{ marginTop: 16 }}
              title={`处理结果（${response.total} 条）`}
              extra={
                <Space wrap size={4}>
                  <Tag color="green">成功 {response.saved}</Tag>
                  <Tag color="gold">已存在 {response.skipped}</Tag>
                  <Tag color={response.failed ? "red" : "default"}>失败 {response.failed}</Tag>
                  <Button size="small" type="link" onClick={() => navigate("/platforms/xhs/library")}>查看内容库</Button>
                </Space>
              }
            >
              {response.results.length ? response.results.map(resultCard) : <Empty description={response.message || "没有识别到链接"} />}
            </Card>
          ) : null}
        </Col>

        <Col xs={24} lg={9}>
          <Card title="支持的分享链接" size="small">
            <Space direction="vertical" size={10} style={{ width: "100%" }}>
              <div><Tag color="red">小红书</Tag><Text type="secondary">xhslink.cn / xhslink.com / xiaohongshu.com</Text></div>
              <div><Tag color="magenta">抖音</Tag><Text type="secondary">v.douyin.com / douyin.com</Text></div>
              <div><Tag color="orange">微博</Tag><Text type="secondary">t.cn / weibo.com / m.weibo.cn</Text></div>
              <div><Tag>X</Tag><Text type="secondary">t.co / x.com / twitter.com</Text></div>
              <div><Tag color="purple">Instagram</Tag><Text type="secondary">instagram.com 分享链接</Text></div>
            </Space>
            <Alert
              style={{ marginTop: 16 }}
              type="info"
              showIcon
              message="会自动忽略“先复制文字再到 App 打开”等非链接内容"
              description="只保留受支持平台的链接；同一条链接的短链与长链会自动去重。账号过期时自动顺延到下一个可用账号。"
            />
          </Card>

          <Card title="工作方式" size="small" style={{ marginTop: 16 }}>
            <Space direction="vertical" size={8}>
              <Text><ThunderboltOutlined /> 粘贴即触发：识别到链接直接开始保存</Text>
              <Text><LinkOutlined /> 短链还原：跟随平台跳转得到真实作品地址</Text>
              <Text><CloudDownloadOutlined /> 抓取入库：正文、作者、图片下载并进入库存流程</Text>
            </Space>
          </Card>
        </Col>
      </Row>
    </div>
  );
}
