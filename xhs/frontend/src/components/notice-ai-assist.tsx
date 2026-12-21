import { Button, Input, Space, Typography, message } from "antd";
import { RobotOutlined } from "@ant-design/icons";
import { useState } from "react";

import { aiComposeMiniNotice } from "../lib/api";

const { Text } = Typography;

type NoticeAiAssistProps = {
  context?: string;
  currentTitle?: string;
  currentBody?: string;
  onApply: (result: { title: string; body: string }) => void;
};

export function NoticeAiAssist({
  context,
  currentTitle,
  currentBody,
  onApply,
}: NoticeAiAssistProps) {
  const [prompt, setPrompt] = useState("");
  const [loading, setLoading] = useState(false);

  const run = async () => {
    const text = prompt.trim();
    if (!text && !(currentTitle || "").trim() && !(currentBody || "").trim()) {
      message.warning("请先输入通知要点");
      return;
    }
    setLoading(true);
    try {
      const result = await aiComposeMiniNotice({
        prompt: text || "请根据当前标题和内容润色完善这条通知",
        title: (currentTitle || "").trim(),
        body: (currentBody || "").trim(),
        segment_label: context,
      });
      onApply(result);
      message.success("AI 已生成，可继续修改");
    } catch (error) {
      message.error(error instanceof Error && error.message ? error.message : "AI 生成失败");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div
      style={{
        background: "rgba(22, 119, 255, 0.06)",
        border: "1px solid rgba(22, 119, 255, 0.18)",
        borderRadius: 8,
        padding: 12,
        marginBottom: 16,
      }}
    >
      <Space direction="vertical" size={8} style={{ width: "100%" }}>
        <Space wrap size={8}>
          <RobotOutlined style={{ color: "#1677ff" }} />
          <Text strong>AI 文案助手</Text>
          <Text type="secondary" style={{ fontSize: 12 }}>
            输入想通知的内容，AI 帮你完善标题和正文
          </Text>
        </Space>
        <Input.TextArea
          rows={2}
          value={prompt}
          maxLength={1000}
          showCount
          placeholder="例如：提醒用户今日签到可领积分，语气亲切一点；或粘贴草稿让 AI 润色"
          onChange={(event) => setPrompt(event.target.value)}
        />
        <Button type="primary" ghost icon={<RobotOutlined />} loading={loading} onClick={() => void run()}>
          AI 生成 / 完善
        </Button>
      </Space>
    </div>
  );
}
