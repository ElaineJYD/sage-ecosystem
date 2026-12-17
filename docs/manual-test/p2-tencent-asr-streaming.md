# P2 人工测试：`tencent-asr-streaming` Connector

覆盖：方案 P2 / 验收 3.1（脱离 Sage 可运行、离线 mock 全绿、4008 三次内重连、live 转写非空）、关闭语义（final 后 1006 属正常收尾，final 前断开抛 `AsrError`）、发布形态（`manifest.json` + `mcp.json` 被 Hub 识别、stdio MCP 入口可用）。
目标：先证明离线可验，再按宿主真实入口跑一次 live，最后确认打包与仓库一致。

## 前置条件

- Python 3.9+
- 离线部分：不需要任何密钥
- live 部分：腾讯云 ASR 的 `TENCENT_APPID` / `TENCENT_SECRET_ID` / `TENCENT_SECRET_KEY`（只放环境变量，不写文件）

```bash
cd sage-ecosystem/connectors/tencent-asr-streaming
```

## 步骤

### 1. 离线单测（28 条，不联网）

```bash
python3 -m unittest discover -s tests -v
```

**预期**：`Ran 28 tests` 且 `OK`。三组覆盖：

| 组 | 条数 | 覆盖内容 |
|---|---|---|
| 流式与协议 | 17 | 签名（重复域名、参数排序、HMAC 等价）、分帧、错误码、关闭语义（final 后 1006 返回文本 / final 前断开抛 `AsrError`）、重连（意外断线 / 上限 / 正常结束不重连）、WAV 解析与 100ms 切块 |
| MCP stdio | 6 | `initialize`、`tools/list`、`tools/call`、未知工具、缺参数、多会话并发 |
| 包布局 | 5 | `package_type=mcp`、`integration`/`credentials` 指向的文件存在、`icon.png` 为 512×512 且 ≤5MB、`mcp.json` 的启动脚本存在且注入 `src/`、`token-schema` 字段与 `mcp.json` 环境变量一一对应 |

### 2. 单看签名：不能重复拼域名

```bash
python3 - <<'PY'
import sys; sys.path.insert(0, "src")
from tencent_asr_connector import sign
params = sign.build_params(secret_id="AKID_PLACEHOLDER", timestamp=1700000000, nonce=1, voice_id="v1")
src = sign.sign_string("1400000001", params)
print(src)
print("host count =", src.count("asr.cloud.tencent.com"))
PY
```

**预期**：`host count = 1`，且字符串以 `asr.cloud.tencent.com/asr/v2/1400000001?` 开头。出现 2 次就是 4002 的根因。

### 3. 检查示例 WAV 格式

```bash
python3 - <<'PY'
import sys; sys.path.insert(0, "src")
from tencent_asr_connector import read_wav
rate, channels, pcm = read_wav("examples/demo.wav")
print(rate, channels, len(pcm))
PY
```

**预期**：`16000 1 <字节数>`，字节数约为 `秒数 × 32000`。

### 4. 反向验证：非 16k 输入必须报错

```bash
python3 - <<'PY'
import sys; sys.path.insert(0, "src")
from tencent_asr_connector import read_wav
import wave
with wave.open("/tmp/stereo.wav", "wb") as f:
    f.setnchannels(2); f.setsampwidth(2); f.setframerate(16000)
    f.writeframes(b"\x00" * 6400)
try:
    read_wav("/tmp/stereo.wav")
except ValueError as exc:
    print("rejected:", exc)
PY
```

**预期**：打印 `rejected: unsupported channel count 2; mono required`，不得静默重采样。

### 5. live 转写示例音频（消耗少量额度）

三个变量二选一填入，**不要保留尖括号占位符**（zsh 会把 `<...>` 当成重定向，报 `parse error near '\n'`）：

```bash
export TENCENT_APPID='你的appid'
export TENCENT_SECRET_ID='你的secretid'
export TENCENT_SECRET_KEY='你的secretkey'
```

已有 env 文件时直接加载，避免明文粘贴：

```bash
set -a; . /path/to/your/.env; set +a
```

然后运行：

```bash
python3 examples/transcribe_file.py examples/demo.wav
```

**预期**：输出 JSON，`text` 非空且与 `examples/demo.wav` 的内容大意一致（示例音频为合成语音）。腾讯在 final 帧后不发 close frame，连接会以 `1006` 结束，这属正常收尾，脚本应正常打印结果，不得出现 traceback。

`examples/demo.wav` 由 macOS `say` + `afconvert` 生成，内容为一句含两处典型错误的英文，仅用于跑通链路，不参与任何评测。

