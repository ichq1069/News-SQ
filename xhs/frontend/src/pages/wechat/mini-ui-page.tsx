import { Button, Card, ColorPicker, Input, InputNumber, Select, Space, Switch, Typography, message } from "antd";
import { ReloadOutlined, SaveOutlined } from "@ant-design/icons";
import { useEffect, useState } from "react";

import { PageHeader } from "../../components/layout/app-shell";
import {
  fetchWechatAccounts,
  fetchWechatMiniCapturePolicy,
  fetchWechatMiniGroups,
  fetchWechatMiniUi,
  saveWechatMiniCapturePolicy,
  saveWechatMiniUi,
} from "../../lib/api";
import type { WechatAccount, WechatMiniCapturePolicy, WechatMiniUiConfig, WechatMiniUiTokens } from "../../types";

const { Text } = Typography;

const DEFAULT_TOKENS: WechatMiniUiTokens = {
  primary: "#1878f3",
  background: "#f8f8f8",
  surface: "#ffffff",
  ink: "#141414",
  muted: "#9c9c9c",
  line: "#ececec",
  radius: 24,
  page_x: 32,
  loading_style: "spinner",
};

const LOADING_STYLE_OPTIONS = [
  { value: "spinner", label: "圆环旋转" },
  { value: "dots", label: "三点跳动" },
  { value: "pulse", label: "呼吸圆点" },
  { value: "bars", label: "柱状跳动" },
  { value: "skeleton", label: "骨架微光" },
];

const COLOR_FIELDS: { key: keyof WechatMiniUiTokens; label: string; hint: string }[] = [
  { key: "primary", label: "品牌主色", hint: "按钮、选中态、强调文字" },
  { key: "background", label: "页面背景", hint: "页面与列表底色" },
  { key: "surface", label: "卡片背景", hint: "卡片、弹层、输入框底色" },
  { key: "ink", label: "主文字", hint: "标题与正文颜色" },
  { key: "muted", label: "辅助文字", hint: "说明、时间、占位文字" },
  { key: "line", label: "分割线", hint: "卡片描边与分割线" },
];

