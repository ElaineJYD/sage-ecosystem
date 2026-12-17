# tencent-asr-streaming

腾讯云实时语音识别（ASR v2）连接器，面向 openJiuwen / WorkSwarm 打包。只做协议层，不含产品逻辑。

[中文](README.md) | [English](README.en.md)

## 为什么做成连接器

腾讯实时 ASR 是一条有状态的 WebSocket，自带一套签名方案和句尾信号。每次集成都会重踩三个坑：签名串里重复拼了域名（`4002`）、15 秒没发音频帧（`4008`）、发送端慢把接收循环堵死。这个连接器把这三件事收在内部，调用方只需要关心文本。

## 安装

```bash
pip install -e .
```

`websockets` 只在真正建立连接时才导入；离线测试只用标准库。

## 配置

```bash
export TENCENT_APPID=...
export TENCENT_SECRET_ID=...
export TENCENT_SECRET_KEY=...
export ENGINE_MODEL_TYPE=16k_en    # 可选
```

凭据在调用时读取，不在导入时读取。本地建议放进 `.env`（仓库 `.gitignore` 已排除），用 `set -a; . ./.env; set +a` 加载，不要把真实值写进命令或提交。

## 转写单个文件

```bash
python examples/transcribe_file.py examples/demo.wav
```

或走工具面（`src` 布局未安装时需要 `PYTHONPATH=src`）：

```bash
PYTHONPATH=src python -m tencent_asr_connector.server --port 8098
curl -fsS localhost:8098/tool -d '{"tool":"asr_transcribe_file","args":{"path":"examples/demo.wav"}}'
```

## 在代码里流式调用

```python
import asyncio
from tencent_asr_connector import StreamSession

async def main():
    session = StreamSession(appid="...", secret_id="...", secret_key="...",
                            on_final=print)
    await session.open()
    await session.push(pcm_chunk)      # 16 kHz 单声道 16-bit
    text = await session.finish()
    print(text)

asyncio.run(main())
```

## 通过 MCP 接入

本目录同时是一个可直接发布的 MCP 连接器包：

| 文件 | 作用 |
|---|---|
| `manifest.json` | 资产元数据，`package_type` 为 `mcp`，指向 `mcp.json` 与 `token-schema.json` |
| `mcp.json` | 宿主启动方式：`python3 -u bootstrap.py`，凭据通过环境变量注入 |
| `token-schema.json` | 凭据表单：APPID、SecretId、SecretKey |
| `bootstrap.py` | 启动脚本，把 `src/` 加入 `sys.path` 后运行 MCP stdio server |
| `icon.png` | 512×512 图标 |

本机自测（不联网）：

```bash
printf '%s\n' \
  '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}' \
  '{"jsonrpc":"2.0","id":2,"method":"tools/list"}' | python3 -u bootstrap.py
```

期望两行 JSON：第一行 `protocolVersion` 与 `serverInfo`，第二行四个工具定义。

## 错误处理

腾讯的业务错误以 JSON 帧下发（`code != 0`）；发完最后一帧后，它**不发 WebSocket close frame** 就断开，客户端只能看到 `1006`。这两种情况都由 `finish()` 抛 `AsrError`：

```python
from tencent_asr_connector import AsrError

try:
    text = await session.finish()
except AsrError as exc:
    print(exc.code, exc.close_code, exc)   # 4002 / 1006 ...
```

收到 `final` 标志之后的断开属于正常收尾，直接返回文本；`final` 之前的断开抛 `AsrError`（带 `close_code`），避免把残缺结果当成完整转写。

## 测试

```bash
python -m unittest discover -s tests -v
```

17 条离线用例：签名（域名重复、参数排序、HMAC 等价）、分帧、错误码、关闭语义（`final` 后 1006 返回文本、`final` 前断开抛 `AsrError`）、重连（意外断线、次数上限、正常结束不重连）、WAV 解析与 100ms 切块。

## 实测开销

仅本地开销（WAV 解析 + 100ms 切块，`examples/demo.wav`：3.46 秒音频、110,602 字节、35 块）：

```
50 次运行，单次平均 0.12 ms
```

该数值不含网络与厂商处理，只用来说明连接器本身没有可测量的额外成本。对外引用前请在自己的机器上用实际文件重测。

## 设计说明

- 传输层可注入（`connect=...`），测试全程不建网。
- 发送队列有上界，满了丢最旧的块；消费端慢不会拖住接收循环。
- `finish()` 用哨兵而不是停止标志——停止标志会和队列里未取走的块竞争，导致死锁。
- 重连跑在独立任务里，`finish()` 不会等待一个正在等重连的 reader。

## 已知限制

- 仅支持 16 kHz 单声道 16-bit PCM；不做重采样、不做立体声下混。
- 重连会丢弃断开前的转写，避免文本重复。
- 腾讯在最后一帧后不发 close frame，`1006` 属预期行为；只有收到 `final` 标志才算成功。
- 工具面的 HTTP 服务是单连接示例；无并发、无鉴权。

## 许可证

Apache-2.0——见 [`LICENSE`](../../LICENSE) 与 [`NOTICE`](../../NOTICE)。
