"""Minimal WAV reader: returns 16-bit mono PCM and its sample rate.

Tencent real-time ASR expects 16 kHz, 16-bit, mono, little-endian PCM. This
module only parses the container; it does no resampling and no format
conversion, so a wrong input fails loudly instead of sounding subtly wrong.
"""

from __future__ import annotations

import struct
from pathlib import Path


class WavError(ValueError):
    """Raised when the file is not a supported PCM WAV."""


def read_wav(path: str | Path) -> tuple[int, int, bytes]:
    """Return ``(sample_rate, channels, pcm_bytes)`` for a 16-bit PCM WAV."""
    data = Path(path).read_bytes()
    if len(data) < 44 or data[:4] != b"RIFF" or data[8:12] != b"WAVE":
        raise WavError("not a RIFF/WAVE file")

    sample_rate = channels = bits = None
    pcm: bytes | None = None
    offset = 12
    while offset + 8 <= len(data):
        chunk_id = data[offset : offset + 4]
        chunk_size = struct.unpack("<I", data[offset + 4 : offset + 8])[0]
        body = offset + 8
        if chunk_id == b"fmt ":
            fmt, channels, sample_rate, _byte_rate, _align, bits = struct.unpack(
                "<HHIIHH", data[body : body + 16]
            )
            if fmt != 1:
                raise WavError(f"unsupported format tag {fmt}; PCM (1) required")
        elif chunk_id == b"data":
            pcm = data[body : body + chunk_size]
        offset = body + chunk_size + (chunk_size % 2)

    if sample_rate is None or pcm is None:
        raise WavError("missing fmt or data chunk")
    if bits != 16:
        raise WavError(f"unsupported bit depth {bits}; 16-bit required")
    if channels != 1:
        raise WavError(f"unsupported channel count {channels}; mono required")
    return sample_rate, channels, pcm


def pcm_chunks(pcm: bytes, sample_rate: int = 16000, chunk_ms: int = 100):
    """Yield fixed-duration PCM chunks (default 100 ms at 16 kHz = 3200 bytes)."""
    size = int(sample_rate * 2 * chunk_ms / 1000)
    for start in range(0, len(pcm), size):
        yield pcm[start : start + size]
