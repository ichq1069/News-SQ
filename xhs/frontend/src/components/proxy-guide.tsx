import { Collapse, Typography } from "antd";
import type { CSSProperties } from "react";

const preStyle: CSSProperties = {
  margin: "8px 0 0",
  padding: 12,
  background: "#141414",
  border: "1px solid #303030",
  borderRadius: 6,
  fontSize: 12,
  lineHeight: 1.6,
  color: "rgba(255,255,255,.78)",
  overflowX: "auto",
  whiteSpace: "pre",
};

const MIHOMO_CONFIG = `mixed-port: 7890
allow-lan: true
bind-address: "*"
mode: rule
log-level: info
authentication:
  - "proxyuser:ChangeMe-2026"
proxies:
  - name: "upstream"
    type: ss
    server: 1.2.3.4
    port: 8388
    cipher: aes-128-gcm
    password: "your-password"
proxy-groups:
  - name: PROXY
    type: select
    proxies: ["upstream", DIRECT]
rules:
  - MATCH,PROXY`;

const MIHOMO_SERVICE = `[Unit]
Description=mihomo proxy
After=network-online.target
Wants=network-online.target

[Service]
ExecStart=/usr/local/bin/mihomo -d /etc/mihomo
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target`;

const SQUID_CONFIG = `http_port 3128
auth_param basic program /usr/lib/squid/basic_ncsa_auth /etc/squid/passwd
acl auth_users proxy_auth REQUIRED
http_access allow auth_users
http_access deny all
visible_hostname proxy01`;

function Code({ children }: { children: string }) {
  return <pre style={preStyle}>{children}</pre>;
}

export function ProxyGuide() {
  return (
    <Collapse
      size="small"
      style={{ marginTop: 12 }}
      items={[
        {
          key: "mihomo",
          label: "其他服务器搭建代理教程（推荐 mihomo，支持 HTTP/SOCKS5）",
          children: (
            <div style={{ fontSize: 13, lineHeight: 1.9 }}>
              <Typography.Paragraph style={{ marginBottom: 4 }}>
                在另一台可访问 Instagram / X 的服务器上运行代理，本机只填写地址，能避开桌面代理软件未开启局域网监听、协议不匹配等问题。
              </Typography.Paragraph>
              <Typography.Text strong>1. 安装 mihomo</Typography.Text>
              <Code>{`mkdir -p /etc/mihomo
# 从 https://github.com/MetaCubeX/mihomo/releases 下载对应架构的二进制
gunzip -c mihomo-linux-amd64-*.gz > /usr/local/bin/mihomo
chmod +x /usr/local/bin/mihomo
# 同时把 geoip.metadb / geosite.dat 放到 /etc/mihomo`}</Code>
              <Typography.Text strong style={{ display: "block", marginTop: 12 }}>
                2. 写入 /etc/mihomo/config.yaml
              </Typography.Text>
              <Code>{MIHOMO_CONFIG}</Code>
              <Typography.Text type="secondary" style={{ display: "block", marginTop: 6 }}>
                authentication 必须设置，否则任何人都能借用你的出口。上游节点换成你自己的订阅或节点信息。
              </Typography.Text>
              <Typography.Text strong style={{ display: "block", marginTop: 12 }}>
                3. 注册 systemd 服务
              </Typography.Text>
              <Code>{`# /etc/systemd/system/mihomo.service
${MIHOMO_SERVICE}`}</Code>
              <Code>{`systemctl daemon-reload
systemctl enable --now mihomo
ss -lntp | grep 7890`}</Code>
              <Typography.Text strong style={{ display: "block", marginTop: 12 }}>
                4. 放行端口（只允许 SQ 服务器来源）
              </Typography.Text>
              <Code>{`# 云厂商安全组同样只放行 SQ 服务器公网 IP
ufw allow from <SQ服务器公网IP> to any port 7890 proto tcp`}</Code>
              <Typography.Text strong style={{ display: "block", marginTop: 12 }}>
                5. 验证并填入本页
              </Typography.Text>
              <Code>{`curl -x http://proxyuser:ChangeMe-2026@1.2.3.4:7890 -m 15 https://api.ipify.org`}</Code>
              <Typography.Paragraph style={{ margin: "6px 0 0" }}>
                返回代理服务器出口 IP 后，在「全局代理」填入 <Typography.Text code>http://proxyuser:ChangeMe-2026@1.2.3.4:7890</Typography.Text>，保存后点「出口 IP 监控 - 检测」确认 IP 已切换。
              </Typography.Paragraph>
            </div>
          ),
        },
        {
          key: "squid",
          label: "备选方案：squid（纯 HTTP 正向代理）",
          children: (
            <div style={{ fontSize: 13, lineHeight: 1.9 }}>
              <Code>{`apt-get install -y squid apache2-utils
htpasswd -bc /etc/squid/passwd proxyuser ChangeMe-2026`}</Code>
              <Typography.Text strong style={{ display: "block", marginTop: 8 }}>
                在 /etc/squid/squid.conf 末尾追加
              </Typography.Text>
              <Code>{SQUID_CONFIG}</Code>
              <Code>{`systemctl restart squid
curl -x http://proxyuser:ChangeMe-2026@1.2.3.4:3128 -m 15 https://api.ipify.org`}</Code>
              <Typography.Paragraph style={{ margin: "6px 0 0" }}>
                squid 只代理 HTTP/HTTPS 请求，本系统填写 <Typography.Text code>http://proxyuser:ChangeMe-2026@1.2.3.4:3128</Typography.Text>。
              </Typography.Paragraph>
            </div>
          ),
        },
        {
          key: "troubleshoot",
          label: "常见错误排查",
          children: (
            <ul style={{ margin: 0, paddingLeft: 18, fontSize: 13, lineHeight: 1.9 }}>
              <li>连接被拒：mihomo 的 <Typography.Text code>allow-lan</Typography.Text> 为 false 或 <Typography.Text code>bind-address</Typography.Text> 只监听 127.0.0.1，改为 true 和 "*"。</li>
              <li>超时：云安全组或 ufw 未放行端口；或只放行了来源 IP 之外的其他地址。</li>
              <li>407/认证失败：账号密码含 @ : / 等字符时需要 URL 编码，建议先用纯字母数字密码验证。</li>
              <li>协议不匹配：mixed-port 同时支持 HTTP 与 SOCKS5，统一填 http:// 即可；squid 不支持 socks5://。</li>
              <li>能连上但 Instagram 仍 429：出口 IP 被限流，换住宅或静态 ISP 上游，再看「出口 IP 监控」的 IG 状态。</li>
              <li>不要把无认证的代理端口暴露到公网，容易被扫描后盗用流量。</li>
            </ul>
          ),
        },
      ]}
    />
  );
}
