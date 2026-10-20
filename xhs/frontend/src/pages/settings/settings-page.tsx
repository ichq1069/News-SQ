import { DatabaseOutlined, HeartOutlined, SafetyCertificateOutlined, WarningOutlined } from "@ant-design/icons";
import { Alert, Button, Card, Checkbox, Col, Image, Radio, Row, Space, Typography } from "antd";
import { useEffect, useState } from "react";

import { PageHeader } from "../../components/layout/app-shell";
import { MENU_MODULES, MENU_MODULE_LABELS, MODULE_MENUS, isMenuVisible, resetMenus, setMenuVisible } from "../../lib/menu-prefs";

const { Paragraph, Text, Title } = Typography;

export const PLATFORM_PREF_KEY = "sq-preferred-platform";

export function readPreferredPlatform(): string {
  try {
    return localStorage.getItem(PLATFORM_PREF_KEY) || "";
  } catch {
    return "";
  }
}

export function SettingsPage() {
  const [preferred, setPreferred] = useState("");
  const [, setMenuTick] = useState(0);

  useEffect(() => {
    setPreferred(readPreferredPlatform());
  }, []);

  const toggleMenu = (module: (typeof MENU_MODULES)[number], key: string, checked: boolean) => {
    setMenuVisible(module, key, checked);
    setMenuTick((t) => t + 1);
  };

  const showAllMenus = (module: (typeof MENU_MODULES)[number]) => {
    resetMenus(module);
    setMenuTick((t) => t + 1);
  };

  const onPick = (value: string) => {
    setPreferred(value);
    try {
      if (value) {
        localStorage.setItem(PLATFORM_PREF_KEY, value);
      } else {
        localStorage.removeItem(PLATFORM_PREF_KEY);
      }
    } catch {
      /* ignore storage errors */
    }
  };

  return (
    <div>
      <PageHeader
        eyebrow="Workspace"
        title="设置"
        description="用户空间、安全、文件存储和系统参数会集中在这里。"
      />

      <Row gutter={[16, 16]}>
        <Col xs={24} lg={12}>
          <Card
            title={<span><DatabaseOutlined style={{ marginRight: 8 }} />数据源偏好</span>}
          >
            <Paragraph>
              设置统管平台默认展示的数据源；统管平台的素材与笔记列表将按此源过滤，页面内仍可临时切换。
            </Paragraph>
            <Radio.Group value={preferred} onChange={(e) => onPick(e.target.value)} optionType="button" buttonStyle="solid">
              <Radio.Button value="">全部平台</Radio.Button>
              <Radio.Button value="xhs">小红书</Radio.Button>
              <Radio.Button value="douyin">抖音</Radio.Button>
              <Radio.Button value="weibo">微博</Radio.Button>
            </Radio.Group>
          </Card>
        </Col>

        <Col xs={24}>
          <Card
            title={<span><DatabaseOutlined style={{ marginRight: 8 }} />左侧菜单显示</span>}
          >
            <Paragraph>
              按模块勾选要在左侧菜单中显示的入口，隐藏后仍可通过地址直接访问。设置保存在当前浏览器。
            </Paragraph>
            <Row gutter={[24, 16]}>
              {MENU_MODULES.map((module) => (
                <Col xs={24} md={12} xl={6} key={module}>
                  <Space style={{ marginBottom: 8 }}>
                    <Text strong>{MENU_MODULE_LABELS[module]}</Text>
                    <Button size="small" type="link" onClick={() => showAllMenus(module)}>全部显示</Button>
                  </Space>
                  <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
                    {MODULE_MENUS[module].map((entry) => (
                      <Checkbox
                        key={entry.key}
                        checked={isMenuVisible(module, entry.key)}
                        onChange={(e) => toggleMenu(module, entry.key, e.target.checked)}
                      >
                        {entry.label}
                      </Checkbox>
                    ))}
                  </div>
                </Col>
              ))}
            </Row>
          </Card>
        </Col>

        <Col xs={24} lg={12}>
          <Card
            title={<span><SafetyCertificateOutlined style={{ marginRight: 8 }} />安全边界</span>}
          >
            <Paragraph>
              所有资源将通过平台用户和平台账号双重归属校验。Cookie 与模型 Key 由后端统一加密存储。
            </Paragraph>
          </Card>
        </Col>

        <Col xs={24} lg={12}>
          <Card
            title={<span><WarningOutlined style={{ marginRight: 8, color: "#faad14" }} />项目声明</span>}
          >
            <Alert
              type="warning"
              showIcon
              style={{ marginBottom: 12 }}
              message="社群 SQ 为开源学习项目，仅供技术研究和个人学习使用"
            />
            <Paragraph>
              <ul style={{ paddingLeft: 20, margin: 0 }}>
                <li><Text strong>禁止任何形式的商业化使用</Text>，包括但不限于出售、转卖、收费服务</li>
                <li><Text strong>禁止用于任何违法违规活动</Text>，包括但不限于数据贩卖、恶意爬取、侵犯隐私</li>
                <li>使用者需自行承担因使用本项目产生的一切法律责任</li>
                <li>请遵守小红书平台的用户协议和相关法律法规</li>
              </ul>
            </Paragraph>
          </Card>
        </Col>

        <Col xs={24}>
          <Card
            title={<span><HeartOutlined style={{ marginRight: 8, color: "#ff4d4f" }} />为爱发电</span>}
          >
            <Paragraph>
              本项目完全开源免费，如果对你有帮助，欢迎请作者喝杯咖啡 :)
            </Paragraph>
            <Row gutter={24} justify="center">
              <Col>
                <div style={{ textAlign: "center" }}>
                  <Image
                    src="/api/files/media/wx_pay.png"
                    width={200}
                    fallback="data:image/svg+xml;base64,PHN2ZyB3aWR0aD0iMjAwIiBoZWlnaHQ9IjIwMCIgeG1sbnM9Imh0dHA6Ly93d3cudzMub3JnLzIwMDAvc3ZnIj48cmVjdCB3aWR0aD0iMjAwIiBoZWlnaHQ9IjIwMCIgZmlsbD0iIzFmMWYxZiIvPjx0ZXh0IHg9IjUwJSIgeT0iNTAlIiBkb21pbmFudC1iYXNlbGluZT0ibWlkZGxlIiB0ZXh0LWFuY2hvcj0ibWlkZGxlIiBmaWxsPSIjOGM4YzhjIiBmb250LXNpemU9IjE0Ij7lvq7kv6HmlK/ku5g8L3RleHQ+PC9zdmc+"
                  />
                  <Text type="secondary" style={{ display: "block", marginTop: 8 }}>微信支付</Text>
                </div>
              </Col>
              <Col>
                <div style={{ textAlign: "center" }}>
                  <Image
                    src="/api/files/media/zfb_pay.jpg"
                    width={200}
                    fallback="data:image/svg+xml;base64,PHN2ZyB3aWR0aD0iMjAwIiBoZWlnaHQ9IjIwMCIgeG1sbnM9Imh0dHA6Ly93d3cudzMub3JnLzIwMDAvc3ZnIj48cmVjdCB3aWR0aD0iMjAwIiBoZWlnaHQ9IjIwMCIgZmlsbD0iIzFmMWYxZiIvPjx0ZXh0IHg9IjUwJSIgeT0iNTAlIiBkb21pbmFudC1iYXNlbGluZT0ibWlkZGxlIiB0ZXh0LWFuY2hvcj0ibWlkZGxlIiBmaWxsPSIjOGM4YzhjIiBmb250LXNpemU9IjE0Ij7mlK/ku5jlrp3mlK/ku5g8L3RleHQ+PC9zdmc+"
                  />
                  <Text type="secondary" style={{ display: "block", marginTop: 8 }}>支付宝</Text>
                </div>
              </Col>
            </Row>
          </Card>
        </Col>
      </Row>
    </div>
  );
}
