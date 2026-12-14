"""Request signing for Tencent Cloud real-time ASR v2.

The signed string is exactly ``asr.cloud.tencent.com/asr/v2/{appid}?{query}``.
Never prefix the host twice — a duplicated host is the most common cause of
error 4002 (signature mismatch).
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import random
import time
import uuid
from urllib.parse import quote

HOST = "asr.cloud.tencent.com"
PATH = "/asr/v2/{appid}"


def build_params(
    *,
    secret_id: str,
    engine_model_type: str = "16k_en",
    voice_id: str | None = None,
    nonce: int | None = None,
    timestamp: int | None = None,
    expired: int | None = None,
) -> dict[str, str]:
    """Core query parameters, all required for a successful handshake."""
    now = int(timestamp if timestamp is not None else time.time())
    return {
        "engine_model_type": engine_model_type,
        "expired": str(int(expired if expired is not None else now + 3600)),
        "needvad": "1",
        "nonce": str(int(nonce if nonce is not None else random.randint(1, 1 << 31))),
        "secretid": quote(secret_id, safe=""),
        "timestamp": str(now),
        "voice_format": "1",
        "voice_id": voice_id or uuid.uuid4().hex,
    }


def sign_string(appid: str, params: dict[str, str]) -> str:
    """The exact string that gets signed: host + path + sorted query."""
    query = "&".join(f"{key}={params[key]}" for key in sorted(params))
    return f"{HOST}{PATH.format(appid=appid)}?{query}"


def signature(signature_source: str, secret_key: str) -> str:
    digest = hmac.new(secret_key.encode(), signature_source.encode(), hashlib.sha1).digest()
    return base64.b64encode(digest).decode()


def signed_url(appid: str, secret_id: str, secret_key: str, **kwargs) -> str:
    """Full ``wss://`` URL with the signature appended and URL-encoded."""
    params = build_params(secret_id=secret_id, **kwargs)
    signed = sign_string(appid, params)
    query = "&".join(f"{key}={params[key]}" for key in sorted(params))
    sig = quote(signature(signed, secret_key), safe="")
    return f"wss://{HOST}{PATH.format(appid=appid)}?{query}&signature={sig}"
