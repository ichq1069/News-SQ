import { Button, Card, ColorPicker, Input, InputNumber, Select, Space, Switch, Tag, Typography, message } from "antd";
import { ReloadOutlined, SaveOutlined } from "@ant-design/icons";
import { useEffect, useState } from "react";
import type { Dispatch, SetStateAction } from "react";

import { PageHeader } from "../../components/layout/app-shell";
import {
  fetchWechatAccounts,
  fetchWechatAlbumBindings,
  fetchWechatMiniAlbumImageDetail,
  fetchWechatMiniCapturePolicy,
  fetchWechatMiniGroups,
  fetchWechatMiniImageDetail,
  fetchWechatMiniImageDetailStats,
  fetchWechatMiniUi,
  resetWechatMiniAlbumImageDetail,
  saveWechatMiniAlbumImageDetail,
  saveWechatMiniCapturePolicy,
  saveWechatMiniImageDetail,
  saveWechatMiniUi,
} from "../../lib/api";
import type {
  WechatAccount,
  WechatAlbumBinding,
  WechatMiniCapturePolicy,
  WechatMiniImageDetailFieldDef,
  WechatMiniImageDetailFields,
  WechatMiniImageDetailStats,
  WechatMiniUiConfig,
  WechatMiniUiTokens,
} from "../../types";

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
  const [detailEnabled, setDetailEnabled] = useState(true);
  const [detailDefs, setDetailDefs] = useState<WechatMiniImageDetailFieldDef[]>([]);
  const [detailFields, setDetailFields] = useState<WechatMiniImageDetailFields>({});
  const [detailSaving, setDetailSaving] = useState(false);
  const [bindings, setBindings] = useState<WechatAlbumBinding[]>([]);
  const [albumId, setAlbumId] = useState<number | undefined>(undefined);
  const [albumFields, setAlbumFields] = useState<WechatMiniImageDetailFields>({});
  const [albumOverrideCount, setAlbumOverrideCount] = useState(0);
  const [albumSaving, setAlbumSaving] = useState(false);
  const [stats, setStats] = useState<WechatMiniImageDetailStats | null>(null);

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
    fetchWechatMiniImageDetail(accountId)
      .then((data) => {
        setDetailEnabled(data.config.enabled);
        setDetailDefs(data.defs || []);
        setDetailFields(data.config.fields || {});
      })
      .catch(() => {
        setDetailDefs([]);
        setDetailFields({});
      });
    fetchWechatAlbumBindings({ account_id: accountId })
      .then((data) => {
        setBindings(data.items);
        if (data.items[0]) setAlbumId(data.items[0].id);
      })
      .catch(() => setBindings([]));
    fetchWechatMiniImageDetailStats(accountId, { days: 30 })
      .then(setStats)
      .catch(() => setStats(null));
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

  useEffect(() => {
    if (!accountId || !albumId) return;
    fetchWechatMiniAlbumImageDetail(accountId, albumId)
      .then((data) => {
        setAlbumFields(data.fields || {});
        setAlbumOverrideCount(Object.keys(data.override || {}).length);
      })
      .catch(() => message.error("加载相册覆盖配置失败"));
  }, [accountId, albumId]);

  const updateField = (
    setter: Dispatch<SetStateAction<WechatMiniImageDetailFields>>,
    key: string,
    patch: Partial<WechatMiniImageDetailFields[string]>
  ) => {
    setter((current) => ({
      ...current,
      [key]: { ...(current[key] || { enabled: true, copyable: false, groups: [], uids: [] }), ...patch },
    }));
  };

  const saveDetail = async () => {
    if (!accountId) return;
    setDetailSaving(true);
    try {
      const config = await saveWechatMiniImageDetail(accountId, { enabled: detailEnabled, fields: detailFields });
      setDetailFields(config.fields);
      message.success("图片详情字段已保存");
    } catch (error) {
      message.error(error instanceof Error ? error.message : "保存失败");
    } finally {
      setDetailSaving(false);
    }
  };

  const saveAlbumDetail = async () => {
    if (!accountId || !albumId) return;
    const normalize = (value?: WechatMiniImageDetailFields[string]) => ({
      enabled: value?.enabled ?? true,
      copyable: value?.copyable ?? false,
      groups: [...(value?.groups || [])].sort((a, b) => a - b),
      uids: [...(value?.uids || [])].sort(),
    });
    const changed: WechatMiniImageDetailFields = {};
    Object.keys(albumFields).forEach((key) => {
      if (JSON.stringify(normalize(albumFields[key])) !== JSON.stringify(normalize(detailFields[key]))) {
        changed[key] = albumFields[key];
      }
    });
    if (!Object.keys(changed).length) {
      message.info("当前相册与账户默认一致，无需覆盖");
      return;
    }
    setAlbumSaving(true);
    try {
      const data = await saveWechatMiniAlbumImageDetail(accountId, albumId, changed);
      setAlbumFields(data.fields);
      setAlbumOverrideCount(Object.keys(data.override || {}).length);
      message.success("相册覆盖已保存");
    } catch (error) {
      message.error(error instanceof Error ? error.message : "保存失败");
    } finally {
      setAlbumSaving(false);
    }
  };

  const resetAlbumDetail = async () => {
    if (!accountId || !albumId) return;
    setAlbumSaving(true);
    try {
      const data = await resetWechatMiniAlbumImageDetail(accountId, albumId);
      setAlbumFields(data.fields);
      setAlbumOverrideCount(0);
      message.success("已恢复为账户默认");
    } catch (error) {
      message.error(error instanceof Error ? error.message : "重置失败");
    } finally {
      setAlbumSaving(false);
    }
  };

  const renderFieldRules = (
    defs: WechatMiniImageDetailFieldDef[],
    fields: WechatMiniImageDetailFields,
    setter: Dispatch<SetStateAction<WechatMiniImageDetailFields>>,
    groupOptions: { value: number; label: string }[]
  ) => (
    <Space direction="vertical" size={10} style={{ width: "100%" }}>
      {defs.map((def) => {
        const cfg = fields[def.key] || { enabled: true, copyable: false, groups: [], uids: [] };
        return (
          <div key={def.key} style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 10, padding: "8px 0", borderBottom: "1px solid #f0f0f0" }}>
            <div style={{ width: 96 }}><Text strong>{def.label}</Text></div>
            <Space size={6}>
              <Text type="secondary" style={{ fontSize: 12 }}>显示</Text>
              <Switch size="small" checked={cfg.enabled} onChange={(checked) => updateField(setter, def.key, { enabled: checked })} />
            </Space>
            <Space size={6}>
              <Text type="secondary" style={{ fontSize: 12 }}>可复制</Text>
              <Switch
                size="small"
                checked={cfg.copyable}
                disabled={!["name", "image_id", "source_url"].includes(def.key)}
                onChange={(checked) => updateField(setter, def.key, { copyable: checked })}
              />
            </Space>
            <Select
              mode="multiple"
              allowClear
              size="small"
              style={{ minWidth: 200, flex: 1 }}
              placeholder="指定可见用户组（留空=所有人）"
              value={cfg.groups}
              options={groupOptions}
              onChange={(groups) => updateField(setter, def.key, { groups })}
            />
            <Input
              size="small"
              style={{ width: 200 }}
              placeholder="指定 UID，逗号分隔"
              value={(cfg.uids || []).join(",")}
              onChange={(event) =>
                updateField(setter, def.key, {
                  uids: event.target.value.split(/[,，\s]+/).map((uid) => uid.trim()).filter(Boolean),
                })
              }
            />
          </div>
        );
      })}
    </Space>
  );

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
      <Card
        style={{ marginTop: 16 }}
        title="图片详情字段（账户默认）"
        extra={
          <Space>
            <Text type="secondary">启用详情</Text>
            <Switch checked={detailEnabled} onChange={setDetailEnabled} />
            <Button type="primary" icon={<SaveOutlined />} loading={detailSaving} disabled={!accountId} onClick={() => void saveDetail()}>
              保存默认配置
            </Button>
          </Space>
        }
      >
        <Space direction="vertical" size={12} style={{ width: "100%" }}>
          <Text type="secondary">
            控制相册大图详情面板展示哪些字段、是否可复制，以及按用户组/指定 UID 分群可见。取值为空表示所有用户可见；填写后仅命中用户组或 UID 的用户可见。
          </Text>
          {detailDefs.length ? (
            renderFieldRules(detailDefs, detailFields, setDetailFields, captureGroups)
          ) : (
            <Text type="secondary">暂无字段定义</Text>
          )}
        </Space>
      </Card>
      <Card
        style={{ marginTop: 16 }}
        title="相册字段覆盖"
        extra={
          <Space>
            <Select
              style={{ width: 240 }}
              placeholder="选择相册"
              value={albumId}
              options={bindings.map((item) => ({ value: item.id, label: item.album_name || item.album_id }))}
              onChange={setAlbumId}
            />
            <Tag color={albumOverrideCount ? "blue" : "default"}>
              {albumOverrideCount ? `已覆盖 ${albumOverrideCount} 个字段` : "跟随账户默认"}
            </Tag>
            <Button type="primary" loading={albumSaving} disabled={!albumId} onClick={() => void saveAlbumDetail()}>
              保存覆盖
            </Button>
            <Button loading={albumSaving} disabled={!albumId || !albumOverrideCount} onClick={() => void resetAlbumDetail()}>
              恢复默认
            </Button>
          </Space>
        }
      >
        {albumId ? (
          <Space direction="vertical" size={12} style={{ width: "100%" }}>
            <Text type="secondary">
              下方为当前相册的生效配置。保存后会记录与账户默认不同的字段，用于单独覆盖该相册；恢复默认会清除全部覆盖。
            </Text>
            {detailDefs.length ? (
              renderFieldRules(detailDefs, albumFields, setAlbumFields, captureGroups)
            ) : (
              <Text type="secondary">暂无字段定义</Text>
            )}
          </Space>
        ) : (
          <Text type="secondary">请选择要配置的相册</Text>
        )}
      </Card>
      <Card
        style={{ marginTop: 16 }}
        title="原图下载统计"
        extra={<Button icon={<ReloadOutlined />} onClick={() => { if (accountId) void fetchWechatMiniImageDetailStats(accountId, { days: 30 }).then(setStats); }}>刷新</Button>}
      >
        {stats ? (
          <Space direction="vertical" size={10} style={{ width: "100%" }}>
            <Space size={24}>
              <Text>近 30 天下载 <Text strong>{stats.total}</Text> 次</Text>
              <Text>下载用户 <Text strong>{stats.user_total}</Text> 人</Text>
            </Space>
            <div>
              <Text type="secondary">按用户组：</Text>
              {stats.by_group.length ? (
                <Space wrap style={{ marginLeft: 8 }}>
                  {stats.by_group.map((row) => (
                    <Tag key={row.group_id} color="blue">{row.name} · {row.count}</Tag>
                  ))}
                </Space>
              ) : (
                <Text type="secondary">暂无数据</Text>
              )}
            </div>
            <div>
              <Text type="secondary">下载最多的图片：</Text>
              {stats.by_image.length ? (
                <Space wrap style={{ marginLeft: 8 }}>
                  {stats.by_image.slice(0, 8).map((row) => (
                    <Tag key={row.image_id}>{row.image_id} · {row.count}</Tag>
                  ))}
                </Space>
              ) : (
                <Text type="secondary">暂无数据</Text>
              )}
            </div>
          </Space>
        ) : (
          <Text type="secondary">暂无下载数据</Text>
        )}
      </Card>
    </>
  );
}
