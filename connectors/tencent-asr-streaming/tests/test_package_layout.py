import json
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


def png_size(path: Path) -> tuple[int, int]:
    data = path.read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n" or data[12:16] != b"IHDR":
        raise ValueError("not a PNG")
    width, height = struct.unpack(">II", data[16:24])
    return width, height


class PackageLayoutTests(unittest.TestCase):
    """The Hub judges the connector by these files; keep them consistent."""

    def setUp(self):
        self.manifest = json.loads((ROOT / "manifest.json").read_text())
        self.mcp = json.loads((ROOT / "mcp.json").read_text())
        self.token = json.loads((ROOT / "token-schema.json").read_text())

    def test_manifest_declares_connector(self):
        self.assertEqual(self.manifest["package_type"], "mcp")
        self.assertEqual(self.manifest["integration"], {"type": "stdio-mcp", "file": "mcp.json"})
        self.assertEqual(self.manifest["credentials"], {"type": "token", "file": "token-schema.json"})
        self.assertEqual(self.manifest["id"], "tencent-asr-streaming")
        for key in ("version", "name", "description", "display_name", "display_description", "icon"):
            self.assertTrue(self.manifest.get(key), key)
        for lang in ("zh", "en"):
            self.assertTrue(self.manifest["display_name"][lang])
            self.assertTrue(self.manifest["display_description"][lang])
            self.assertTrue(self.manifest["examples"][lang])

    def test_referenced_files_exist(self):
        for rel in (
            self.manifest["integration"]["file"],
            self.manifest["credentials"]["file"],
            self.manifest["icon"],
        ):
            self.assertTrue((ROOT / rel).is_file(), rel)

    def test_icon_is_png_512(self):
        icon = ROOT / self.manifest["icon"]
        self.assertEqual(png_size(icon), (512, 512))
        self.assertLessEqual(icon.stat().st_size, 5 * 1024 * 1024)

    def test_mcp_server_entry_exists(self):
        servers = self.mcp["mcpServers"]
        self.assertEqual(list(servers), ["tencent-asr-streaming"])
        server = servers["tencent-asr-streaming"]
        self.assertEqual(server["command"], "python3")
        script = server["args"][-1]
        self.assertTrue((ROOT / script).is_file(), script)
        # 启动脚本必须把 src/ 放进 sys.path，否则宿主环境里 import 不到包
        self.assertIn("src", (ROOT / script).read_text())

    def test_token_schema_matches_required_env(self):
        fields = {field["key"]: field for field in self.token["fields"]}
        self.assertEqual(
            set(fields),
            {"TENCENT_APPID", "TENCENT_SECRET_ID", "TENCENT_SECRET_KEY"},
        )
        self.assertTrue(all(fields[key]["required"] for key in fields))
        env = self.mcp["mcpServers"]["tencent-asr-streaming"]["env"]
        self.assertEqual(set(env), set(fields))


if __name__ == "__main__":
    unittest.main()
