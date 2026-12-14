# P2 人工测试：`tencent-asr-streaming` Connector

覆盖：方案 P2 / 验收 3.1（脱离 Sage 可运行、离线 mock 全绿、4008 三次内重连、live 转写非空）、关闭语义（final 后 1006 属正常收尾，final 前断开抛 `AsrError`）。
目标：先证明离线可验，再接真实密钥跑一次 live。

## 前置条件

- Python 3.9+
- 离线部分：不需要任何密钥
- live 部分：腾讯云 ASR 的 `TENCENT_APPID` / `TENCENT_SECRET_ID` / `TENCENT_SECRET_KEY`（只放环境变量，不写文件）

```bash
cd sage-ecosystem/connectors/tencent-asr-streaming
```

## 步骤

### 1. 离线单测（17 条，不联网）

```bash
python3 -m unittest discover -s tests -v
```

**预期**：`Ran 17 tests` 且 `OK`。覆盖签名（重复域名、参数排序、HMAC 等价）、分帧、错误码、关闭语义（final 后 1006 返回文本 / final 前断开抛 `AsrError`）、重连（意外断线 / 上限 / 正常结束不重连）、WAV 解析与 100ms 切块。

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

## 保密复核（对应 3.6）

- [ ] 无语义判停策略、无业务术语归一化、无热词/场景词表
- [ ] 无错误回调、无音频落盘、无会话状态机
- [ ] `examples/demo.wav` 为合成语音，不含真实用户录音
- [ ] 仓库根目录 `python3 scripts/check_assets.py` 返回 `OK`

## 通过标准

- [ ] 17 条离线用例全过
- [ ] 签名串中 host 只出现一次
- [ ] 示例 WAV 为 16k 单声道、100ms 切块正确
- [ ] 非单声道输入被明确拒绝
- [ ] live 转写返回非空文本，且 final 后的 1006 不产生 traceback
- [ ] 未收到 final 即断开时抛 `AsrError` 且 `close_code` 有值
- [ ] 缺密钥时明确失败且退出码非 0
- [ ] 保密复核四项全绿
