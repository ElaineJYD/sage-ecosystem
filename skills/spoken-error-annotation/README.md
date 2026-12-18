# spoken-error-annotation

把一段英文口语转写变成一小串可机器校验的错误条目，每条都带可定位的原文片段和具体改写。零运行时依赖。

[中文](README.md) | [English](README.en.md)

## 为什么单独做成技能

多数标注提示词把三件事混在一起：什么算错误、产品最在意哪一类、怎么改写。这个技能只保留第一件和第三件，并用三项客观检验表达（可校验 / 可定位 / 可改写），产物可以直接交给任意下游错误跟踪器——例如 [`error-state-machine`](../../plugins/error-state-machine)。

## 快速开始

```bash
python scripts/annotate.py --input examples/input.json --mock
```

```json
{
  "items": [
    {"type": "grammar", "subtype": "verb_form", "evidence": "I am agree",
     "suggestion": "I agree", "confidence": 0.95},
    {"type": "word", "subtype": "collocation", "evidence": "discuss about",
     "suggestion": "discuss", "confidence": 0.9}
  ],
  "metrics": {"words": 15, "wpm": 100}
}
```

## live 模式

```bash
export DASHSCOPE_API_KEY=...        # 或配合 --provider openai 使用 OPENAI_API_KEY
python scripts/annotate.py --input examples/input.json
```

可选：`DASHSCOPE_MODEL` / `OPENAI_MODEL` 覆盖模型名。

## 输入

```json
{
  "transcript": "...",
  "context": "可选自由文本",
  "duration_s": 9,
  "config": {"min_words": 6, "max_items": 3, "max_per_type": 1}
}
```

`duration_s` 只用于计算 `metrics.wpm`；不填则 `wpm` 为 `null`。

## 测试

```bash
python -m unittest discover -s tests -v
```

12 条用例：10 条自写样例、8 个校验边界并入 3 个测试、1 条 CLI 端到端。不联网、不需要凭据。

## 设计说明

- 生成后统一做校验：模型编造的 `evidence` 片段会被丢弃，不会污染下游存储。
- 「无错误」用空的 `items` 数组表达，技能不会为了显得有产出而硬猜。
- 错误分类只保留 `grammar` 与 `word`，因为这两类只看文本就能判定。

## 已知限制

- 基于字符串的 evidence 匹配：ASR 误转写可能掩盖真实错误。
- `--mock` 只覆盖少量教科书式错误模式。
- 模型输出不合约时直接拒绝，不做修补。
- 不做发音、语调、流利度与内容评价。

## 许可证

Apache-2.0——见 [`LICENSE`](../../LICENSE) 与 [`NOTICE`](../../NOTICE)。
