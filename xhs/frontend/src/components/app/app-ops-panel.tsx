import {
  Button,
  Card,
  Form,
  Input,
  InputNumber,
  Modal,
  Popconfirm,
  Select,
  Space,
  Switch,
  Table,
  Tag,
  Typography,
  Upload,
  message,
} from "antd";
import { UploadOutlined } from "@ant-design/icons";
import { useEffect, useState } from "react";

import {
  createAdminAppNotice,
  deleteAdminAppNotice,
  fetchAdminAppNotices,
  fetchAdminAppSplash,
  saveAdminAppSplash,
  updateAdminAppNotice,
  uploadAdminAppSplash,
  type AppNoticeItem,
} from "../../lib/api";

const PAGE_OPTIONS = [
  { value: "", label: "不指定（弹窗=每次启动）" },
  { value: "home", label: "首页 home" },
  { value: "album_list", label: "相册列表 album_list" },
  { value: "album_detail", label: "相册详情 album_detail" },
  { value: "image_viewer", label: "看图页 image_viewer" },
  { value: "mine", label: "我的 mine" },
  { value: "notices", label: "消息中心 notices" },
  { value: "privileges", label: "我的权益 privileges" },
];

const TRIGGER_OPTIONS = [
  { value: "", label: "不指定" },
  { value: "app_launch", label: "冷启动 app_launch" },
  { value: "app_foreground", label: "回到前台 app_foreground" },
  { value: "login", label: "登录成功 login" },
  { value: "first_open_after_update", label: "升级后首开 first_open_after_update" },
  { value: "album_list_view", label: "打开相册列表 album_list_view" },
  { value: "image_view", label: "看大图 image_view" },
  { value: "unlock", label: "解锁成功 unlock" },
  { value: "unlock_qr", label: "发起扫码解锁 unlock_qr" },
  { value: "download_image", label: "保存原图 download_image" },
  { value: "copy_link", label: "复制链接 copy_link" },
  { value: "quota_exhausted", label: "额度用尽 quota_exhausted" },
  { value: "ad_fail", label: "广告失败 ad_fail" },
  { value: "new_user", label: "新用户 new_user" },
  { value: "inactive_return", label: "沉默回流 inactive_return" },
];

const MODE_OPTIONS = [
  { value: "popup", label: "全局弹窗 popup" },
  { value: "page", label: "页面提示 page" },
  { value: "trigger", label: "机制触发 trigger" },
];

const FREQ_OPTIONS = [
  { value: "once", label: "只弹一次 once" },
  { value: "daily", label: "每天一次 daily" },
  { value: "always", label: "每次都弹 always" },
];

const MODE_COLOR: Record<string, string> = { popup: "blue", page: "green", trigger: "purple" };

