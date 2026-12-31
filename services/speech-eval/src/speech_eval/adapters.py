"""Framework-independent adapters the consuming service can implement in a cloud worker."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Protocol

from .schemas import RetrievedAlignmentOut, WordAlignment, WordAssessment


@dataclass(frozen=True)
class AudioBuffer:
    """Validated WebM/WAV bytes, copied at most once and never persisted."""

    content: bytes
    content_type: str
    filename: str


@dataclass(frozen=True)
class Alignment:
    words: list[WordAlignment]
    duration_s: float
    reference_f0_hz: list[float]


@dataclass(frozen=True)
class DecodedAudio:
    """Canonical PCM sent only to an approved model runtime, not to a local cache."""

    pcm16: bytes
    sample_rate_hz: int
    channel_count: int
    duration_s: float


@dataclass(frozen=True)
class AcousticFeatures:
    word_scores: dict[str, list[float]]
    phonemes: dict[str, list[tuple[str, float, float, float]]]
    reference_f0_hz: list[float]
    student_f0_hz: list[float]
    reference_intensity_db: list[float]
    student_intensity_db: list[float]


class AudioProcessor(Protocol):
    """The approved host produces 16 kHz, one-channel, little-endian linear PCM16."""

    async def decode(self, audio: AudioBuffer) -> DecodedAudio: ...


class Aligner(Protocol):
    async def align(
        self, *, reference_text: str, words: list[WordAlignment], audio: AudioBuffer
    ) -> Alignment: ...


class SpeechScorer(Protocol):
    async def features(
        self,
        *,
        text: str,
        aligned_words: list[WordAlignment],
        student: AudioBuffer,
        reference: RetrievedAlignmentOut,
    ) -> AcousticFeatures: ...


class ReferenceStore(Protocol):
    async def get(self, segment_id: str, lesson_id: str) -> RetrievedAlignmentOut | None: ...


class CapabilityProbe(Protocol):
    async def available(self) -> bool: ...


class SpeakerLabels(Protocol):
    def labels(self) -> Mapping[str, str]: ...


@dataclass(frozen=True)
class EvaluationAdapters:
    processor: AudioProcessor | None = None
    aligner: Aligner | None = None
    scorer: SpeechScorer | None = None
    references: ReferenceStore | None = None
    reference_processor: AudioProcessor | None = None
    aligner_probe: CapabilityProbe | None = None
    scorer_probe: CapabilityProbe | None = None
    reference_processor_probe: CapabilityProbe | None = None
    provider_labels: SpeakerLabels | None = None


def same_reference_words(
    observed: Sequence[WordAlignment], expected: Sequence[WordAlignment]
) -> bool:
    """Enforce the stored lesson and the request align to the same words and order."""
    return [word.id for word in observed] == [word.id for word in expected] and [
        word.text.lower() for word in observed
    ] == [word.text.lower() for word in expected]


def explanations_for_failed_words(words: Sequence[WordAssessment]) -> list[str]:
    """Static Vietnamese coaching: no generated HTML and no uncalibrated LLM advice."""
    tips = {
        "TH": "Đặt đầu lưỡi giữa hai hàm răng, thổi nhẹ rồi bật âm /θ/.",
        "DH": "Phát /ð/ có rung thanh quản: đầu lưỡi chạm nhẹ mặt trong răng trên.",
        "R": "Cong đầu lưỡi về phía vòm miệng, không cong môi quá nhiều khi phát /r/.",
        "L": "Đặt đầu lưỡi chạm lợi trên rồi hạ nhanh để phát /l/.",
        "V": "Chạm răng trên vào môi dưới và giữ rung dây thanh khi phát /v/.",
        "W": "Tròn môi rồi nhanh chóng chuyển sang âm tiếp theo.",
    }
    results = ["Ưu tiên nghe kỹ các âm được tô đỏ, nói chậm, rồi tăng dần tốc độ theo mẫu."]
    seen: set[str] = set()
    for word in words:
        failed = [
            phoneme for phoneme in word.phonemes if phoneme.score < 65 and phoneme.symbol in tips
        ]
        if not failed or failed[0].symbol in seen:
            continue
        symbol = failed[0].symbol
        seen.add(symbol)
        results.append(f"Từ “{word.text}” — {tips[symbol]}")
        if len(results) == 5:
            break
    return results
