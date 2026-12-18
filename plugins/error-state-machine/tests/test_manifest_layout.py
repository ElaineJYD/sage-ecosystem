"""Layout contract for the published plugin package.

Runs with the standard library only: CI has no ``openjiuwen``, so everything the
host would validate structurally is asserted here instead.
"""

from __future__ import annotations

import ast
import json
import struct
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "manifest.json"

FORBIDDEN_KEYS = {"persona", "agent_card", "model", "subagents", "memories", "rubrics"}
EXPECTED_TOOLS = {
    "esm_upsert",
    "esm_apply_outcome",
    "esm_due",
    "esm_stats",
    "esm_restore",
    "esm_postpone",
}


def _classes_in(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return {node.name for node in tree.body if isinstance(node, ast.ClassDef)}


class ManifestLayoutTest(unittest.TestCase):
    def setUp(self) -> None:
        self.manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))

    def test_package_type_and_identity(self) -> None:
        self.assertEqual(self.manifest["package_type"], "plugin")
        self.assertTrue(self.manifest.get("id"))
        self.assertTrue(self.manifest.get("name"))
        self.assertTrue(self.manifest.get("description"))

    def test_forbidden_agent_template_keys(self) -> None:
        overlap = FORBIDDEN_KEYS & set(self.manifest)
        self.assertEqual(overlap, set(), f"plugin manifest must not declare {sorted(overlap)}")

    def test_tool_entries_resolve_to_classes(self) -> None:
        entries = self.manifest.get("tools") or []
        self.assertEqual(len(entries), len(EXPECTED_TOOLS))
        classes = [entry["class"] for entry in entries]
        self.assertEqual(len(set(classes)), len(classes), "duplicate tool class in manifest")
        for entry in entries:
            path = ROOT / entry["file"]
            self.assertTrue(path.is_file(), f"missing tool file: {entry['file']}")
            self.assertIn(entry["class"], _classes_in(path), f"class not defined: {entry['class']}")
        # tool ids live on the classes; assert the mapping is complete
        source = (ROOT / entries[0]["file"]).read_text(encoding="utf-8")
        for expected in EXPECTED_TOOLS:
            self.assertIn(f'tool_name = "{expected}"', source, f"missing tool id: {expected}")

    def test_prompt_section_files_are_inside_prompt_sections(self) -> None:
        entries = self.manifest.get("prompt_sections") or []
        self.assertTrue(entries, "at least one prompt section is expected")
        for entry in entries:
            path = (ROOT / entry["file"]).resolve()
            self.assertEqual(path.suffix, ".md")
            self.assertEqual(path.parent, (ROOT / "prompt_sections").resolve())
            self.assertTrue(path.is_file(), f"missing prompt section: {entry['file']}")

    def test_icon_is_512_png(self) -> None:
        data = (ROOT / self.manifest["metadata"]["icon"]).read_bytes()
        self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
        width, height = struct.unpack(">II", data[16:24])
        self.assertEqual((width, height), (512, 512))

    def test_version_matches_pyproject(self) -> None:
        pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        version = self.manifest["metadata"]["version"]
        self.assertIn(f'version = "{version}"', pyproject)


if __name__ == "__main__":
    unittest.main()
