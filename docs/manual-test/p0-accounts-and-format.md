# P0 人工测试：账号与发布格式

覆盖：方案 P0.1（格式侦察）与 P0.2（账号与 CLA）。
目标：确认三个账号可用、发布格式结论与实际界面一致、提交身份正确。

## 前置条件

- 浏览器已登录 GitHub 账号 `ElaineJYD`
- 已注册 GitCode 账号 `ElaineJYD`，并签署个人 CLA
- 本机可访问 `https://agentichub.openjiuwen.com`

## 步骤

### 1. Agentic Hub 登录状态

1. 打开 `https://agentichub.openjiuwen.com`
2. 看右上角

**预期**：显示账号按钮 `ElaineJYD`，不是「登录」。

**若显示「登录」**：点「使用 GitHub 登录」，在弹出页完成 GitHub 授权后应自动回调。

### 2. 发布表单字段核对（只读，不提交）

1. 登录状态下点右上角「发布」
2. 逐项核对下表
3. 核对完成后点关闭，**不要提交**

| 项 | 预期 |
|---|---|
| 表单标题 | 发布（Swarm Skill） |
| 发布类型下拉 | 8 项：Swarm Skill / Skill / 插件 / 连接器 / 专家 / 专家团 / 系统插件 / 应用 |
| 必填字段 | 包名、版本号、显示名（三项带 `*`） |
| 目录要求 | 提示须含根级 `SKILL.md`，平台自动生成 `plugin.yaml` 并打包 zip |
| 图标 | PNG，≤ 5MB |
| 校验和 | SHA-256 由平台计算，只读显示 64 位十六进制 |
| 可见性 | 公开 / 私有可选 |

**若字段与上表不符**：说明平台已改版，需更新 `docs/format-notes.md` 与方案 P0.1 后再动手写资产。

### 3. GitCode 与 CLA

1. 打开 `https://gitcode.com/openJiuwen/community`
2. 进个人中心，核对「电子邮件」一栏
3. 打开 `https://www.openjiuwen.com/contribute`，查看「签署CLA」章节

**预期**：个人中心邮箱已验证；CLA 已签署（重复进入应显示已签状态或不再要求签署）。

### 4. 提交身份一致性

在本地仓库执行：

```bash
git config --get user.name
git config --get user.email
```

**预期**：`user.name` 为 `ElaineJYD`；`user.email` 与 CLA 签署邮箱、GitCode 个人中心邮箱完全一致。

**不一致的后果**：GitCode 上的 PR 会被 CLA bot 拦截，需要在 PR 里评论 `/check-cla`，仍不一致则 PR 无法合入。

## 反向验证

- 故意用另一个邮箱提交一次并推送分支到自己的 fork，观察 PR 是否被 CLA bot 标记为未覆盖。验证后删除该分支。

## 失败排查

| 现象 | 原因 | 处理 |
|---|---|---|
| Hub 点 GitHub 登录后停在 GitHub 登录页 | 浏览器没有 GitHub 登录态 | 先登录 GitHub，再回到 Hub 授权 |
| Hub 右上角仍显示「登录」 | OAuth 回调未完成 | 重新点一次授权，允许弹窗 |
| GitCode 找不到 CLA 入口 | 社区仓 README 已改版 | 从 `openjiuwen.com/contribute` 的贡献地图进入 |

## 通过标准

- [ ] Hub 右上角显示 `ElaineJYD`
- [ ] 发布表单的 8 种类型、3 个必填项、`SKILL.md` 要求与本文一致
- [ ] GitCode 邮箱已验证、CLA 已签
- [ ] 本地 `user.email` 与 CLA 邮箱一致
