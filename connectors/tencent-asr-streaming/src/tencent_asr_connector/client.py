"""Streaming client for Tencent Cloud real-time ASR.

Transport is injected (``connect``), so tests run fully offline against a fake
socket. The only business logic here is protocol handling: framing, sentence
accumulation, and bounded reconnection.

Deliberate omissions: no semantic endpointing, no term normalisation, no audio
persistence, no hotword list. Those belong to the caller.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
from typing import Any, AsyncIterator, Awaitable, Callable

from . import sign


class TransportClosed(Exception):
    """Raised by a transport when the socket closes unexpectedly."""


class AsrError(RuntimeError):
    """Tencent ASR returned a business error, or closed before the final frame.

    ``code`` is the Tencent error code (4001/4002/4008 ...). ``close_code`` and
    ``close_reason`` come from the WebSocket close, when there was one.
    """

    def __init__(
        self,
        message: str,
        *,
        code: int | None = None,
        close_code: int | None = None,
        close_reason: str = "",
    ):
        super().__init__(message)
        self.code = code
        self.close_code = close_code
        self.close_reason = close_reason



Connector = Callable[[str], Awaitable[Any]]

# Sentinel that tells the sender loop to drain and stop; a plain stop flag can
# race with an item still sitting in the queue and deadlock `finish()`.
_STOP = object()


async def _default_connect(url: str) -> Any:
    """Lazy import so the core stays importable without websockets installed."""
    import websockets  # imported only for live use

    return await websockets.connect(url, max_size=None)


class StreamSession:
    """One ASR session = one WebSocket connection."""

    RECONNECT_LIMIT = 3
    QUEUE_SIZE = 200  # ≈ 40 s of 100 ms chunks

    def __init__(
        self,
        *,
        appid: str,
        secret_id: str,
        secret_key: str,
        engine_model_type: str = "16k_en",
        connect: Connector | None = None,
        on_partial: Callable[[str], None] | None = None,
        on_final: Callable[[str], None] | None = None,
        on_error: Callable[[str], None] | None = None,
    ):
        self._appid = appid
        self._secret_id = secret_id
        self._secret_key = secret_key
        self._engine = engine_model_type
        self._connect = connect or _default_connect
        self.on_partial = on_partial or (lambda _text: None)
        self.on_final = on_final or (lambda _text: None)
        self.on_error = on_error or (lambda _text: None)

        self.acc = ""
        self.ws: Any = None
        self._reader: asyncio.Task | None = None
        self._sender: asyncio.Task | None = None
        self._reconnect_task: asyncio.Task | None = None
        self._queue: asyncio.Queue[bytes] = asyncio.Queue(maxsize=self.QUEUE_SIZE)
        self._stop_sender = False
        self._closed = False
        self._reconnects = 0
        # 腾讯在最后一帧之后直接断连，不发 WebSocket close frame，客户端只会收到
        # 1006。final 标志用来区分「正常收尾」与「中途掉线」。
        self._final_seen = False
        self._close_exc: BaseException | None = None
        self._error: AsrError | None = None

    # -- lifecycle -----------------------------------------------------
    def url(self) -> str:
        return sign.signed_url(
            self._appid, self._secret_id, self._secret_key, engine_model_type=self._engine
        )

    async def open(self) -> None:
        self.ws = await self._connect(self.url())
        self._reader = asyncio.create_task(self._read_loop())
        self._sender = asyncio.create_task(self._send_loop())

    async def push(self, pcm: bytes) -> None:
        """Non-blocking enqueue; when full, the oldest chunk is dropped."""
        if self.ws is None or self._stop_sender:
            return
        try:
            self._queue.put_nowait(pcm)
        except asyncio.QueueFull:
            with contextlib.suppress(asyncio.QueueEmpty):
                self._queue.get_nowait()
                self._queue.task_done()
            with contextlib.suppress(asyncio.QueueFull):
                self._queue.put_nowait(pcm)

    async def finish(self, timeout: float = 10.0) -> str:
        """Send the end frame, wait for the final segments, return the transcript."""
        if self.ws is None:
            return self.acc
        self._stop_sender = True
        self._closed = True  # a following close is expected, not a failure
        if self._sender is not None:
            with contextlib.suppress(asyncio.QueueFull):
                self._queue.put_nowait(_STOP)
            with contextlib.suppress(asyncio.TimeoutError, asyncio.CancelledError):
                await asyncio.wait_for(self._sender, timeout=timeout)
        if self._reconnect_task is not None and not self._reconnect_task.done():
            with contextlib.suppress(asyncio.TimeoutError, asyncio.CancelledError):
                await asyncio.wait_for(asyncio.shield(self._reconnect_task), timeout=timeout)
        with contextlib.suppress(Exception):
            await self.ws.send('{"type":"end"}')
        if self._reader is not None:
            with contextlib.suppress(asyncio.TimeoutError, asyncio.CancelledError):
                await asyncio.wait_for(asyncio.shield(self._reader), timeout=timeout)
        if self._error is not None:
            raise self._error
        if self._close_exc is not None and not self._final_seen:
            raise AsrError(
                f"connection closed before final frame: {self._close_exc}",
                close_code=getattr(self._close_exc, "code", None),
                close_reason=str(getattr(self._close_exc, "reason", "") or ""),
            )
        return self.acc

    async def close(self) -> None:
        self._closed = True
        self._stop_sender = True
        for task in (self._sender, self._reader, self._reconnect_task):
            if task is not None:
                task.cancel()
        if self.ws is not None:
            with contextlib.suppress(Exception):
                await self.ws.close()

    # -- loops ---------------------------------------------------------
    async def _send_loop(self) -> None:
        try:
            while True:
                item = await self._queue.get()
                try:
                    if item is _STOP:
                        return
                    if self.ws is not None:
                        await self.ws.send(item)
                finally:
                    self._queue.task_done()
        except asyncio.CancelledError:
            pass

    async def _read_loop(self) -> None:
        try:
            async for raw in self._reader_source():
                self._handle_message(raw)
        except TransportClosed:
            if not self._closed:
                # Run reconnection as its own task: awaiting it here would make
                # this reader hang, and `finish()` waits on the reader.
                self._reconnect_task = asyncio.create_task(self._reconnect())
        except Exception as exc:  # noqa: BLE001 - 关闭异常与传输异常同一处理
            # websockets 在服务端不发 close frame 时抛 ConnectionClosedError（1006）。
            # 已收到 final 即属正常收尾，不需要重连，也不该让 finish() 抛错。
            self._close_exc = exc
            if not (self._final_seen or self._closed):
                self._reconnect_task = asyncio.create_task(self._reconnect())

    def _reader_source(self) -> AsyncIterator[Any]:
        return self.ws.__aiter__()

    def _handle_message(self, raw: Any) -> None:
        try:
            message = json.loads(raw)
        except (TypeError, ValueError):
            return
        code = message.get("code", 0)
        if code != 0:
            error = AsrError(
                f"tencent asr error {code}: {message.get('message')}", code=int(code)
            )
            self._error = error
            self.on_error(str(error))
            return
        if message.get("final") == 1:
            self._final_seen = True
        result = message.get("result")
        if not result:
            return
        text = result.get("voice_text_str", "")
        if result.get("slice_type") == 2:  # sentence final
            self.acc += text
            if text.strip():
                self.on_final(text.strip())
        else:
            partial = (self.acc + text).strip()
            if partial:
                self.on_partial(partial)

    async def _reconnect(self) -> None:
        while True:
            if self._closed:
                return
            self._reconnects += 1
            if self._reconnects > self.RECONNECT_LIMIT:
                self.on_error(f"reconnect failed after {self.RECONNECT_LIMIT} attempts")
                return
            self._stop_sender = True
            for task in (self._sender, self._reader):
                if task is not None:
                    task.cancel()
            if self.ws is not None:
                with contextlib.suppress(Exception):
                    await self.ws.close()
            await asyncio.sleep(0)
            try:
                self._stop_sender = False
                self.ws = await self._connect(self.url())
                self.acc = ""  # avoid duplicated text across sessions
                self._reader = asyncio.create_task(self._read_loop())
                self._sender = asyncio.create_task(self._send_loop())
                return
            except Exception as exc:
                self.on_error(f"reconnect error: {exc}")
