import asyncio
import base64
import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from tencent_asr_connector import AsrError, StreamSession, read_wav  # noqa: E402
from tencent_asr_connector.audio import WavError, pcm_chunks  # noqa: E402
from tencent_asr_connector.client import TransportClosed  # noqa: E402
from tencent_asr_connector.server import Connector  # noqa: E402

CREDS = {
    "TENCENT_APPID": "1400000001",
    "TENCENT_SECRET_ID": "secret-id-for-tests",
    "TENCENT_SECRET_KEY": "secret-key-for-tests",
}


def partial(text):
    return json.dumps({"code": 0, "result": {"voice_text_str": text, "slice_type": 0}})


def final(text):
    return json.dumps({"code": 0, "result": {"voice_text_str": text, "slice_type": 2}})


def final_flag():
    return json.dumps({"code": 0, "message": "success", "final": 1})


class FakeClose(Exception):
    """Stands in for websockets.ConnectionClosedError (no close frame)."""

    def __init__(self, code=1006, reason=""):
        super().__init__("no close frame received or sent")
        self.code = code
        self.reason = reason


class BrokenSocket:
    """Yields the given messages, then raises a close error like websockets does."""

    def __init__(self, messages, exc=None):
        self._messages = list(messages)
        self._exc = exc or FakeClose()
        self.sent = []
        self.closed = False

    async def send(self, data):
        self.sent.append(data)

    async def close(self):
        self.closed = True

    def __aiter__(self):
        return self

    async def __anext__(self):
        if self._messages:
            return self._messages.pop(0)
        raise self._exc


class FakeSocket:
    def __init__(self, messages):
        self._messages = list(messages)
        self.sent = []
        self.closed = False

    async def send(self, data):
        self.sent.append(data)

    async def close(self):
        self.closed = True

    def __aiter__(self):
        return self

    async def __anext__(self):
        if self._messages:
            return self._messages.pop(0)
        raise StopAsyncIteration


class StreamTests(unittest.TestCase):
    def test_partial_and_final_are_accumulated(self):
        socket = FakeSocket([partial("I am "), final("I am agree"), final("with you")])
        partials, finals = [], []

        async def run():
            session = StreamSession(
                appid=CREDS["TENCENT_APPID"],
                secret_id=CREDS["TENCENT_SECRET_ID"],
                secret_key=CREDS["TENCENT_SECRET_KEY"],
                connect=lambda _url: _resolved(socket),
                on_partial=partials.append,
                on_final=finals.append,
            )
            await session.open()
            await session.push(b"\x00" * 3200)
            text = await session.finish(timeout=2)
            await session.close()
            return text

        text = asyncio.run(run())
        self.assertEqual(text, "I am agreewith you")
        self.assertEqual(finals, ["I am agree", "with you"])
        self.assertTrue(any("I am" in item for item in partials))
        self.assertIn('{"type":"end"}', socket.sent)

    def test_error_code_is_raised(self):
        socket = FakeSocket([json.dumps({"code": 4008, "message": "timeout"})])
        errors = []

        async def run():
            session = StreamSession(
                appid="1",
                secret_id="s",
                secret_key="k",
                connect=lambda _url: _resolved(socket),
                on_error=errors.append,
            )
            await session.open()
            try:
                await session.finish(timeout=2)
            finally:
                await session.close()

        with self.assertRaises(AsrError) as ctx:
            asyncio.run(run())
        self.assertEqual(ctx.exception.code, 4008)
        # on_error 仍然回调，保持既有调用方兼容
        self.assertTrue(errors and "4008" in errors[0])

    def test_close_without_frame_after_final_returns_text(self):
        socket = BrokenSocket([final("I am agree"), final_flag()])
        finals = []

        async def run():
            session = StreamSession(
                appid="1",
                secret_id="s",
                secret_key="k",
                connect=lambda _url: _resolved(socket),
                on_final=finals.append,
            )
            await session.open()
            try:
                return await session.finish(timeout=2)
            finally:
                await session.close()

        text = asyncio.run(run())
        # 腾讯在 final 帧后不发 close frame，1006 属正常收尾，不该丢转写结果
        self.assertEqual(text, "I am agree")
        self.assertEqual(finals, ["I am agree"])

    def test_close_before_final_raises(self):
        dropped = BrokenSocket([partial("I am ")])
        healthy = FakeSocket([])
        calls = []

        async def factory(_url):
            calls.append(1)
            return dropped if len(calls) == 1 else healthy

        async def run():
            session = StreamSession(
                appid="1", secret_id="s", secret_key="k", connect=factory
            )
            await session.open()
            await asyncio.sleep(0.05)  # 让 reader 先撞上异常断线
            try:
                await session.finish(timeout=2)
            finally:
                await session.close()

        with self.assertRaises(AsrError) as ctx:
            asyncio.run(run())
        self.assertEqual(ctx.exception.close_code, 1006)
        self.assertIn("before final", str(ctx.exception))

    def test_transcribe_file_end_to_end(self):
        socket = FakeSocket([final("hello world")])

        async def factory(_url):
            return socket

        async def run():
            connector = Connector(connect=factory)
            return await connector.asr_transcribe_file(str(ROOT / "examples" / "demo.wav"))

        with mock.patch.dict(os.environ, CREDS):
            result = asyncio.run(run())
        self.assertEqual(result["text"], "hello world")
        self.assertEqual(result["sample_rate"], 16000)
        self.assertGreater(result["bytes"], 1000)


class AudioTests(unittest.TestCase):
    def test_demo_wav_is_16k_mono(self):
        rate, channels, pcm = read_wav(ROOT / "examples" / "demo.wav")
        self.assertEqual(rate, 16000)
        self.assertEqual(channels, 1)
        self.assertGreater(len(pcm), 3200)

    def test_chunks_are_100ms(self):
        chunks = list(pcm_chunks(b"\x00" * 10000))
        self.assertEqual([len(chunk) for chunk in chunks], [3200, 3200, 3200, 400])

    def test_non_wav_is_rejected(self):
        tmp = ROOT / "tests" / "_not_a_wav.bin"
        tmp.write_bytes(b"nope" * 20)
        try:
            with self.assertRaises(WavError):
                read_wav(tmp)
        finally:
            tmp.unlink(missing_ok=True)


async def _resolved(socket):
    return socket


class PushTests(unittest.TestCase):
    def test_push_base64_round_trip(self):
        socket = FakeSocket([])

        async def run():
            connector = Connector(connect=lambda _url: _resolved(socket))
            opened = await connector.asr_stream_open()
            payload = base64.b64encode(b"\x01\x02" * 1600).decode()
            queued = await connector.asr_stream_push(opened["session_id"], payload)
            await connector.asr_stream_finish(opened["session_id"], timeout=1)
            return queued

        with mock.patch.dict(os.environ, CREDS):
            self.assertTrue(asyncio.run(run())["queued"])
        self.assertTrue(any(not isinstance(item, str) for item in socket.sent))


if __name__ == "__main__":
    unittest.main()
