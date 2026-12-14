# 人工测试流程（manual test runbooks）

每个阶段交付后，都必须在这里生成一份可照着执行、可判定通过与否的人工测试流程文档。
自动测试（CI / unittest）覆盖不到的「真实操作路径」全部写在这里，例如账号授权、发布表单、
仓库配置、外部平台链接。

## 文档命名

```
docs/manual-test/p<阶段号>-<主题>.md
```

## 每份文档必须包含

1. **覆盖范围**：对应方案里的验收编号（如 3.3、3.6）
2. **前置条件**：账号、环境变量、已安装工具
3. **步骤**：编号 + 可直接粘贴的命令或点击路径
4. **预期结果**：每一步的正常输出或页面状态
5. **反向验证**：至少一条「故意做错应该报错」的检查
6. **失败排查**：常见现象 → 原因 → 处理
7. **通过标准**：可打勾的 checklist

## 阶段清单

| 阶段 | 文档 | 状态 |
|---|---|---|
| P0 账号与格式侦察 | [p0-accounts-and-format.md](p0-accounts-and-format.md) | 已完成 |
| P1 仓库与 CI | [p1-repository-and-ci.md](p1-repository-and-ci.md) | 已完成 |
| P3 Plugin `error-state-machine` | [p3-error-state-machine.md](p3-error-state-machine.md) | 已完成 |
| P4 Skill `spoken-error-annotation` | [p4-spoken-error-annotation.md](p4-spoken-error-annotation.md) | 已完成 |
| P2 Connector `tencent-asr-streaming` | [p2-tencent-asr-streaming.md](p2-tencent-asr-streaming.md) | 已完成 |
| P5 WorkSwarm 装配 | 待补 | 未开始 |
| P6 PR | 待补 | 未开始 |
| P7 Agentic Hub 发布 | 待补 | 未开始 |
| P8 材料联动 | 待补 | 未开始 |

## 规则

- 文档中**不得**出现个人邮箱、密钥、内部路径、生产参数值。
- 涉及账号的步骤只写「平台 + 账号名」，邮箱用 `<CLA 邮箱>` 占位。
- 每份文档写完必须跑一次 `python3 scripts/check_assets.py`（仓库根目录）确认不触发泄漏守卫。
