import asyncio
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tencent_asr_connector import StreamSession  # noqa: E402
from tencent_asr_connector.client import TransportClosed  # noqa: E402

CREDS = dict(appid="1", secret_id="s", secret_key="k")


def final(text):
    return json.dumps({"code": 0, "result": {"voice_text_str": text, "slice_type": 2}})


class DropSocket:
    """Yields the given messages, then reports an unexpected close."""

    def __init__(self, messages=()):
        self._messages = list(messages)
        self.sent = []

    async def send(self, data):
        self.sent.append(data)

    async def close(self):
        return None

    def __aiter__(self):
        return self

    async def __anext__(self):
        if self._messages:
            return self._messages.pop(0)
        raise TransportClosed()


class KeepSocket(DropSocket):
    async def __anext__(self):
        if self._messages:
            return self._messages.pop(0)
        raise StopAsyncIteration


class ReconnectTests(unittest.TestCase):
    def test_unexpected_close_reconnects(self):
        sockets = [DropSocket([final("I am agree")]), KeepSocket([final("with you")])]
        calls = []

        async def factory(_url):
            calls.append(_url)
            return sockets[min(len(calls) - 1, len(sockets) - 1)]

        async def run():
            session = StreamSession(connect=factory, **CREDS)
            await session.open()
            await asyncio.sleep(0.05)  # let the reader hit the close and reconnect
            text = await session.finish(timeout=2)
            await session.close()
            return text

        text = asyncio.run(run())
        self.assertEqual(len(calls), 2)
        # acc resets on reconnect, so the pre-close text is not duplicated
        self.assertEqual(text, "with you")

    def test_reconnect_is_bounded(self):
        errors = []

        async def factory(_url):
            return DropSocket()

        async def run():
            session = StreamSession(connect=factory, **CREDS, on_error=errors.append)
            await session.open()
            await asyncio.sleep(0.2)
            await session.finish(timeout=1)
            await session.close()

        asyncio.run(run())
        self.assertTrue(any("reconnect failed after 3 attempts" in item for item in errors), errors)

    def test_finish_marks_closed_so_close_is_not_reconnect(self):
        socket = KeepSocket([])
        calls = []

        async def factory(_url):
            calls.append(1)
            return socket

        async def run():
            session = StreamSession(connect=factory, **CREDS)
            await session.open()
            await session.finish(timeout=1)

        asyncio.run(run())
        self.assertEqual(len(calls), 1)


if __name__ == "__main__":
    unittest.main()
