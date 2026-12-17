#!/usr/bin/env python3
"""Entry point referenced by ``mcp.json``.

The Hub launches a connector with ``command`` + ``args``; the working directory
is the extracted package root, so this script can put ``src/`` on ``sys.path``
and start the MCP stdio server without requiring a pip install.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from tencent_asr_connector.mcp_server import main  # noqa: E402

if __name__ == "__main__":
    main()