### 6. 反向验证：缺密钥必须明确失败

```bash
env -u TENCENT_APPID -u TENCENT_SECRET_ID -u TENCENT_SECRET_KEY \
  python3 examples/transcribe_file.py examples/demo.wav; echo "exit=$?"
```

**预期**：`RuntimeError: Tencent ASR is not configured: TENCENT_APPID, ...`，退出码非 0。

### 7. 通过 HTTP 工具面调用（可选）

`src` 布局未安装时需要 `PYTHONPATH=src`，否则报 `No module named 'tencent_asr_connector'`：

```bash
PYTHONPATH=src python3 -m tencent_asr_connector.server --port 8098
```

看到 `asr connector listening on http://127.0.0.1:8098/tool` 后，**另开一个终端**再调用（服务在前台运行，同终端里敲 curl 会排在它后面）：

```bash
curl -fsS localhost:8098/tool -d '{"tool":"asr_transcribe_file","args":{"path":"examples/demo.wav"}}'
```

**预期**：`{"ok":true,"result":{"text":"...","sample_rate":16000,"bytes":...}}`。`-f` 让 HTTP 错误直接报出来，避免服务没起时静默无输出。端口被占用时 `lsof -ti tcp:8098 | xargs kill`。停止服务用 `Ctrl+C`。

### 8. MCP stdio 入口冒烟（离线，宿主的真实入口）

```bash
printf '%s\n' \
  '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}' \
  '{"jsonrpc":"2.0","id":2,"method":"tools/list"}' | python3 -u bootstrap.py
```

**预期**：两行 JSON。第一行含 `protocolVersion`（`2024-11-05`）与 `serverInfo`；第二行是四个工具 `asr_stream_open / asr_stream_push / asr_stream_finish / asr_transcribe_file`。宿主按 `mcp.json` 的 `command` + `args` 启动即可，不需要 `pip install`。

### 9. MCP 路径 live 转写（消耗少量额度）

先按步骤 5 加载凭据，再走宿主入口：

```bash
printf '%s\n' \
  '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}' \
  '{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"asr_transcribe_file","arguments":{"path":"examples/demo.wav"}}}' \
  | python3 -u bootstrap.py
```

**预期**：`result` 里的文本与步骤 5 一致，无 traceback。两条必须同时通过——CLI 能跑不等于宿主能跑。

### 10. 打包与版本一致性

```bash
cd ../.. && python3 scripts/check_assets.py; echo "exit=$?"

python3 - <<'PY'
import json, re, tomllib, pathlib
d = pathlib.Path("connectors/tencent-asr-streaming")
print("manifest", json.loads((d / "manifest.json").read_text())["version"])
print("pyproject", tomllib.loads((d / "pyproject.toml").read_text())["project"]["version"])
print("skill", re.search(r"^version:\s*(\S+)", (d / "SKILL.md").read_text(), re.M).group(1))
PY
```

打包时 zip 根级必须是这些文件，不能再套一层目录：

```bash
cd connectors/tencent-asr-streaming
find . -name __pycache__ -type d -prune -exec rm -rf {} +
zip -qr /tmp/tencent-asr-streaming-1.0.1.zip . -x "*.pyc" -x "__pycache__/*" -x ".env" -x "*.db" -x ".DS_Store"
unzip -l /tmp/tencent-asr-streaming-1.0.1.zip | grep -vE "src/|tests/|examples/"
```

**预期**：守卫 `OK` 且 `exit=0`；三处版本号都是 `1.0.1`；根级含 `manifest.json`、`mcp.json`、`token-schema.json`、`icon.png`、`bootstrap.py`、`README.md`、`README.en.md`、`SKILL.md`、`pyproject.toml`，无 `.pyc` / `.env` / `*.db`。

## 失败排查

