---
name: tencent-asr-streaming
description: Stream 16 kHz mono PCM to Tencent Cloud real-time ASR and get sentence-level transcripts, with request signing, framing, bounded reconnect and one-shot WAV transcription. Use when an agent needs live speech-to-text from Tencent Cloud. Do NOT use for endpointing policy, term normalisation, hotword tuning, audio storage, or pronunciation assessment.
version: 1.0.1
author: ElaineJYD
tags:
  - asr
  - speech
  - tencent-cloud
  - websocket
---

# tencent-asr-streaming

A thin connector around Tencent Cloud's real-time ASR v2 WebSocket protocol.

## Tools

| Tool | Input | Output |
|---|---|---|
| `asr_stream_open` | `engine?`, `sample_rate=16000`, `channels=1` | `session_id` |
| `asr_stream_push` | `session_id`, `pcm_b64` | `queued` |
| `asr_stream_finish` | `session_id`, `timeout?` | `text` |
| `asr_transcribe_file` | `path`, `chunk_ms?` | `text`, `sample_rate`, `bytes` |

## Quick start

```bash
python -m tencent_asr_connector.server --port 8098
curl -s localhost:8098/tool -d '{"tool":"asr_transcribe_file","args":{"path":"examples/demo.wav"}}'
```

Requires `TENCENT_APPID`, `TENCENT_SECRET_ID`, `TENCENT_SECRET_KEY` in the
environment. They are read at call time, never at import.

## What it handles

- Request signing: `asr.cloud.tencent.com/asr/v2/{appid}?{sorted query}`, then
  `base64(hmac_sha1(secret_key, signstring))` appended as `signature`.
- Framing: 16 kHz, 16-bit, mono PCM; `slice_type == 2` marks a sentence final.
- Backpressure: a bounded queue drops the oldest chunk instead of blocking the reader.
- Reconnect: unexpected close → up to 3 attempts, then a single `on_error`.

## Troubleshooting

| Symptom | Cause |
|---|---|
| `4002` signature error | The signed string duplicated the host, e.g. `asr.cloud.tencent.com/asr.cloud.tencent.com/...` |
| `4008` timeout | More than ~15 s without audio frames; reconnect is automatic but audio in flight is lost |
| `1006 no close frame` after `final` | Normal: Tencent closes without a close frame; the connector returns the transcript |
| `1006 no close frame` before `final` | Raised as `AsrError` with `close_code=1006`; the transcript would be truncated |
| Empty transcript | Wrong sample rate / channel layout, or the file is silent |
| `vad` never segments | Do not set `vad_silence_time` explicitly on the `16k_en` engine |

## Deliberately out of scope

- Semantic endpointing (deciding "has the user finished speaking?").
- Term normalisation / hotword lists — vendor vocabulary tuning belongs to the caller.
- Audio persistence, error callbacks, session state machines.
- Pronunciation or fluency scoring.

## Known limitations

- Only 16 kHz mono 16-bit PCM WAV input is accepted; no resampling.
- Reconnect resets the accumulated transcript, so text from the dropped socket is lost.
- The standalone HTTP server is single-request-at-a-time, for demos and tests.
- No TLS termination or auth on the local HTTP wrapper.

## License

Apache-2.0. See the repository `LICENSE` and `NOTICE`.
