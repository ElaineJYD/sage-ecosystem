# P1 人工测试：仓库与 CI

覆盖：方案 P1（仓库初始化、许可证、泄漏守卫、CI）。
目标：确认仓库是干净的公开候选状态、守卫可用、提交身份正确。

## 前置条件

- 本机已配置 GitHub SSH key（`ssh -T git@github.com` 返回 `Hi ElaineJYD!`）
- 仓库 `sage-ecosystem` 已在 GitHub 创建（当前为私有）

## 步骤

### 1. 克隆并检查历史

```bash
cd /tmp
git clone git@github.com:ElaineJYD/sage-ecosystem.git
cd sage-ecosystem
git log --oneline --reverse
```

**预期**：第一条是初始化提交（`chore: initialize ...`），后续按资产粒度递增；**不应**出现调试过程、prompt 试错、个人临时提交。

### 2. 核对文件与许可证

```bash
ls
head -5 LICENSE
cat NOTICE
grep -n "What this repository is" README.md
```

**预期**：

- `LICENSE` 为 Apache License 2.0 全文
- `NOTICE` 含三条限制：品牌不授权、数据不授权、通用等价物声明
- `README.md` 有「What this repository is — and is not」章节
- 存在 `docs/format-notes.md`

### 3. 泄漏守卫正向

```bash
python3 scripts/check_assets.py
```

**预期**：`OK: no structural leaks found under ...`

### 4. 泄漏守卫反向（必须能拦住）

```bash
touch tmp_should_fail.db
python3 scripts/check_assets.py; echo "exit=$?"
rm tmp_should_fail.db
```

**预期**：输出 `FAIL: leak guard found ...` 且 `exit=1`；删除临时文件后重跑恢复 `OK`。

### 5. 提交身份

```bash
git log -1 --format='%an <%ae>'
```

**预期**：作者名为 `ElaineJYD`，邮箱与 CLA 签署邮箱一致。

### 6. CI

1. 打开 GitHub 仓库 → Actions
2. 查看 `ci` 工作流最近一次运行

**预期**：绿色；两个步骤 `Leak guard` 与 `Offline asset tests` 均通过。

**若 private 仓库 Actions 被禁用**：在 Settings → Actions 中启用后重新运行。

## 失败排查

| 现象 | 原因 | 处理 |
|---|---|---|
| `git push` 提示 `could not read Username` | HTTPS 远端未配置凭据 | `git remote set-url origin git@github.com:ElaineJYD/sage-ecosystem.git` |
| 守卫对文档报 FAIL | 文档里写了被禁路径/密钥样例 | 改成占位符后重跑 |
| CI 未触发 | Actions 关闭或分支过滤不匹配 | 检查 `.github/workflows/ci.yml` 的 `on.push.branches` |

## 通过标准

- [ ] 历史从初始化提交开始，无调试/试错提交
- [ ] Apache-2.0 与 NOTICE 三条限制齐全
- [ ] 守卫正向 `OK`、反向 `exit=1`
- [ ] 最近一次提交作者邮箱与 CLA 邮箱一致
- [ ] CI 最近一次运行绿色