export function AppOpsPanel() {
  const [splashUrl, setSplashUrl] = useState("");
  const [splashEnabled, setSplashEnabled] = useState(false);
  const [splashSeconds, setSplashSeconds] = useState(2);
  const [savingSplash, setSavingSplash] = useState(false);
  const [notices, setNotices] = useState<AppNoticeItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [editing, setEditing] = useState<AppNoticeItem | null>(null);
  const [editorOpen, setEditorOpen] = useState(false);
  const [form] = Form.useForm();

  const loadSplash = async () => {
    try {
      const data = await fetchAdminAppSplash();
      setSplashUrl(data.splash_url || "");
      setSplashEnabled(Boolean(data.splash_enabled));
      setSplashSeconds(Number(data.splash_seconds ?? 2));
    } catch {
      message.error("读取启动页配置失败");
    }
  };

  const loadNotices = async () => {
    setLoading(true);
    try {
      const data = await fetchAdminAppNotices();
      setNotices(data.items || []);
    } catch {
      message.error("读取通知列表失败");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadSplash();
    void loadNotices();
  }, []);

  const onSaveSplash = async () => {
    setSavingSplash(true);
    try {
      const data = await saveAdminAppSplash({
        splash_url: splashUrl.trim(),
        splash_enabled: splashEnabled,
        splash_seconds: splashSeconds,
      });
      setSplashUrl(data.splash_url || "");
      setSplashEnabled(Boolean(data.splash_enabled));
      setSplashSeconds(Number(data.splash_seconds ?? splashSeconds));
      message.success("启动页配置已保存");
    } catch {
      message.error("保存失败");
    } finally {
      setSavingSplash(false);
    }
  };

  const onUpload = async (file: File) => {
    try {
      const data = await uploadAdminAppSplash(file);
      setSplashUrl(data.splash_url || "");
      setSplashEnabled(Boolean(data.splash_enabled));
      message.success("图片已上传并启用");
    } catch {
      message.error("上传失败");
    }
  };

  const openEditor = (row?: AppNoticeItem) => {
    setEditing(row || null);
    form.setFieldsValue(
      row || {
        title: "",
        body: "",
        image_url: "",
        action_label: "",
        action_url: "",
        display_mode: "popup",
        page_key: "",
        trigger_key: "",
        freq: "once",
        active: true,
      }
    );
    setEditorOpen(true);
  };

  const onSubmitNotice = async () => {
    const values = await form.validateFields();
    try {
      if (editing) {
        await updateAdminAppNotice(editing.id, values);
        message.success("通知已更新");
      } else {
        await createAdminAppNotice(values);
        message.success("通知已创建");
      }
      setEditorOpen(false);
      await loadNotices();
    } catch {
      message.error("保存失败");
    }
  };

  const onDelete = async (id: number) => {
    try {
      await deleteAdminAppNotice(id);
      message.success("已删除");
      await loadNotices();
    } catch {
      message.error("删除失败");
    }
  };

  return (
    <>
      <Card
        title="开屏图 / 启动页"
        extra={<Tag color={splashEnabled ? "green" : "default"}>{splashEnabled ? "已启用" : "未启用"}</Tag>}
      >
        <Space direction="vertical" style={{ width: "100%" }} size={12}>
          <Typography.Text type="secondary">
            支持上传图片或填写 URL；App 冷启动时拉取并显示约 1.6 秒，未启用或拉取失败会直接进首页。
          </Typography.Text>
          <Space align="center" wrap>
            <Switch checked={splashEnabled} onChange={setSplashEnabled} checkedChildren="启用" unCheckedChildren="停用" />
            <Space size={4}>
              <span style={{ color: "rgba(255,255,255,0.65)" }}>停留</span>
              <InputNumber
                min={0}
                max={15}
                step={1}
                style={{ width: 80 }}
                value={splashSeconds}
                onChange={(value) => setSplashSeconds(Number(value ?? 0))}
              />
              <span style={{ color: "rgba(255,255,255,0.65)" }}>秒</span>
            </Space>
            <Input
              style={{ width: 480, maxWidth: "100%" }}
              placeholder="https://... 或 /uploads/app/xxx.png"
              value={splashUrl}
              onChange={(event) => setSplashUrl(event.target.value)}
            />
            <Button type="primary" loading={savingSplash} onClick={onSaveSplash}>
              保存
            </Button>
            <Upload
              accept="image/*"
              showUploadList={false}
              beforeUpload={(file) => {
                void onUpload(file);
                return false;
              }}
            >
              <Button icon={<UploadOutlined />}>上传图片</Button>
            </Upload>
          </Space>
          {splashUrl ? (
            <img
              src={splashUrl}
              alt="启动页预览"
              style={{ maxWidth: 200, maxHeight: 340, borderRadius: 12, border: "1px solid #eee" }}
            />
          ) : null}
        </Space>
      </Card>

      <Card
        title="App 内通知"
        extra={
          <Button type="primary" onClick={() => openEditor()}>
            新建通知
          </Button>
        }
      >
        <Table<AppNoticeItem>
          rowKey="id"
          size="small"
          loading={loading}
          dataSource={notices}
          pagination={{ pageSize: 8 }}
          columns={[
            { title: "ID", dataIndex: "id", width: 56 },
            { title: "标题", dataIndex: "title", width: 160, ellipsis: true },
            {
              title: "投放方式",
              dataIndex: "display_mode",
              width: 210,
              render: (_: string, row) => (
                <Space size={4} wrap>
                  <Tag color={MODE_COLOR[row.display_mode] || "default"}>{row.display_mode}</Tag>
                  {row.display_mode === "page" ? <Tag>{row.page_key || "-"}</Tag> : null}
                  {row.display_mode === "trigger" ? <Tag>{row.trigger_key || "-"}</Tag> : null}
                  {row.display_mode === "popup" ? <Tag>{row.page_key || "全局"}</Tag> : null}
                </Space>
              ),
            },
            { title: "频次", dataIndex: "freq", width: 80 },
            {
              title: "状态",
              dataIndex: "active",
              width: 70,
              render: (active: boolean) => <Tag color={active ? "success" : "default"}>{active ? "启用" : "停用"}</Tag>,
            },
            { title: "创建时间", dataIndex: "created_at", width: 150 },
            {
              title: "操作",
              key: "op",
              width: 120,
              render: (_: unknown, row) => (
                <Space size={4}>
                  <Button size="small" type="link" onClick={() => openEditor(row)}>
                    编辑
                  </Button>
                  <Popconfirm title="删除这条通知？" onConfirm={() => onDelete(row.id)}>
                    <Button size="small" type="link" danger>
                      删除
                    </Button>
                  </Popconfirm>
                </Space>
              ),
            },
          ]}
        />
      </Card>

      <Modal
        title={editing ? "编辑通知" : "新建通知"}
        open={editorOpen}
        onOk={onSubmitNotice}
        onCancel={() => setEditorOpen(false)}
        okText="保存"
        cancelText="取消"
        width={640}
      >
        <Form form={form} layout="vertical">
          <Form.Item name="title" label="标题" rules={[{ required: true, message: "请填写标题" }]}>
            <Input maxLength={120} />
          </Form.Item>
          <Form.Item name="body" label="正文">
            <Input.TextArea rows={3} />
          </Form.Item>
          <Form.Item name="image_url" label="图片 URL（可选）">
            <Input placeholder="https://..." />
          </Form.Item>
          <Space.Compact>
            <Form.Item name="action_label" label="按钮文字（可选）" style={{ width: 220, marginRight: 12 }}>
              <Input placeholder="例如：去看看" />
            </Form.Item>
            <Form.Item name="action_url" label="按钮跳转 URL（可选）" style={{ width: 360 }}>
              <Input placeholder="https://..." />
            </Form.Item>
          </Space.Compact>
          <Space.Compact>
            <Form.Item name="display_mode" label="投放方式" style={{ width: 200, marginRight: 12 }}>
              <Select options={MODE_OPTIONS} />
            </Form.Item>
            <Form.Item name="page_key" label="页面（popup/page）" style={{ width: 210, marginRight: 12 }}>
              <Select options={PAGE_OPTIONS} allowClear />
            </Form.Item>
            <Form.Item name="trigger_key" label="触发点（trigger）" style={{ width: 230 }}>
              <Select options={TRIGGER_OPTIONS} allowClear />
            </Form.Item>
          </Space.Compact>
          <Space.Compact>
            <Form.Item name="freq" label="频次" style={{ width: 160, marginRight: 12 }}>
              <Select options={FREQ_OPTIONS} />
            </Form.Item>
            <Form.Item name="active" label="启用" valuePropName="checked">
              <Switch />
            </Form.Item>
          </Space.Compact>
        </Form>
      </Modal>
    </>
  );
}
