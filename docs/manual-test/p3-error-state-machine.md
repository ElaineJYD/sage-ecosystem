# P3 人工测试：`error-state-machine` 插件

覆盖：方案 P3 / 验收 3.3（状态迁移全覆盖、幂等、可独立建表）、3.6（保密逐条复核）。
目标：不依赖网络与任何密钥，把状态机的每条路径手工走一遍。

## 前置条件

- Python 3.9+
- 已克隆仓库，进入插件目录：

```bash
cd sage-ecosystem/plugins/error-state-machine
```

## 步骤

### 1. 跑离线单测（23 条）

```bash
python3 -m unittest discover -s tests -v
```

**预期**：末行 `Ran 23 tests` 且 `OK`；不应有任何网络请求或密钥读取。

### 2. 跑示例（内存库，不落盘）

```bash
python3 examples/run_demo.py
```

**预期**：

- 输出两行 `created:`
- `fail ->` 结果里 `retest_count` 为 1，`next_due_at` 为当天 +3 天
- `pass ->` 结果里 `status` 为 `fixed`
- `stats:` 为 `{'open': 1, 'fixed': 1, 'postponed': 0}`
- `unknown ->` 的 `changed` 为 `False`

### 3. 起服务，逐个调工具（真实落盘）

终端 A：

```bash
PYTHONPATH=src python3 -m esm.server --db /tmp/esm.db --policy examples/policy.example.json
```

终端 B：

```bash
curl -s localhost:8099/tool -d '{"tool":"esm_upsert","args":{"user_id":"u1","evidence":"I am agree with you"}}'
# 记录返回的 item_id
ID=<粘贴 item_id>

curl -s localhost:8099/tool -d "{\"tool\":\"esm_due\",\"args\":{\"user_id\":\"u1\"}}"
curl -s localhost:8099/tool -d "{\"tool\":\"esm_apply_outcome\",\"args\":{\"item_id\":\"$ID\",\"outcome\":\"fail\"}}"
curl -s localhost:8099/tool -d "{\"tool\":\"esm_stats\",\"args\":{\"user_id\":\"u1\"}}"
curl -s localhost:8099/tool -d "{\"tool\":\"esm_postpone\",\"args\":{\"item_id\":\"$ID\"}}"
curl -s localhost:8099/tool -d "{\"tool\":\"esm_apply_outcome\",\"args\":{\"item_id\":\"$ID\",\"outcome\":\"fail\"}}"
curl -s localhost:8099/tool -d "{\"tool\":\"esm_restore\",\"args\":{\"item_id\":\"$ID\",\"target\":\"fixed\"}}"
```

**预期依次**：

| 调用 | 预期 |
|---|---|
| `esm_upsert` | `{"ok":true,"result":{"item_id":"...","status":"open"}}` |
| `esm_due` | `items` 为 `[]`（新建当天已到期 → 可能包含 1 条，属正常：新条目 next_due_at = 创建时刻） |
| `esm_apply_outcome fail` | `changed:true`，`retest_count:1`，`next_due_at` = 当天 +3 天 |
| `esm_stats` | `{"open":1,"fixed":0,"postponed":0}` |
| `esm_postpone` | `status:"postponed"`，`next_due_at` 为 null |
| 再 `fail` | `changed:false`，`reason` 说明 postponed 只能显式恢复 |
| `esm_restore fixed` | `status:"fixed"`，`next_due_at` 为 null |

停止服务：`Ctrl+C`；后台启动时用 `lsof -ti tcp:8099 | xargs kill`。

### 4. 直接查库

```bash
sqlite3 /tmp/esm.db "select evidence,status,retest_count,next_due_at from error_item;"
```

**预期**：只有一行（同一 `user_id` + `evidence` 不重复插入），`status=fixed`。

### 5. 反向验证：策略缺失必须报错

```bash
python3 - <<'PY'
import sys; sys.path.insert(0, "src")
from esm import Store
from esm.machine import PolicyError

store = Store.open(":memory:")
item = store.upsert("u1", "he go home")
try:
    store.apply_outcome(item["item_id"], "fail", {"fail_delay_days": 3})
except PolicyError as exc:
    print("PolicyError:", exc)
PY
```

**预期**：打印 `PolicyError: policy missing keys: recurrence_due_days`，不得静默使用默认值。

### 6. 幂等与隔离

```bash
# 重复 upsert 同一 evidence，item_id 必须相同
curl -s localhost:8099/tool -d '{"tool":"esm_upsert","args":{"user_id":"u1","evidence":"I am agree with you"}}'
# 换一个用户，同一 evidence 必须是新条目
curl -s localhost:8099/tool -d '{"tool":"esm_upsert","args":{"user_id":"u2","evidence":"I am agree with you"}}'
```

**预期**：第一次返回的 `item_id` 与步骤 3 相同；第二次返回新的 `item_id`。

## 状态迁移对照表（全部要手工过一遍）

| 当前 | 事件 | 预期 |
|---|---|---|
| open | pass | fixed，`next_due_at` 为 null |
| open | fail | open，`retest_count+1`，到期 = 当天 +3 天 |
| open | unknown | `changed:false`，`updated_at` 不变 |
| fixed | fail | open（复发），到期 = 当天 +2 天 |
| fixed | pass / unknown | `changed:false` |
| postponed | 任意 outcome | `changed:false` |
| postponed | restore open/fixed | 变更状态，非 postponed 调用 restore 应报错 |

## 失败排查

| 现象 | 原因 | 处理 |
|---|---|---|
| `ModuleNotFoundError: esm` | 未设置 `PYTHONPATH` | 用 `PYTHONPATH=src python3 -m esm.server ...`，或 `pip install -e .` |
| 端口 8099 被占用 | 上次服务未退出 | `lsof -ti tcp:8099 \| xargs kill` |
| `policy missing keys` | 策略文件缺键 | 按 `examples/policy.example.json` 补齐，两个键都必填 |
| 到期时间看起来没变 | 用了同一秒的 `now` | 正常：状态机只依赖传入时间，不读系统时钟做判断 |

## 保密复核（对应 3.6）

- [ ] 仓库中无生产 prompt 原文、无语料、无场景 id
- [ ] 到期参数无代码默认值，示例值（3 天 / 2 天）与生产不同
- [ ] 插件内无「pass / fail 如何判定」的任何规则
- [ ] `python3 scripts/check_assets.py`（仓库根目录）返回 `OK`

## 通过标准

- [ ] 23 条单测全过
- [ ] 示例输出与上文一致
- [ ] 6 个工具调用均返回 `ok:true` 且语义正确
- [ ] 策略缺失抛 `PolicyError`
- [ ] 同 evidence 同用户幂等、跨用户隔离
- [ ] 保密复核四项全绿
