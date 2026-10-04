# Telegram 本地代理随部署设计

Feature: telegram-local-proxy
Updated: 2026-10-04

## Description

在 compose 编排中新增本地代理容器，作为 Telegram 存储源的默认出口；管理后台可维护上游订阅/节点配置并触发热加载；Telegram 上传与存储测试优先走本地代理，显式配置的代理地址优先级更高。

现状基础：`server/src/utils/oss.js` uploadToTelegram 与 `server/src/utils/storageTest.js` testTelegram 已支持按存储源 `source.proxy` 走代理（http/https 格式校验），`view/src/views/admin/Config.vue` telegram 表单已含代理与 API 地址输入。

## Architecture

```mermaid
graph LR
    subgraph compose app-network
        APP["stb-app 容器"] -->|"http://proxy:7890"| PXY["proxy 容器 mihomo"]
        PXY -->|"上游节点/订阅"| TG["Telegram API"]
        APP -->|"显式 source.proxy 优先"| APP2["（同一容器内请求）"]
        ADMIN["Config.vue 代理设置"] --> CFG["ProxyConfig 持久化"] --> PXY
    end
    TG2["Telegram API（直连回退）"] -.->|"代理不可用且管理员清空代理"| APP
```

## Components and Interfaces

### 编排（docker-compose.yml）

```yaml
  proxy:
    image:.metacubex/mihomo:latest
    volumes:
      - ./proxy/config.yaml:/root/.config/mihomo/config.yaml
      - proxy_data:/root/.config/mihomo
    expose: ["9090"]        # external-controller 仅内网
    ports: ["127.0.0.1:7890:7890"]  # 宿主本机可调试，外网不可达
    networks: [app-network]
    restart: unless-stopped
    healthcheck: wget 内网 9090/version
```

- 容器内默认代理地址：`http://proxy:7890`（compose 服务 DNS）
- 未配置上游时容器照常启动；此时 telegram 源按配置决定走代理或直连

### 后端接口

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | /api/admin/proxy-config | 读代理配置（订阅地址、启用状态、直连回退开关） |
| PUT | /api/admin/proxy-config | 写配置：更新 config.yaml → 调 mihomo external-controller 重载 → 失败回滚上一版 |
| POST | /api/admin/proxy/test | 经代理探测外网连通性，返回出口 IP 与耗时 |

### 存储源联动

- `source.proxy` 为空且配置启用默认代理时：uploadToTelegram/testTelegram 注入 `DEFAULT_TG_PROXY`（值来自 config，compose 部署下为 `http://proxy:7890`）
- `source.proxy` 非空：以源配置为准（现状逻辑不变）
- 代理失败错误信息附带本次所用代理地址（现有格式校验与错误透传已覆盖，补默认值注入）

### 管理界面（Config.vue）

- 新折叠面板「代理设置」：启用开关、订阅地址（URL）、节点配置粘贴（YAML）、出口测试按钮
- telegram 源表单代理 placeholder 改为「留空则使用本地代理 http://proxy:7890」

## Data Models

```javascript
// Config 文档新增（或并入 storage 节）
proxy: {
  enabled: Boolean,        // 默认 true
  subscribeUrl: String,    // 上游订阅
  fallbackDirect: Boolean, // 代理不可用时 telegram 直连回退（默认 false）
  lastReloadAt: Date,
  lastTestResult: { ok: Boolean, exitIp: String, ms: Number, error: String }
}
```

## Correctness Properties

1. 显式 `source.proxy` 永远优先于默认代理
2. 配置重载失败时线上生效配置保持上一版本
3. proxy 容器异常时 app 其他功能不受影响（上传报错含代理地址）
4. 订阅/节点配置不出现在前端 GET 响应的敏感日志中（仅回显给管理员）

## Error Handling

| 场景 | 处理 |
|------|------|
| 重载 mihomo 失败 | 回滚 config.yaml 备份，PUT 返回具体错误 |
| 代理不可用上传失败 | 错误信息含代理地址与「可在存储源单独配置代理或直连」指引 |
| fallbackDirect=true 且代理探测失败 | 自动直连重试一次，日志记录回退事件 |
| 订阅 URL 拉取失败 | 保存订阅字段但标记 reload 失败，界面提示 |

## Test Strategy

- 接口：proxy-config 读写与回滚、proxy/test 成功与超时
- 集成：compose up 后容器 healthy → telegram 存储测试走 `http://proxy:7890`（tunneling 日志验证）
- 负向：停掉 proxy 容器，上传返回含代理地址的错误；fallbackDirect 开启时直连成功
- 回归：显式配置 socks5 仍报格式错误（现有用例）

## References

- server/src/utils/oss.js — uploadToTelegram proxy 注入点
- server/src/utils/storageTest.js — testTelegram 校验与代理信息
- view/src/views/admin/Config.vue — telegram 源表单
- docker-compose.yml — 现有两服务编排
