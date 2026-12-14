"""Transcribe one WAV file with Tencent Cloud real-time ASR.

    python examples/transcribe_file.py examples/demo.wav

Requires TENCENT_APPID / TENCENT_SECRET_ID / TENCENT_SECRET_KEY in the environment.
"""

import argparse
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tencent_asr_connector.server import Connector  # noqa: E402


async def run(path: str) -> dict:
    connector = Connector()
    return await connector.asr_transcribe_file(path)


def main() -> None:
    parser = argparse.ArgumentParser(description="transcribe one wav file")
    parser.add_argument("path", help="16-bit mono 16 kHz WAV")
    options = parser.parse_args()
    result = asyncio.run(run(options.path))
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
