# tencent-asr-streaming

Real-time speech-to-text connector for Tencent Cloud ASR v2, packaged for
openJiuwen / WorkSwarm. Protocol layer only — no product logic.

[中文](README.md) | [English](README.en.md)

## Why a connector

Tencent's real-time ASR is a stateful WebSocket with a custom signing scheme and
a sentence-final signal. Every integration re-implements the same three hazards:
a duplicated host in the signed string (`4002`), missing frames for 15 seconds
(`4008`), and blocking the reader when the sender is slow. This connector isolates
those three, so the caller only deals with text.

## Install

```bash
pip install -e .
```

`websockets` is only imported when a live connection is made; offline tests run
with the standard library alone.

## Configure

```bash
export TENCENT_APPID=...
export TENCENT_SECRET_ID=...
export TENCENT_SECRET_KEY=...
export ENGINE_MODEL_TYPE=16k_en    # optional
```

Credentials are read at call time, never at import. Keep them in a local `.env`
(already excluded by the repository `.gitignore`) and load it with
`set -a; . ./.env; set +a`; never paste real values into commands or commits.

## Transcribe one file

```bash
python examples/transcribe_file.py examples/demo.wav
```

Or through the tool surface (needs `PYTHONPATH=src` when the `src` layout is not
installed):

```bash
PYTHONPATH=src python -m tencent_asr_connector.server --port 8098
curl -fsS localhost:8098/tool -d '{"tool":"asr_transcribe_file","args":{"path":"examples/demo.wav"}}'
```

## Stream from code

```python
import asyncio
from tencent_asr_connector import StreamSession

async def main():
    session = StreamSession(appid="...", secret_id="...", secret_key="...",
                            on_final=print)
    await session.open()
    await session.push(pcm_chunk)      # 16 kHz mono 16-bit
    text = await session.finish()
    print(text)

asyncio.run(main())
```

## Use as an MCP connector

This directory is also a publishable MCP connector package:

| File | Purpose |
|---|---|
| `manifest.json` | Asset metadata, `package_type: mcp`, points at `mcp.json` and `token-schema.json` |
| `mcp.json` | How the host starts it: `python3 -u bootstrap.py`, credentials injected as env vars |
| `token-schema.json` | Credential form: APPID, SecretId, SecretKey |
| `bootstrap.py` | Puts `src/` on `sys.path`, then runs the MCP stdio server |
| `icon.png` | 512×512 icon |

Offline self-check:

```bash
printf '%s\n' \
  '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}' \
  '{"jsonrpc":"2.0","id":2,"method":"tools/list"}' | python3 -u bootstrap.py
```

Expect two JSON lines: `protocolVersion` plus `serverInfo`, then the four tool definitions.

## Errors

Tencent sends business errors as JSON frames (`code != 0`) and, after the last
frame, closes the socket **without a WebSocket close frame** — the client only
sees `1006`. Both are surfaced as `AsrError` from `finish()`:

```python
from tencent_asr_connector import AsrError

try:
    text = await session.finish()
except AsrError as exc:
    print(exc.code, exc.close_code, exc)   # 4002 / 1006 ...
```

A close **after** the `final` flag is normal completion and returns the text; a
close **before** it raises `AsrError` (with `close_code`), so a truncated result
is never mistaken for a full transcript.

## Tests

```bash
python -m unittest discover -s tests -v
```

17 offline cases: signing (host duplication, sort order, HMAC equality), framing,
error-code reporting, close semantics (1006 after `final` returns text, close
before `final` raises `AsrError`), reconnect (unexpected close, bounded attempts,
no reconnect after a clean finish), WAV parsing and 100 ms chunking.

## Measured overhead

Local only (WAV parse + 100 ms chunking, `examples/demo.wav`: 3.46 s audio,
110,602 bytes, 35 chunks):

```
50 runs, mean 0.12 ms per call
```

This number excludes network and vendor processing; it only shows that the
connector itself does not add measurable cost. Re-measure on your machine with
your own file before quoting it.

## Design notes

- Transport is injected (`connect=...`), so tests never open a socket.
- The send queue is bounded and drops the oldest chunk; a slow consumer cannot
  stall the reader.
- `finish()` uses a sentinel rather than a stop flag — a flag can race with an
  item still in the queue and deadlock.
- Reconnection runs as its own task, so `finish()` never waits on a reader that is
  itself waiting to reconnect.

## Known limitations

- 16 kHz mono 16-bit PCM only; no resampling or stereo downmix.
- Reconnect discards the pre-close transcript to avoid duplicated text.
- Tencent does not send a WebSocket close frame after the final frame, so a
  `1006` close is expected; only a `final` flag makes it count as success.
- Single-connection demo server; no concurrency, no auth.

## License

Apache-2.0 — see [`LICENSE`](../../LICENSE) and [`NOTICE`](../../NOTICE).
