import axios from "axios";
import { useEffect, useMemo, useState } from "react";
import { Button, Card, Form, Input, Progress, Space, Typography, message } from "antd";
import { Link, useNavigate } from "react-router-dom";

const { Text, Title } = Typography;

const publicHttp = axios.create({ baseURL: "/api/stb" });

const STB_LOGIN_URL = "/stb-app/";

function useSiteRegistration() {
  const [mode, setMode] = useState<"direct" | "verify_code" | "invite_code">("verify_code");
  const [smtpEnabled, setSmtpEnabled] = useState(false);
  const [loaded, setLoaded] = useState(false);

  useEffect(() => {
    publicHttp
      .post("/auth/config")
      .then(({ data }) => {
        const regMode = data?.registration?.mode;
        if (regMode === "direct" || regMode === "verify_code" || regMode === "invite_code") {
          setMode(regMode);
        }
        setSmtpEnabled(Boolean(data?.smtp?.enabled));
      })
      .catch(() => undefined)
      .finally(() => setLoaded(true));
  }, []);

  const needCode = mode === "verify_code" && smtpEnabled;
  const inviteCodeRequired = mode === "invite_code";
  return { mode, smtpEnabled, needCode, inviteCodeRequired, loaded };
}

function passwordScore(password: string): number {
  if (!password) return 0;
  let score = 0;
  if (password.length >= 8) score += 1;
  if (/[a-z]/.test(password) && /[A-Z]/.test(password)) score += 1;
  if (/\d/.test(password)) score += 1;
  if (/[^a-zA-Z0-9]/.test(password)) score += 1;
  return score;
}

