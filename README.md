# sage-ecosystem

[中文](README.md) | [English](README.en.md)

面向 [openJiuwen](https://openjiuwen.com/) 的通用生态资产，可在 WorkSwarm 中装配使用，也可发布到 Agentic Hub。

| 资产 | Hub 类型 | 用途 |
|---|---|---|
| `connectors/tencent-asr-streaming` | 连接器 | 把腾讯云实时流式语音识别封装成可被智能体调用的连接器：请求签名、WS 分帧、16 kHz PCM、句尾判定、4008 重连、一次性文件转写 |
| `skills/spoken-error-annotation` | 技能 | 用通用评分口径与严格 JSON 契约，对口语转写文本做错误标注 |
| `plugins/error-state-machine` | 插件 | 通用的 `open / fixed / postponed` 状态机，到期策略可注入，附带 SQLite 适配 |

## 状态

| 资产 | 状态 |
|---|---|
| `plugins/error-state-machine` | 可用 —— 23 条离线用例 |
| `skills/spoken-error-annotation` | 可用 —— 12 条离线用例 |
| `connectors/tencent-asr-streaming` | 可用 —— 28 条离线用例 |

每件资产都自带离线用例、合成示例，不依赖网络。

## 这个仓库是什么、不是什么

- 它是一组**通用、自包含的参考资产**。每件都能独立运行、离线测试，且不含业务策略。
- 它**不是**任何商业产品的生产实现。资产是等价改写：机制同类，内容不同。场景数据、题库、评分权重、等级线、调优后的 prompt 与用户数据均已刻意排除。
- 它**不含**任何用户数据、转写文本、学习者错误记录或凭据。

## 使用方式

各资产的用法写在各自的 `README.md` / `SKILL.md` 里。CI 只跑离线检查；需要真实 API 密钥的部分均为可选，由本地手动执行。

## 许可

Apache-2.0，见 [LICENSE](LICENSE)。品牌名称与数据不在授权范围内，见 [NOTICE](NOTICE)。
