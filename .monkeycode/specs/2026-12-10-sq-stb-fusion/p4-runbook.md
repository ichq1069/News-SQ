# QTB 切换演练与上线手册

本手册对应规格 `2026-12-10-sq-stb-fusion` 的 P4 阶段。所有操作只切换运行模式（`qtb_mode_config`）与入口 upstream，**不涉及 Mongo 数据搬迁**，随时可 `rollback` 回 legacy。

## 前置条件

- QTB 进程已部署，`/api/qtb/health` 返回 `mode=legacy`。
- 入口（Nginx upstream 或网关）指向 QTB 与 legacy-STB 两个后端，可按开关切换。
- 管理员账号具备 `get_current_admin` 权限，拿到 Bearer Token。
- QTB 进程与 legacy 进程指向**同一 Mongo 库**（`MONGODB_URI` 或 `QTB_MONGODB_URI`）。

## 环境变量

| 变量 | 用途 |
|------|------|
| `MONGODB_URI` / `QTB_MONGODB_URI` | 相册域 MongoDB 连接串 |
| `XHS_PUSH_SECRET` | SQ→STB 推送鉴权密钥（缺则推送 503） |
| `STB_PUSH_SECRET` | 融合层 HTTP 回退推送密钥 |
| `STB_BASE_URL` | legacy STB 地址（HTTP 回退/对照用） |
| `SQ_PUBLIC_BASE` / `STB_PUBLIC_BASE` / `XHS_MEDIA_BASE` | 媒体基址解析 |
| `QTB_UPLOADS_ROOT` | `/uploads` 静态目录（默认 `/workspace/uploads`） |

## 数据校验（切换前后）

```bash
# 切换前：落盘基线快照
python -m backend.app.qtb.fusion validate --sample 20 --save /tmp/before.json

# 切换后：取新快照并比对（退出码 0=一致，1=有差异，2=连接失败）
python -m backend.app.qtb.fusion validate --sample 20 --save /tmp/after.json
python -m backend.app.qtb.fusion compare /tmp/before.json /tmp/after.json
```

## 切换状态与门禁

```bash
# 查看当前模式
curl -s -H "Authorization: Bearer $TOKEN" http://127.0.0.1:8000/api/qtb/mode

# 进入影子模式（业务仍走 legacy，旁路对照落 fusion_shadow_logs）
curl -s -X POST -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"mode":"shadow","note":"start shadow"}' \
  http://127.0.0.1:8000/api/qtb/mode

# 影子指标（pass_gate=true 表示差异率=0）
curl -s -H "Authorization: Bearer $TOKEN" http://127.0.0.1:8000/api/qtb/shadow/stats

# 差异明细
curl -s -H "Authorization: Bearer $TOKEN" http://127.0.0.1:8000/api/qtb/shadow/diffs
```

`cutover` 门禁：影子 mismatch>0 时返回 **409**（`reason=shadow_mismatch`），确认无风险后可 `force=true` 覆盖：

```bash
# 正常切换（要求影子差异清零）
curl -s -X POST -H "Authorization: Bearer $TOKEN" http://127.0.0.1:8000/api/qtb/cutover

# 强制切换（仍有差异时，会记审计日志）
curl -s -X POST -H "Authorization: Bearer $TOKEN" \
  "http://127.0.0.1:8000/api/qtb/cutover?force=true"

# 回滚（任意时刻可执行）
curl -s -X POST -H "Authorization: Bearer $TOKEN" http://127.0.0.1:8000/api/qtb/rollback
```

## 演练流程（staging）

目标：Shadow → Primary → Rollback → Primary 全流程闭环一次。可脚本化：

```python
from backend.app.qtb.fusion import rehearsal

result = rehearsal.run_rehearsal(client, headers, log=print)
assert result["ok"], result
```

五步：`enter_shadow` → `read_shadow_stats` → `cutover_primary` → `rollback_legacy` → `cutover_primary_again`。其中 `cutover_primary` 遇到 409 视为可观测的预期步骤（有差异时门禁生效即为正常）。

## 上线步骤

1. **staging 演练**：执行上面的 `run_rehearsal`，确认 `ok=true`。
2. **生产影子观察**：生产切 `shadow`，观察 `shadow/stats`，差异率降到 0（`pass_gate=true`）。
3. **确认 primary**：管理员执行 `cutover`；同时把入口 upstream 切到 QTB。此时旧进程停止写入（单写者原则）。
4. **观察期回归**：观察期跑 P3.2 契约回归套件与关键业务路径，指标正常。
5. **下线旧进程**：观察期结束后下线 legacy SQ/STB HTTP 进程，保留 `rollback` 开关与 legacy upstream 配置。

## 回滚

任一环节异常：

1. `POST /api/qtb/rollback` 切回 legacy（若已切 upstream 则同步切回）。
2. QTB 回滚不迁数据，legacy 进程可直接读取同一 Mongo。
3. 排查 `fusion_shadow_logs` 与 `qtb_cutover_log` 定位差异与操作记录。

## 注意

- 观察期内**禁止双应用同时写同一 Mongo 集合**（切换即独占），切换前确保 legacy 只读或已停写。
- Mongo 不可达时 QTB 启动应快速失败，入口 upstream 保持 legacy。
- `/uploads` 静态策略在切换时可保留 Nginx 直吐，只切 API upstream，进一步降低风险。