export function StbRegisterPage() {
  const { needCode, inviteCodeRequired } = useSiteRegistration();
  const [form] = Form.useForm();
  const [loading, setLoading] = useState(false);
  const [countdown, setCountdown] = useState(0);
  const [done, setDone] = useState(false);
  const navigate = useNavigate();

  const password = Form.useWatch("password", form) || "";
  const score = useMemo(() => passwordScore(password), [password]);
  const percent = [0, 25, 55, 80, 100][score] || 0;
  const color = ["#e5e7eb", "#ef4444", "#f59e0b", "#f59e0b", "#22c55e"][score] || "#ef4444";
  const label = ["", "弱", "中", "中", "强"][score] || "弱";

  useEffect(() => {
    if (countdown <= 0) return;
    const timer = setInterval(() => setCountdown((value) => value - 1), 1000);
    return () => clearInterval(timer);
  }, [countdown]);

  const sendCode = async () => {
    const email = form.getFieldValue("email");
    const username = form.getFieldValue("username");
    if (!email) {
      message.error("请先输入邮箱");
      return;
    }
    try {
      await publicHttp.post("/auth/register/send-code", { email, username });
      message.success("验证码已发送到您的邮箱");
      setCountdown(60);
    } catch (error) {
      const detail = (error as { response?: { data?: { detail?: string } } }).response?.data?.detail;
      message.error(typeof detail === "string" ? detail : "验证码发送失败");
    }
  };

  const submit = async () => {
    const values = await form.validateFields();
    setLoading(true);
    try {
      await publicHttp.post("/auth/register", {
        username: values.username,
        email: values.email,
        code: values.code,
        password: values.password,
        inviteCode: values.inviteCode,
      });
      setDone(true);
    } catch (error) {
      const detail = (error as { response?: { data?: { detail?: string } } }).response?.data?.detail;
      message.error(typeof detail === "string" ? detail : "注册失败");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div style={{ minHeight: "100vh", background: "#f5f7fa", display: "flex", alignItems: "center", justifyContent: "center", padding: 16 }}>
      <Card style={{ width: 420 }}>
        {done ? (
          <Space direction="vertical" style={{ width: "100%" }}>
            <Title level={4} style={{ margin: 0 }}>
              注册成功
            </Title>
            <Text type="secondary">账号已创建，可前往 STB 前端登录使用。</Text>
            <Space>
              <Button type="primary" onClick={() => window.location.assign(STB_LOGIN_URL)}>
                前往 STB 登录
              </Button>
              <Button onClick={() => navigate("/stb")}>返回总览</Button>
            </Space>
          </Space>
        ) : (
          <>
            <Title level={4} style={{ marginTop: 0 }}>
              注册 STB 账号
            </Title>
            <Form form={form} layout="vertical" onFinish={() => void submit()}>
              <Form.Item
                name="username"
                label="用户名"
                rules={[
                  { required: true, message: "请输入用户名" },
                  { min: 3, max: 20, message: "用户名长度应在3-20个字符之间" },
                ]}
              >
                <Input placeholder="用户名" />
              </Form.Item>
              <Form.Item
                name="email"
                label="邮箱"
                rules={[
                  { required: true, message: "请输入邮箱" },
                  { type: "email", message: "请输入有效的邮箱地址" },
                ]}
              >
                <Input placeholder="邮箱" />
              </Form.Item>
              {needCode ? (
                <Form.Item name="code" label="邮箱验证码" rules={[{ required: true, message: "请输入验证码" }]}>
                  <Space.Compact style={{ width: "100%" }}>
                    <Input placeholder="验证码" />
                    <Button disabled={countdown > 0} onClick={() => void sendCode()}>
                      {countdown > 0 ? `${countdown}s` : "发送验证码"}
                    </Button>
                  </Space.Compact>
                </Form.Item>
              ) : null}
              <Form.Item name="password" label="密码" rules={[{ required: true, message: "请输入密码" }, { min: 6, message: "密码长度不能小于6位" }]}>
                <Input.Password placeholder="密码" />
              </Form.Item>
              {password ? (
                <Progress percent={percent} steps={4} strokeColor={color} format={() => label} size="small" />
              ) : null}
              <Form.Item
                name="confirmPassword"
                label="确认密码"
                dependencies={["password"]}
                rules={[
                  { required: true, message: "请确认密码" },
                  ({ getFieldValue }) => ({
                    validator: (_, value) =>
                      value === getFieldValue("password") ? Promise.resolve() : Promise.reject(new Error("两次输入的密码不一致")),
                  }),
                ]}
              >
                <Input.Password placeholder="确认密码" />
              </Form.Item>
              {inviteCodeRequired ? (
                <Form.Item name="inviteCode" label="邀请码" rules={[{ required: true, message: "请输入邀请码" }]}>
                  <Input placeholder="邀请码" />
                </Form.Item>
              ) : null}
              <Button type="primary" htmlType="submit" block loading={loading}>
                注册
              </Button>
            </Form>
            <div style={{ marginTop: 12, textAlign: "center" }}>
              <Link to="/stb/reset-password">忘记密码？</Link>
            </div>
          </>
        )}
      </Card>
    </div>
  );
}

export function StbResetPasswordPage() {
  const [form] = Form.useForm();
  const [loading, setLoading] = useState(false);
  const [countdown, setCountdown] = useState(0);
  const [resetToken, setResetToken] = useState("");
  const [done, setDone] = useState(false);
  const navigate = useNavigate();

  useEffect(() => {
    if (countdown <= 0) return;
    const timer = setInterval(() => setCountdown((value) => value - 1), 1000);
    return () => clearInterval(timer);
  }, [countdown]);

  const sendCode = async () => {
    const email = form.getFieldValue("email");
    if (!email) {
      message.error("请先输入邮箱");
      return;
    }
    try {
      await publicHttp.post("/auth/send-code", { email, type: "reset" });
      message.success("验证码已发送");
      setCountdown(60);
    } catch (error) {
      const detail = (error as { response?: { data?: { detail?: string } } }).response?.data?.detail;
      message.error(typeof detail === "string" ? detail : "验证码发送失败");
    }
  };

  const verify = async () => {
    const values = await form.validateFields(["email", "code"]);
    setLoading(true);
    try {
      const { data } = await publicHttp.post("/auth/verify-code", { email: values.email, code: values.code });
      setResetToken(data.token);
      message.success("验证通过，请设置新密码");
    } catch (error) {
      const detail = (error as { response?: { data?: { detail?: string } } }).response?.data?.detail;
      message.error(typeof detail === "string" ? detail : "验证码错误");
    } finally {
      setLoading(false);
    }
  };

  const submit = async () => {
    const values = await form.validateFields(["password", "confirmPassword"]);
    setLoading(true);
    try {
      await publicHttp.post("/auth/reset-password", { token: resetToken, password: values.password });
      setDone(true);
    } catch (error) {
      const detail = (error as { response?: { data?: { detail?: string } } }).response?.data?.detail;
      message.error(typeof detail === "string" ? detail : "重置失败");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div style={{ minHeight: "100vh", background: "#f5f7fa", display: "flex", alignItems: "center", justifyContent: "center", padding: 16 }}>
      <Card style={{ width: 420 }}>
        {done ? (
          <Space direction="vertical" style={{ width: "100%" }}>
            <Title level={4} style={{ margin: 0 }}>
              密码已重置
            </Title>
            <Text type="secondary">现在可以使用新密码登录 STB。</Text>
            <Space>
              <Button type="primary" onClick={() => window.location.assign(STB_LOGIN_URL)}>
                前往 STB 登录
              </Button>
              <Button onClick={() => navigate("/stb")}>返回总览</Button>
            </Space>
          </Space>
        ) : (
          <>
            <Title level={4} style={{ marginTop: 0 }}>
              重置密码
            </Title>
            <Form form={form} layout="vertical">
              <Form.Item
                name="email"
                label="邮箱"
                rules={[
                  { required: true, message: "请输入邮箱" },
                  { type: "email", message: "请输入有效的邮箱地址" },
                ]}
              >
                <Input placeholder="注册邮箱" disabled={Boolean(resetToken)} />
              </Form.Item>
              {!resetToken ? (
                <>
                  <Form.Item name="code" label="验证码" rules={[{ required: true, message: "请输入验证码" }]}>
                    <Space.Compact style={{ width: "100%" }}>
                      <Input placeholder="邮箱验证码" />
                      <Button disabled={countdown > 0} onClick={() => void sendCode()}>
                        {countdown > 0 ? `${countdown}s` : "发送验证码"}
                      </Button>
                    </Space.Compact>
                  </Form.Item>
                  <Button type="primary" block loading={loading} onClick={() => void verify()}>
                    验证
                  </Button>
                </>
                ) : (
                <>
                  <Form.Item name="password" label="新密码" rules={[{ required: true, message: "请输入新密码" }, { min: 6, message: "密码长度不能小于6位" }]}>
                    <Input.Password placeholder="新密码" />
                  </Form.Item>
                  <Form.Item
                    name="confirmPassword"
                    label="确认新密码"
                    dependencies={["password"]}
                    rules={[
                      { required: true, message: "请确认新密码" },
                      ({ getFieldValue }) => ({
                        validator: (_, value) =>
                          value === getFieldValue("password") ? Promise.resolve() : Promise.reject(new Error("两次输入的密码不一致")),
                      }),
                    ]}
                  >
                    <Input.Password placeholder="确认新密码" />
                  </Form.Item>
                  <Button type="primary" block loading={loading} onClick={() => void submit()}>
                    重置密码
                  </Button>
                </>
              )}
            </Form>
            <div style={{ marginTop: 12, textAlign: "center" }}>
              <Link to="/stb/register">注册新账号</Link>
            </div>
          </>
        )}
      </Card>
    </div>
  );
}