| 现象 | 原因 | 处理 |
|---|---|---|
| 4002 签名错误 | 签名串重复拼了域名 | 用步骤 2 检查 host 只出现一次 |
| 4008 超时 | 15 秒无音频帧 | 正常流程会补帧；结束后及时 `finish()` |
| 转写为空 | 输入采样率/声道不符，或文件静音 | 用步骤 3 检查 16k 单声道 |
| `ModuleNotFoundError` | 未设 `PYTHONPATH` | `PYTHONPATH=src python3 ...` 或 `pip install -e .` |
| live 报 `websockets` 缺失 | 未安装依赖 | `pip install websockets`（离线测试不需要） |
| `zsh: parse error near '\n'` | 直接粘贴了 `<你的 appid>` 这类尖括号占位符 | 换成单引号包裹的真实值，或从 env 文件 `set -a; . file; set +a` |
| `AsrError ... close_code=1006` | 未收到 final 帧就断开，转写会残缺 | 检查网络与音频帧是否发完；final 之后的 1006 属正常收尾，不会抛错 |
| Hub 报「无法识别布局包」 | zip 根级缺 `manifest.json` / `mcp.json`，或又套了一层目录 | 用步骤 10 的审计命令确认根级文件；`cd` 进目录后 `zip .` |
| Hub 报类型不符 | `manifest.json` 的 `package_type` 不是 `mcp` | 改为 `mcp`，且 `integration.type` 为 `stdio-mcp` |
| Hub 报版本已存在 | 同包同版本已发布过 | 升 `manifest.json` 与 `pyproject.toml` 的版本号，或勾「强制覆盖」 |
| 宿主里连不上 MCP | 未装 `websockets`，或启动脚本路径不对 | 先跑步骤 8 确认；`pip install websockets` |

## 保密复核（对应 3.6）

- [x] 无语义判停策略、无业务术语归一化、无热词/场景词表
- [x] 无错误回调、无音频落盘、无会话状态机
- [x] `examples/demo.wav` 为合成语音，不含真实用户录音
- [x] 仓库根目录 `python3 scripts/check_assets.py` 返回 `OK`

## 通过标准

- [x] 28 条离线用例全过（流式 17 + MCP 6 + 包布局 5）
- [x] 签名串中 host 只出现一次
- [x] 示例 WAV 为 16k 单声道、100ms 切块正确
- [x] 非单声道输入被明确拒绝
- [x] live 转写返回非空文本，且 final 后的 1006 不产生 traceback
- [x] 未收到 final 即断开时抛 `AsrError` 且 `close_code` 有值
- [x] 缺密钥时明确失败且退出码非 0
- [x] MCP stdio 入口返回 `initialize` 与四个工具定义
- [x] MCP 路径 live 转写与 CLI 路径返回同一句文本
- [x] 打包后 zip 根级含 `manifest.json` / `mcp.json` / `token-schema.json` / `icon.png` / `bootstrap.py`，三处版本号一致
- [ ] 保密复核四项全绿

## 发布后人工验证（Hub 与宿主）

自动验证只到「包能被宿主按 `mcp.json` 启动并跑通转写」。平台侧与真实会话只能人工确认，按 H1–H6 顺序做，每步留截图。

### H1. 后台上传与字段识别

操作：Agentic Hub → 「+ 发布」→ 类型选「连接器」→ 上传 `/tmp/tencent-asr-streaming-1.0.1.zip` → 包名 `openjiuwen-tencent-asr-connector`、版本 `1.0.1`、显示名 `Tencent ASR Streaming`、可见性公开 → 提交。

判据：

- 不再出现「无法识别布局包」；
- 表单自动读出的版本、名称、描述、图标与 `manifest.json` 一致；
- 资产页类型显示「连接器」，图标正常显示不变形。

失败：布局报错回看步骤 10 的审计命令；提示版本已存在就升版本号或勾「强制覆盖」。

### H2. 下载回包与校验

操作：资产页点「下载」并解压。

判据：

- 根级文件与上传包一致；
- 无 `.env`、`*.pyc`、`*.db`；
- `shasum -a 256` 与资产页展示的校验和一致（平台若按自身规则重打包，以平台值为准，并在材料里注明）。

### H3. 宿主安装与凭据

操作：在宿主里安装该连接器 → 打开配置 → 按 `token-schema.json` 填 APPID / SecretId / SecretKey → 保存。

判据：

- 三个字段都被识别为必填；
- 保存后状态为已连接；
- 故意填错一个字符时给出明确失败提示，不得静默无响应。

### H4. 真实语音会话

操作：对宿主说 2–3 句英文，其中一句带语法错误（如 `I am agree with you`），每句说完停顿约 1 秒。

判据：

- 每句在停顿后定稿，文本不缺词；
- 记录首字到出文本的实际延迟；
- 断开网络 10 秒再恢复，能自动重连并继续转写；
- 全程无 traceback。

### H5. 控制台对账

操作：腾讯云控制台 → 语音识别 → 用量统计。

判据：

- 调用次数与刚才会话数一致；
- 用量与音频时长吻合（16 kHz × 2 字节 × 秒）；
- 子账号具备 ASR 权限，额度扣减正常。

### H6. 留痕

归档截图：资产页（作者/类型/版本）、H1 表单自动识别、H2 下载包目录、H3 配置项、H4 转写结果与延迟、H5 用量。图片放进作品包对应目录，并在本文件勾选 H1–H5、注明日期与操作者。
