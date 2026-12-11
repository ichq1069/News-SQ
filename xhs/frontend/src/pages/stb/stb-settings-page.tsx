import { useEffect, useRef, useState } from "react";
import { Avatar, Button, Card, Form, Input, Space, Tabs, Typography, message } from "antd";
import { LockOutlined, MailOutlined, UserOutlined } from "@ant-design/icons";
import { fetchQtbStbSessionToken } from "../../lib/api";
import { stbErrorMessage, stbHttp } from "../../lib/stb-api";

const { Text } = Typography;

type StbProfile = {
  _id: string;
  username?: string;
  avatar?: string;
  email?: string;
};

function absoluteUrl(value?: string): string {
  if (!value) return "";
  if (/^https?:\/\//.test(value)) return value;
  return `${window.location.origin}${value}`;
}

export function StbSettingsPage() {
  const [profile, setProfile] = useState<StbProfile | null>(null);
  const [loading, setLoading] = useState(false);
  const [passwordForm] = Form.useForm();
  const [emailForm] = Form.useForm();
  const [countdown, setCountdown] = useState(0);
  const avatarInputRef = useRef<HTMLInputElement>(null);

  const loadProfile = async () => {
    try {
      const data = await fetchQtbStbSessionToken();
      setProfile(data.user as StbProfile);
    } catch (error) {
      message.error(stbErrorMessage(error, "获取 STB 账号信息失败"));
    }
  };

  useEffect(() => {
    void loadProfile();
  }, []);

  useEffect(() => {
    if (countdown <= 0) return;
    const timer = setInterval(() => setCountdown((value) => value - 1), 1000);
    return () => clearInterval(timer);
  }, [countdown]);

  const uploadAvatar = async (file: File) => {
    if (!file.type.startsWith("image/")) {
      message.error("只能上传图片文件!");
      return;
    }
    if (file.size / 1024 / 1024 >= 2) {
      message.error("图片大小不能超过 2MB!");
      return;
    }
    setLoading(true);
    try {
      const formData = new FormData();
      formData.append("image", file);
      const { data } = await stbHttp.post("/upload-avatar", formData);
      setProfile((prev) => (prev ? { ...prev, avatar: data.avatar } : prev));
      message.success("头像更新成功");
    } catch (error) {
      message.error(stbErrorMessage(error, "上传失败"));
    } finally {
      setLoading(false);
    }
  };

  const changePassword = async (values: { oldPassword: string; newPassword: string }) => {
    setLoading(true);
    try {
      await stbHttp.post("/auth/change-password", {
        oldPassword: values.oldPassword,
        newPassword: values.newPassword,
      });
      message.success("密码修改成功");
      passwordForm.resetFields();
    } catch (error) {
      message.error(stbErrorMessage(error, "密码修改失败"));
    } finally {
      setLoading(false);
    }
  };

  const sendCode = async () => {
    const email = emailForm.getFieldValue("newEmail");
    if (!email) {
      message.warning("请先输入新邮箱");
      return;
    }
    try {
      await stbHttp.post("/auth/user/send-code", { email, type: "email" });
      message.success("验证码已发送");
      setCountdown(60);
    } catch (error) {
      message.error(stbErrorMessage(error, "发送验证码失败"));
    }
  };

  const changeEmail = async (values: { newEmail: string; code: string }) => {
    setLoading(true);
    try {
      await stbHttp.post("/auth/user/verify-code", { email: values.newEmail, code: values.code });
      message.success("邮箱修改成功");
      emailForm.resetFields();
      await loadProfile();
    } catch (error) {
      message.error(stbErrorMessage(error, "邮箱修改失败"));
    } finally {
      setLoading(false);
    }
  };

  return (
    <Card title="STB 账号设置">
      <Tabs
        items={[
          {
            key: "basic",
            label: "基本信息",
            children: (
              <Form layout="horizontal" labelCol={{ span: 4 }}>
                <Form.Item label="头像">
                  <div style={{ display: "flex", alignItems: "center", gap: 16 }}>
                    <Avatar size={100} src={absoluteUrl(profile?.avatar)} icon={<UserOutlined />} />
                    <input
                      ref={avatarInputRef}
                      type="file"
                      accept="image/*"
                      style={{ display: "none" }}
                      onChange={(event) => {
                        const file = event.target.files?.[0];
                        if (file) void uploadAvatar(file);
                        event.target.value = "";
                      }}
                    />
                    <Button type="primary" loading={loading} onClick={() => avatarInputRef.current?.click()}>
                      {profile?.avatar ? "更换头像" : "上传头像"}
                    </Button>
                  </div>
                </Form.Item>
                <Form.Item label="用户名">
                  <Input value={profile?.username} disabled prefix={<UserOutlined />} />
                </Form.Item>
                <Form.Item label="邮箱">
                  <Input value={profile?.email} disabled prefix={<MailOutlined />} />
                </Form.Item>
              </Form>
            ),
          },
          {
            key: "password",
            label: "修改密码",
            children: (
              <Form form={passwordForm} layout="horizontal" labelCol={{ span: 4 }} onFinish={(values) => void changePassword(values)}>
                <Form.Item name="oldPassword" label="当前密码" rules={[{ required: true, message: "请输入当前密码" }]}>
                  <Input.Password placeholder="请输入当前密码" prefix={<LockOutlined />} />
                </Form.Item>
                <Form.Item name="newPassword" label="新密码" rules={[{ required: true, message: "请输入新密码" }, { min: 6, message: "密码至少6位" }]}>
                  <Input.Password placeholder="请输入新密码" prefix={<LockOutlined />} />
                </Form.Item>
                <Form.Item
                  name="confirmPassword"
                  label="确认密码"
                  dependencies={["newPassword"]}
                  rules={[
                    { required: true, message: "请确认新密码" },
                    ({ getFieldValue }) => ({
                      validator(_, value) {
                        if (!value || getFieldValue("newPassword") === value) return Promise.resolve();
                        return Promise.reject(new Error("两次输入的密码不一致"));
                      },
                    }),
                  ]}
                >
                  <Input.Password placeholder="请确认新密码" prefix={<LockOutlined />} />
                </Form.Item>
                <Form.Item wrapperCol={{ offset: 4 }}>
                  <Button type="primary" htmlType="submit" loading={loading}>
                    修改密码
                  </Button>
                </Form.Item>
              </Form>
            ),
          },
          {
            key: "email",
            label: "更换邮箱",
            children: (
              <Form form={emailForm} layout="horizontal" labelCol={{ span: 4 }} onFinish={(values) => void changeEmail(values)}>
                <Form.Item name="newEmail" label="新邮箱" rules={[{ required: true, message: "请输入新邮箱" }, { type: "email", message: "邮箱格式不正确" }]}>
                  <Input placeholder="请输入新邮箱" prefix={<MailOutlined />} />
                </Form.Item>
                <Form.Item name="code" label="验证码" rules={[{ required: true, message: "请输入验证码" }]}>
                  <Space.Compact style={{ width: "100%" }}>
                    <Input placeholder="邮箱验证码" />
                    <Button disabled={countdown > 0} onClick={() => void sendCode()}>
                      {countdown > 0 ? `${countdown}s 后重发` : "发送验证码"}
                    </Button>
                  </Space.Compact>
                </Form.Item>
                <Form.Item wrapperCol={{ offset: 4 }}>
                  <Button type="primary" htmlType="submit" loading={loading}>
                    更换邮箱
                  </Button>
                </Form.Item>
                <Text type="secondary">需要 STB 侧已配置 SMTP，否则无法发送验证码</Text>
              </Form>
            ),
          },
        ]}
      />
    </Card>
  );
}
