# P4 人工测试：`spoken-error-annotation` Skill

覆盖：方案 P4 / 验收 3.2（示例输入有正确输出、schema 校验、evidence 子串）、3.6（保密逐条复核）。
目标：确认标注方法与 JSON 契约可复现，且不依赖网络即可验收。

## 前置条件

- Python 3.9+
- 进入技能目录：

```bash
cd sage-ecosystem/skills/spoken-error-annotation
```

## 步骤

### 1. 跑离线单测（12 条）

```bash
python3 -m unittest discover -s tests -v
```

**预期**：`Ran 12 tests` 且 `OK`。其中 `test_ten_handwritten_samples` 覆盖 10 条自写样例。

### 2. mock 模式跑示例输入

```bash
python3 scripts/annotate.py --input examples/input.json --mock
```

**预期**：输出与 `examples/output.json` 完全一致：

```json
{
  "items": [
    {"type": "grammar", "subtype": "verb_form", "evidence": "I am agree", "suggestion": "I agree", "confidence": 0.95},
    {"type": "word", "subtype": "collocation", "evidence": "discuss about", "suggestion": "discuss", "confidence": 0.9}
  ],
  "metrics": {"words": 15, "wpm": 100}
}
```

核对两点：`words=15`（按空格分词）、`wpm=100`（15 词 ÷ 9 秒 × 60）。

### 3. 逐条看 10 个自写样例

```bash
python3 - <<'PY'
import json, sys
sys.path.insert(0, "scripts")
import annotate as ann

for case in json.load(open("examples/samples.json")):
    out = ann.annotate(case["transcript"], mock=True)
    kinds = [i["type"] for i in out["items"]]
    print(case["id"], "->", len(out["items"]), kinds)
PY
```

**预期**：

| 样例 | 预期条数 | 说明 |
|---|---|---|
| s01 | 1 | `I am agree` → `I agree` |
| s02 | 1 | `She go` → `She goes` |
| s03 | 1 | `discuss about` → `discuss` |
| s04 | 1 | `more better` → `better` |
| s05 | 0 | 只有填充词，无可判定错误 |
| s06 | 0 | 低于 `min_words`，整段跳过 |
| s07 | 2 | grammar + word 各 1 |
| s08 | 1 | 同类重复被 `max_per_type` 截断 |
| s09 | 1 | 标点/大小写差异不影响 evidence 命中 |
| s10 | 2 | grammar + word 各 1 |

### 4. 反向验证：不合约定的产出必须被丢弃

```bash
python3 - <<'PY'
import sys; sys.path.insert(0, "scripts")
import annotate as ann

cfg = dict(ann.DEFAULT_CONFIG)
text = "I am agree with you and we should discuss about it"
cases = {
    "evidence 不在原文": {"type": "grammar", "subtype": "x", "evidence": "totally absent", "suggestion": "x", "confidence": 0.9},
    "只差格式": {"type": "word", "subtype": "x", "evidence": "discuss about", "suggestion": "Discuss about", "confidence": 0.9},
    "填充词": {"type": "word", "subtype": "x", "evidence": "um", "suggestion": "uh", "confidence": 0.9},
    "低置信度": {"type": "grammar", "subtype": "x", "evidence": "I am agree", "suggestion": "I agree", "confidence": 0.1},
}
for name, item in cases.items():
    kept = ann.validate([item], text, cfg)
    print(name, "->", len(kept), "(应为 0)")
PY
```

**预期**：四行全部输出 `0`。

### 5. 反向验证：模板式输出被解析、代码围栏被剥掉

```bash
python3 - <<'PY'
import sys; sys.path.insert(0, "scripts")
import annotate as ann
print(ann.parse_json_object('```json\n{"items": []}\n```'))
print(ann.parse_json_object("no json here"))
PY
```

**预期**：第一行打印 `{'items': []}`，第二行打印 `None`。

### 6. live 模式（可选，消耗额度）

```bash
export DASHSCOPE_API_KEY=<你的密钥>
python3 scripts/annotate.py --input examples/input.json
```

**预期**：返回结构相同的 JSON；`items` 数量可能多于 mock（模型能识别更多模式），但每条 `evidence` 必须是原文子串。

**不做 live 也可以验收**：CI 与本流程全部走 mock。

### 7. 反向验证：无密钥必须明确失败

```bash
env -u DASHSCOPE_API_KEY python3 scripts/annotate.py --input examples/input.json; echo "exit=$?"
```

**预期**：打印 `dashscope API key is not set in the environment`，`exit=1`，不得静默返回空结果。

## 失败排查

| 现象 | 原因 | 处理 |
|---|---|---|
| `ModuleNotFoundError: annotate` | 未在技能目录下运行 | `cd skills/spoken-error-annotation` 后再跑 |
| mock 输出与 `examples/output.json` 不一致 | 改了规则表或默认阈值 | 同步更新示例文件，或回退改动 |
| live 模式返回非 JSON | 模型未按契约输出 | 脚本会报 `model returned no JSON object`，重试或换模型 |
| `wpm` 为 null | 输入没有 `duration_s` | 属预期；需要速率就补 `duration_s` |

## 保密复核（对应 3.6）

- [ ] `references/rubric.md` 按三项客观检验组织，未沿用生产的类别优先顺序
- [ ] 无题库、无场景人设、无评分权重、无话术模板
- [ ] 默认阈值与生产不同（`min_words=6`、`max_items=3`、`max_per_type=1`、`min_confidence=0.75`）
- [ ] 不读写数据库、不持久化
- [ ] 仓库根目录 `python3 scripts/check_assets.py` 返回 `OK`

## 通过标准

- [ ] 12 条单测全过
- [ ] mock 输出与 `examples/output.json` 完全一致
- [ ] 10 条样例条数与对照表一致
- [ ] 四类不合约定产出全部被丢弃
- [ ] 无密钥时明确失败且退出码非 0
- [ ] 保密复核五项全绿
