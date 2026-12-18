# error-state-machine

面向「反复出错的条目」的 `open / fixed / postponed` 状态机，到期策略以参数注入，附带 SQLite 适配器。运行时零依赖，只用标准库。

[中文](README.md) | [English](README.en.md)

## 为什么拆出来

多数「间隔复习」实现把判定和排期写死在同一个模块里，结果两边都复用不了。这里只保留状态机：

- **判定归调用方**：插件只接收 `pass` / `fail` / `unknown`。
- **排期归配置**：到期天数在调用时注入。
- **存储归适配器**：本仓给 SQLite，换存储只需实现同样三个方法。

## 安装

```bash
pip install -e .
```

## 发布形态（Agentic Hub 插件）

包根目录的 `manifest.json` 声明 `package_type: "plugin"`，包含一个 prompt section 和六个工具类（`tools/esm_tools.py`）。宿主导入该文件并以无参方式实例化，因此运行时配置全部来自环境变量：

| 变量 | 是否必填 | 含义 |
|---|---|---|
| `ESM_DB_PATH` | 必填 | 存放条目的 SQLite 文件 |
| `ESM_POLICY_FILE` | 必填 | 含 `fail_delay_days` / `recurrence_due_days` 的 JSON 文件 |

两项都没有默认值：缺任意一项都会在读写之前直接抛错。每个工具每次调用新开一条连接、用完即关，宿主并发调用时不会共享同一条写连接。

目录结构：

```
manifest.json          package_type / id / prompt_sections / tools / metadata
prompt_sections/       guidance.md，注入宿主提示词的用法说明
tools/esm_tools.py     六个 openjiuwen Tool 子类，宿主入口
src/esm/               状态机、SQLite 适配器、独立 HTTP 服务
examples/              策略样例与可直接运行的示例
tests/                 布局契约（标准库）+ 宿主适配层契约
```

下面的独立 HTTP 服务只用于离线调试与命令行，不是发布入口。

## 起独立服务

```bash
python -m esm.server --db /tmp/esm.db --policy examples/policy.example.json
```

```bash
curl -s localhost:8099/tool \
  -H 'Content-Type: application/json' \
  -d '{"tool":"esm_upsert","args":{"user_id":"u1","evidence":"I am agree with you"}}'
```

完整走查见 [`examples/run_demo.py`](examples/run_demo.py)。

## 工具

`esm_upsert`、`esm_apply_outcome`、`esm_due`、`esm_stats`、`esm_restore`、`esm_postpone`，输入输出契约见 [`SKILL.md`](SKILL.md)。

## 测试

```bash
python -m unittest discover -s tests -v
```

离线用例不需要网络与密钥。装了 `openjiuwen` 的解释器会额外跑三条宿主适配层用例，没有则自动跳过。

## 设计取舍

- `meta` 是自由 JSON，状态机从不解释它。
- `unknown` 是一等结果：它不写库，所以「判不出」不会把条目悄悄标成已修正。
- 复发是独立迁移、独立到期天数，产品可以把「修好后又犯」与「一直没修好」分开处理。

## 已知限制

- 假设 SQLite 单写者使用。
- `(user_id, evidence)` 精确字符串唯一，不做模糊去重。
- 除 `retest_count` 与时间戳外不留审计历史。
- 时间只输出 ISO-8601 UTC，不做时区处理。

## 许可证

Apache-2.0，见 [`LICENSE`](../../LICENSE) 与 [`NOTICE`](../../NOTICE)。
