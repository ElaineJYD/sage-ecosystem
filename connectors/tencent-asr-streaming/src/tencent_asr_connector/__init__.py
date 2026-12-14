"""Tencent Cloud real-time streaming ASR as a generic connector."""

from .audio import WavError, pcm_chunks, read_wav
from .client import AsrError, StreamSession, TransportClosed
from .sign import signed_url, sign_string, signature

__all__ = [
    "AsrError",
    "WavError",
    "pcm_chunks",
    "read_wav",
    "StreamSession",
    "TransportClosed",
    "signed_url",
    "sign_string",
    "signature",
]
