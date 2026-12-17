import asyncio
import json
import sys
import unittest
from io import StringIO
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tencent_asr_connector.mcp_server import PROTOCOL_VERSION, SERVER_NAME, McpServer  # noqa: E402


class StubConnector:
    def __init__(self, fail: bool = False):
        self.calls = []
        self.fail = fail

    async def dispatch(self, tool, args):
        self.calls.append((tool, dict(args)))
        if self.fail:
            raise RuntimeError("Tencent ASR is not configured: TENCENT_APPID")
        return {"text": "hello world", "tool": tool}


class McpTests(unittest.TestCase):
    def run_lines(self, messages, connector=None):
        stdin = StringIO("\n".join(json.dumps(m) for m in messages) + "\n")
        stdout = StringIO()
        server = McpServer(connector=connector or StubConnector(), stdin=stdin, stdout=stdout)
        asyncio.run(server.serve())
        return [json.loads(line) for line in stdout.getvalue().splitlines() if line.strip()]

    def test_initialize(self):
        (reply,) = self.run_lines(
            [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}]
        )
        self.assertEqual(reply["id"], 1)
        self.assertEqual(reply["result"]["protocolVersion"], PROTOCOL_VERSION)
        self.assertEqual(reply["result"]["serverInfo"]["name"], SERVER_NAME)
        self.assertIn("tools", reply["result"]["capabilities"])

    def test_tools_list_has_four_tools(self):
        (reply,) = self.run_lines([{"jsonrpc": "2.0", "id": 2, "method": "tools/list"}])
        names = [tool["name"] for tool in reply["result"]["tools"]]
        self.assertEqual(
            names,
            ["asr_stream_open", "asr_stream_push", "asr_stream_finish", "asr_transcribe_file"],
        )
        for tool in reply["result"]["tools"]:
            self.assertEqual(tool["inputSchema"]["type"], "object")

    def test_tools_call_dispatches_and_wraps_text(self):
        connector = StubConnector()
        (reply,) = self.run_lines(
            [
                {
                    "jsonrpc": "2.0",
                    "id": 3,
                    "method": "tools/call",
                    "params": {"name": "asr_transcribe_file", "arguments": {"path": "a.wav"}},
                }
            ],
            connector=connector,
        )
        self.assertFalse(reply["result"]["isError"])
        self.assertEqual(json.loads(reply["result"]["content"][0]["text"])["tool"], "asr_transcribe_file")
        self.assertEqual(connector.calls, [("asr_transcribe_file", {"path": "a.wav"})])

    def test_tool_failure_is_reported_not_raised(self):
        (reply,) = self.run_lines(
            [
                {
                    "jsonrpc": "2.0",
                    "id": 4,
                    "method": "tools/call",
                    "params": {"name": "asr_transcribe_file", "arguments": {"path": "a.wav"}},
                }
            ],
            connector=StubConnector(fail=True),
        )
        self.assertTrue(reply["result"]["isError"])
        self.assertIn("not configured", reply["result"]["content"][0]["text"])

    def test_unknown_tool_and_method(self):
        replies = self.run_lines(
            [
                {
                    "jsonrpc": "2.0",
                    "id": 5,
                    "method": "tools/call",
                    "params": {"name": "nope", "arguments": {}},
                },
                {"jsonrpc": "2.0", "id": 6, "method": "resources/list"},
            ]
        )
        self.assertEqual(replies[0]["error"]["code"], -32602)
        self.assertEqual(replies[1]["error"]["code"], -32601)

    def test_notification_gets_no_reply(self):
        replies = self.run_lines([{"jsonrpc": "2.0", "method": "notifications/initialized"}])
        self.assertEqual(replies, [])


if __name__ == "__main__":
    unittest.main()
