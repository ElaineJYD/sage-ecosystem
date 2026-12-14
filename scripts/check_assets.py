#!/usr/bin/env python3
"""Public-repository leak guard.

This guard intentionally contains only *structural* rules (paths, file names,
inline secret shapes). It does not carry any private vocabulary list: feature
words from a private prompt set would themselves be a disclosure, so those
checks live in a local-only configuration outside this repository.

Usage:
    python3 scripts/check_assets.py [root]

Exit code 0 = clean, 1 = violations found.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

SKIP_DIRS = {".git", "__pycache__", ".venv", "venv", "build", "dist", ".pytest_cache"}
SELF = Path(__file__).resolve()

# Paths / names that must never appear in a public asset repository.
FORBIDDEN_PATH_PARTS = ("sage-policies", "SAGE_POLICY_DIR", "data/audio")
FORBIDDEN_NAME_GLOBS = (".env", ".env.*", "*.db", "*.sqlite", "*.sqlite3")
FORBIDDEN_NAME_EXACT = (".env",)

# Content markers: private repository identifiers and inline secrets.
CONTENT_RULES = (
    (re.compile(r"ElaineJYD/Sage\b"), "private repository reference"),
    (re.compile(r"/Users/[A-Za-z0-9_.-]+/"), "absolute user home path"),
    (re.compile(r"(?i)\bAKID[A-Za-z0-9]{16,}"), "Tencent Cloud SecretId literal"),
    (re.compile(r"\bsk-[A-Za-z0-9]{16,}"), "API key literal"),
    (
        re.compile(
            r"(?i)(SECRET|TOKEN|PASSWORD|API_KEY)\s*=\s*['\"][^'\"]{8,}['\"]"
        ),
        "hard-coded credential assignment",
    ),
)


def iter_files(root: Path):
    for path in sorted(root.rglob("*")):
        if path.is_dir():
            continue
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        if path.resolve() == SELF:
            continue
        yield path


def check(root: Path) -> list[str]:
    problems: list[str] = []
    for path in iter_files(root):
        rel = path.relative_to(root).as_posix()

        for part in FORBIDDEN_PATH_PARTS:
            if part in rel:
                problems.append(f"{rel}: forbidden path marker '{part}'")

        name = path.name
        if name in FORBIDDEN_NAME_EXACT:
            problems.append(f"{rel}: forbidden file name '{name}'")
        for pattern in FORBIDDEN_NAME_GLOBS:
            if pattern.startswith("*") and name.endswith(pattern[1:]):
                problems.append(f"{rel}: forbidden file type '{pattern}'")

        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for regex, label in CONTENT_RULES:
            if regex.search(text):
                problems.append(f"{rel}: {label}")
    return problems


def main() -> int:
    root = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent
    problems = check(root)
    if problems:
        print("FAIL: leak guard found %d issue(s)" % len(problems))
        for item in problems:
            print("  -", item)
        return 1
    print("OK: no structural leaks found under", root)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
