import { AndroidOutlined, CopyOutlined, DownloadOutlined, ReloadOutlined } from "@ant-design/icons";
import {
  Alert,
  Button,
  Card,
  Col,
  Descriptions,
  Divider,
  message,
  Row,
  Space,
  Spin,
  Tag,
  Typography,
} from "antd";
import { useCallback, useEffect, useMemo, useState } from "react";

import { fetchAppReleases } from "../../lib/api";
import type { AppReleaseItem } from "../../lib/api";

const { Text, Paragraph, Title } = Typography;

const FALLBACK_USER_URL = "https://xhs-down.wo58.cn/dl/gallery-version.json";

function formatSize(bytes: number): string {
  if (!bytes || bytes <= 0) return "-";
  const mb = bytes / (1024 * 1024);
  return mb >= 1 ? `${mb.toFixed(1)} MB` : `${(bytes / 1024).toFixed(0)} KB`;
}

export function AppDownloadPage() {
  const [item, setItem] = useState<AppReleaseItem | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await fetchAppReleases();
      const user = (data.items || []).find((x) => x.channel === "user") || null;
      setItem(user);
      if (!user) setError("未找到用户端发布信息");
    } catch (e) {
      setError(e instanceof Error ? e.message : "加载失败");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const apkUrl = useMemo(() => {
    if (item?.url) return item.url;
    return "https://xhs-down.wo58.cn/dl/gallery-1.0.3.apk";
  }, [item?.url]);

  const versionMetaUrl = item?.url
    ? item.url.replace(/gallery-[^/]+\.apk$/, "gallery-version.json")
    : FALLBACK_USER_URL;

  const copy = async (text: string, label: string) => {
    try {
      await navigator.clipboard.writeText(text);
      message.success(`已复制${label}`);
    } catch {
      message.warning("复制失败，请手动选择文本");
    }
  };

  if (loading) {
    return (
      <Space style={{ width: "100%", justifyContent: "center", padding: 48 }}>
        <Spin />
      </Space>
    );
  }

  return (
    <Space direction="vertical" size={16} style={{ width: "100%" }}>
      {error && (
        <Alert
          type="warning"
          showIcon
          message={error}
          action={
            <Button size="small" icon={<ReloadOutlined />} onClick={() => void load()}>
              重试
            </Button>
          }
        />
      )}

      <Alert
        type="info"
        showIcon
        message="用户端 APP 下载页"
        description="仅提供「社群相册」用户端安装包。管理端 APP 请在 APP 管理中查看发布元数据。手机已安装同版本时不会弹出更新，可在此页手动下载覆盖安装。"
      />

      <Card
        title={
          <Space>
            <AndroidOutlined style={{ color: "#4f8cff", fontSize: 20 }} />
            <span>社群相册 · 用户端 APP</span>
            <Tag color="blue">com.shequn.gallery</Tag>
            {item?.exists ? <Tag color="green">已发布</Tag> : <Tag>待确认文件</Tag>}
          </Space>
        }
        extra={
          <Space>
            <Button icon={<ReloadOutlined />} onClick={() => void load()}>
              刷新
            </Button>
            <Button
              type="primary"
              icon={<DownloadOutlined />}
              href={apkUrl}
              target="_blank"
              rel="noopener noreferrer"
            >
              下载 APK
            </Button>
          </Space>
        }
      >
        <Row gutter={[24, 16]}>
          <Col xs={24} md={12}>
            <Descriptions column={1} size="small" bordered>
              <Descriptions.Item label="版本号">
                <Text strong>{item?.versionName || "-"}</Text>
              </Descriptions.Item>
              <Descriptions.Item label="versionCode">{item?.versionCode || "-"}</Descriptions.Item>
              <Descriptions.Item label="包体大小">{formatSize(item?.size || 0)}</Descriptions.Item>
              <Descriptions.Item label="发布时间">{item?.publishedAt || "-"}</Descriptions.Item>
              <Descriptions.Item label="强制更新">
                {item?.force ? <Tag color="red">是</Tag> : <Tag>否</Tag>}
              </Descriptions.Item>
            </Descriptions>
          </Col>
          <Col xs={24} md={12}>
            <Space direction="vertical" size={8} style={{ width: "100%" }}>
              <div>
                <Text type="secondary">更新说明</Text>
                <Paragraph style={{ marginBottom: 0, whiteSpace: "pre-wrap" }}>
                  {item?.notes || "暂无说明"}
                </Paragraph>
              </div>
              <div>
                <Text type="secondary">MD5</Text>
                <Space.Compact style={{ width: "100%" }}>
                  <Text code style={{ flex: 1, wordBreak: "break-all" }}>
                    {item?.md5 || "-"}
                  </Text>
                  {item?.md5 && (
                    <Button
                      icon={<CopyOutlined />}
                      onClick={() => void copy(item.md5 || "", "MD5")}
                    />
                  )}
                </Space.Compact>
              </div>
            </Space>
          </Col>
        </Row>

        <Divider plain>
          下载地址
        </Divider>

        <Space direction="vertical" size={8} style={{ width: "100%" }}>
          <Space.Compact style={{ width: "100%" }}>
            <Text code style={{ flex: 1, wordBreak: "break-all" }}>
              {apkUrl}
            </Text>
            <Button icon={<CopyOutlined />} onClick={() => void copy(apkUrl, "下载地址")} />
          </Space.Compact>
          <Space.Compact style={{ width: "100%" }}>
            <Text code style={{ flex: 1, wordBreak: "break-all" }}>
              {versionMetaUrl}
            </Text>
            <Button
              icon={<CopyOutlined />}
              onClick={() => void copy(versionMetaUrl, "版本元数据地址")}
            />
          </Space.Compact>
          <Button
            type="primary"
            size="large"
            icon={<DownloadOutlined />}
            href={apkUrl}
            target="_blank"
            rel="noopener noreferrer"
            block
          >
            下载用户端 APK{item?.versionName ? `（${item.versionName}）` : ""}
          </Button>
        </Space>
      </Card>

      <Card size="small" title="安装提示">
        <Space direction="vertical" size={4}>
          <Text type="secondary">1. 下载完成后在系统安装页允许「未知来源」安装。</Text>
          <Text type="secondary">2. 覆盖安装会保留登录态；若提示签名冲突请先卸载再装。</Text>
          <Text type="secondary">3. 登录：QQ 号 + 小程序「我的资料」中设置的密码。</Text>
          <Text type="secondary">
            4. 应用内启动会自动检查更新；同版本不弹窗，可在此页获取最新包。
          </Text>
        </Space>
      </Card>

      <Title level={5} style={{ marginTop: 0 }}>
        版本元数据（gallery-version.json）
      </Title>
      <Alert
        type="info"
        showIcon
        message="客户端启动时请求该地址判断是否弹出更新；线上地址为 https://xhs-down.wo58.cn/dl/gallery-version.json"
      />
    </Space>
  );
}