export function WechatMiniUiPage() {
  const [accounts, setAccounts] = useState<WechatAccount[]>([]);
  const [accountId, setAccountId] = useState<number | undefined>(undefined);
  const [enabled, setEnabled] = useState(true);
  const [tokens, setTokens] = useState<WechatMiniUiTokens>(DEFAULT_TOKENS);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [capture, setCapture] = useState<WechatMiniCapturePolicy>({ allow_reviewer: true, group_ids: [], uids: [] });
  const [captureUids, setCaptureUids] = useState("");
  const [captureGroups, setCaptureGroups] = useState<{ value: number; label: string }[]>([]);
  const [captureSaving, setCaptureSaving] = useState(false);

  useEffect(() => {
    void fetchWechatAccounts({ include_mini: true }).then(({ items }) => {
      const mini = items.filter((item) => item.account_type === "mini" && item.enabled);
      setAccounts(mini);
      if (mini[0]) setAccountId(mini[0].id);
    });
  }, []);

  useEffect(() => {
    if (!accountId) return;
    setLoading(true);
    fetchWechatMiniUi(accountId)
      .then((config: WechatMiniUiConfig) => {
        setEnabled(config.enabled);
        setTokens({ ...DEFAULT_TOKENS, ...config.tokens });
      })
      .catch((error) => message.error(error instanceof Error ? error.message : "加载界面配置失败"))
      .finally(() => setLoading(false));
    fetchWechatMiniCapturePolicy(accountId)
      .then((config) => {
        setCapture(config);
        setCaptureUids((config.uids || []).join(", "));
      })
      .catch(() => {
        setCapture({ allow_reviewer: true, group_ids: [], uids: [] });
        setCaptureUids("");
      });
    fetchWechatMiniGroups(accountId)
      .then((data) => setCaptureGroups(data.items.map((group) => ({ value: group.id, label: group.name }))))
      .catch(() => setCaptureGroups([]));
  }, [accountId]);

  const updateToken = <K extends keyof WechatMiniUiTokens>(key: K, value: WechatMiniUiTokens[K]) => {
    setTokens((current) => ({ ...current, [key]: value }));
  };

  const save = async () => {
    if (!accountId) return;
    setSaving(true);
    try {
      const config = await saveWechatMiniUi(accountId, { enabled, tokens });
      setTokens({ ...DEFAULT_TOKENS, ...config.tokens });
      message.success("界面配置已保存，小程序下次进入页面生效");
    } catch (error) {
      message.error(error instanceof Error ? error.message : "保存失败");
    } finally {
      setSaving(false);
    }
  };

  const saveCapture = async () => {
    if (!accountId) return;
    setCaptureSaving(true);
    try {
      const uids = captureUids
        .split(/[,，\s]+/)
        .map((uid) => uid.trim())
        .filter(Boolean);
      const config = await saveWechatMiniCapturePolicy(accountId, { ...capture, uids });
      setCapture(config);
      setCaptureUids((config.uids || []).join(", "));
      message.success("截屏权限已保存，小程序下次进入生效");
    } catch (error) {
      message.error(error instanceof Error ? error.message : "保存截屏权限失败");
    } finally {
      setCaptureSaving(false);
    }
  };

  return (
    <>
      <PageHeader
        eyebrow="小程序"
        title="界面配置"
        description="配置小程序主题色、圆角与页面边距，实时下发到 DIY 页面与我的页"
        action={
          <Space>
            <Select
              style={{ width: 220 }}
              placeholder="选择小程序"
              value={accountId}
              options={accounts.map((account) => ({ value: account.id, label: account.name }))}
              onChange={setAccountId}
            />
            <Button icon={<ReloadOutlined />} onClick={() => setTokens(DEFAULT_TOKENS)}>恢复默认</Button>
            <Button type="primary" icon={<SaveOutlined />} loading={saving} disabled={!accountId || loading} onClick={save}>
              保存
            </Button>
          </Space>
        }
      />
      <div style={{ display: "grid", gridTemplateColumns: "minmax(0, 1fr) minmax(320px, 420px)", gap: 16 }}>
        <Card loading={loading} title="主题变量" extra={<Space><Text type="secondary">启用</Text><Switch checked={enabled} onChange={setEnabled} /></Space>}>
          <Space direction="vertical" size={14} style={{ width: "100%" }}>
            {COLOR_FIELDS.map((field) => (
              <div key={field.key} style={{ display: "flex", alignItems: "center", gap: 12 }}>
                <div style={{ width: 96 }}>
                  <Text>{field.label}</Text>
                </div>
                <ColorPicker
                  value={tokens[field.key] as string}
                  onChange={(color) => updateToken(field.key, color.toHexString() as never)}
                  showText
                />
                <Text type="secondary" style={{ fontSize: 12 }}>{field.hint}</Text>
              </div>
            ))}
            <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
              <div style={{ width: 96 }}><Text>卡片圆角</Text></div>
              <InputNumber min={0} max={48} value={tokens.radius} onChange={(value) => updateToken("radius", Number(value || 0))} addonAfter="rpx" />
              <Text type="secondary" style={{ fontSize: 12 }}>卡片与弹层圆角</Text>
            </div>
            <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
              <div style={{ width: 96 }}><Text>页面边距</Text></div>
              <InputNumber min={12} max={48} value={tokens.page_x} onChange={(value) => updateToken("page_x", Number(value || 0))} addonAfter="rpx" />
              <Text type="secondary" style={{ fontSize: 12 }}>左右留白</Text>
            </div>
            <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
              <div style={{ width: 96 }}><Text>加载样式</Text></div>
              <Select
                style={{ width: 180 }}
                value={tokens.loading_style}
                options={LOADING_STYLE_OPTIONS}
                onChange={(value) => updateToken("loading_style", value as WechatMiniUiTokens["loading_style"])}
              />
              <Text type="secondary" style={{ fontSize: 12 }}>全部页面统一使用纯 CSS 动画</Text>
            </div>
          </Space>
        </Card>
        <Card title="效果预览">
          <div style={{ borderRadius: 12, overflow: "hidden", border: `1px solid ${tokens.line}` }}>
            <div style={{ background: tokens.background, padding: tokens.page_x, minHeight: 320 }}>
              <div style={{ color: tokens.ink, fontWeight: 600, marginBottom: 4 }}>我的相册</div>
              <div style={{ color: tokens.muted, fontSize: 12, marginBottom: 16 }}>共 12 个相册</div>
              <div style={{ background: tokens.surface, borderRadius: tokens.radius, border: `1px solid ${tokens.line}`, padding: 16, marginBottom: 12 }}>
                <div style={{ color: tokens.ink, fontWeight: 600 }}>卡片标题</div>
                <div style={{ color: tokens.muted, fontSize: 12, marginTop: 4 }}>这里是卡片说明文字，用于展示辅助色效果。</div>
                <div style={{ marginTop: 12 }}>
                  <span style={{ display: "inline-block", background: tokens.primary, color: "#ffffff", borderRadius: 999, padding: "6px 16px", fontSize: 12 }}>主要按钮</span>
                </div>
              </div>
              <div style={{ background: tokens.surface, borderRadius: tokens.radius, border: `1px solid ${tokens.line}`, padding: 16 }}>
                <div style={{ color: tokens.ink }}>分割线示例</div>
                <div style={{ height: 1, background: tokens.line, margin: "10px 0" }} />
                <div style={{ color: tokens.muted, fontSize: 12 }}>辅助文字</div>
              </div>
            </div>
          </div>
          <Text type="secondary" style={{ display: "block", marginTop: 12, fontSize: 12 }}>
            深色模式下沿用小程序原生深色配色，这里的变量只作用于浅色模式。
          </Text>
        </Card>
      </div>
      <Card
        style={{ marginTop: 16 }}
        title="截屏权限"
        extra={<Button type="primary" loading={captureSaving} disabled={!accountId} onClick={() => void saveCapture()}>保存截屏权限</Button>}
      >
        <Space direction="vertical" size={14} style={{ width: "100%" }}>
          <Text type="secondary">
            默认禁止截屏与录屏。管理员、指定用户和指定用户组成员可放开截屏；白名单外用户仍会触发安全提示。
          </Text>
          <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
            <div style={{ width: 140 }}><Text>小程序管理员</Text></div>
            <Switch checked={capture.allow_reviewer} onChange={(checked) => setCapture((current) => ({ ...current, allow_reviewer: checked }))} />
            <Text type="secondary" style={{ fontSize: 12 }}>审核员账号始终允许截屏</Text>
          </div>
          <div>
            <div style={{ marginBottom: 6 }}><Text>指定用户组</Text></div>
            <Select
              mode="multiple"
              allowClear
              style={{ width: "100%" }}
              placeholder="选择允许截屏的用户组"
              value={capture.group_ids}
              options={captureGroups}
              onChange={(groupIds) => setCapture((current) => ({ ...current, group_ids: groupIds }))}
            />
          </div>
          <div>
            <div style={{ marginBottom: 6 }}><Text>指定用户 UID</Text></div>
            <Input.TextArea
              rows={2}
              value={captureUids}
              placeholder="多个 UID 用逗号或空格分隔"
              onChange={(event) => setCaptureUids(event.target.value)}
            />
          </div>
        </Space>
      </Card>
    </>
  );
}
