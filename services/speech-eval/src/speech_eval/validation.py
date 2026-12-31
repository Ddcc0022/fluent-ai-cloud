"""Safe audio upload contract; model workers consume the validated in-memory buffer."""

from __future__ import annotations

import math
import struct

from fastapi import HTTPException, UploadFile

from .adapters import AudioBuffer
from .schemas import AudioValidationLimits

ALLOWED_CONTENT_TYPES = {
    "audio/webm": "webm",
    "audio/wav": "wav",
    "audio/x-wav": "wav",
    "audio/wave": "wav",
}
MAX_AUDIO_BYTES = 10 * 1024 * 1024
MAX_AUDIO_DURATION_SECONDS = 30.0
LIMITS = AudioValidationLimits(
    content_types=[*ALLOWED_CONTENT_TYPES],
    max_binary_bytes=MAX_AUDIO_BYTES,
    min_duration_s=0.05,
    max_duration_s=MAX_AUDIO_DURATION_SECONDS,
    target="16000 Hz, single-channel signed linear PCM16",
)


async def read_audio_upload(
    audio: UploadFile, limits: AudioValidationLimits = LIMITS
) -> AudioBuffer:
    """Reject missing, empty, oversized or container-mismatched bytes; never persist."""
    if audio.content_type not in ALLOWED_CONTENT_TYPES:
        raise HTTPException(
            status_code=415,
            detail={"code": "invalid_audio_type", "message": "Upload WebM or WAV audio."},
        )
    raw = await audio.read(limits.max_binary_bytes + 1)
    if not raw:
        raise HTTPException(
            status_code=422,
            detail={"code": "empty_audio", "message": "The audio upload is empty."},
        )
    if len(raw) > limits.max_binary_bytes:
        raise HTTPException(
            status_code=413,
            detail={"code": "audio_too_large", "message": "Audio exceeds the 10 MiB limit."},
        )
    if not matches_declared_container(raw, audio.content_type):
        raise HTTPException(
            status_code=422,
            detail={
                "code": "invalid_audio_container",
                "message": "The bytes do not match the declared audio container.",
            },
        )
    return AudioBuffer(content=raw, content_type=audio.content_type, filename="upload")


def matches_declared_container(raw: bytes, content_type: str) -> bool:
    if ALLOWED_CONTENT_TYPES.get(content_type) == "wav":
        return len(raw) >= 12 and raw[:4] in {b"RIFF", b"RF64"}
    # EBML; an incremental WebM may not include a finalized duration element.
    return len(raw) >= 4 and raw[:4] == bytes.fromhex("1a45dfa3")


def inspect_wav_header(raw: bytes) -> float:
    """Read a declared PCM WAV format/data chunk and return seconds, without resampling."""
    if len(raw) < 44 or raw[:4] not in {b"RIFF", b"RF64"} or raw[8:12] != b"WAVE":
        raise ValueError("not a RIFF/WAVE stream")
    cursor, saw_fmt, data_bytes, byte_rate = 12, False, None, 0
    while cursor + 8 <= len(raw):
        tag, size = struct.unpack_from("<4sI", raw, cursor)
        cursor += 8
        if tag == b"fmt ":
            if size < 16 or cursor + size > len(raw):
                raise ValueError("truncated WAV format chunk")
            format_, channels, rate, byte_rate, _, bits = struct.unpack_from("<HHIIHH", raw, cursor)
            if format_ != 1 or not 1 <= channels <= 2 or not 8_000 <= rate <= 96_000:
                raise ValueError("WAV must be linear PCM, one or two channels, 8–96 kHz")
            saw_fmt = True
        if tag == b"data":
            data_bytes = size
            break
        cursor += size + size % 2
    if not saw_fmt or data_bytes is None or data_bytes <= 0:
        raise ValueError("WAV needs valid fmt and data chunks")
    if data_bytes > len(raw) - cursor or bits not in {8, 16, 24, 32}:
        raise ValueError("WAV data chunk is truncated or sample width is unsupported")
    duration = data_bytes / byte_rate
    if not math.isfinite(duration):
        raise ValueError("WAV duration is not finite")
    return duration


def make_wav(*, frames: int, sample_rate: int = 16_000) -> bytes:
    """Synthetic PCM16 fixture: 16 kHz mono, one channel, silent samples."""
    if frames <= 0:
        raise ValueError("frames must be positive")
    data_bytes = frames * 2
    header = (
        b"RIFF"
        + struct.pack("<I", 36 + data_bytes)
        + b"WAVEfmt "
        + struct.pack("<IHHIIHH", 16, 1, 1, sample_rate, sample_rate * 2, 2, 16)
        + b"data"
        + struct.pack("<I", data_bytes)
    )
    return header + bytes(data_bytes)
