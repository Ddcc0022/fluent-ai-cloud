"""Truthful precedence when model workers, calibration, or a reference are absent."""

from __future__ import annotations

import math

from .adapters import (
    AudioBuffer,
    DecodedAudio,
    EvaluationAdapters,
    explanations_for_failed_words,
    same_reference_words,
)
from .metrics import (
    dtw_intensity_similarity,
    dtw_path,
    dtw_pitch_similarity,
    gop_to_score,
)
from .schemas import (
    AlignLessonRequest,
    AlignLessonResponse,
    Capability,
    CapabilityState,
    EvaluateShadowingResponse,
    FallbackNote,
    PhonemeAssessment,
    PitchPoint,
    PitchTrack,
    ProviderStatus,
    ReferenceSpec,
    RetrievedAlignmentOut,
    Scores,
    ServiceError,
    WordAlignment,
    WordAssessment,
)


def _provider(requested_model: str, *, available: bool, code: str, reason: str) -> ProviderStatus:
    capability_name = (
        "gop_pllr" if code in {"model_unavailable", "provider_error"} else "f0_intensity_dtw"
    )
    return ProviderStatus(
        requested_model=requested_model,
        model_available=available,
        calibration_verified=False,
        audio_is_normalized_16k_mono_pcm=available
        and code not in {"audio_processing_unavailable", "provider_error"},
        capability=Capability(
            name=capability_name,
            state=CapabilityState.AVAILABLE if available else CapabilityState.UNAVAILABLE,
            model=requested_model if available else None,
            reason=reason,
        ),
        fallback=FallbackNote(
            kind="free_only" if available else "explicit_unavailable",
            available=available,
            summary_vi=(
                "Worker miễn phí đã xử lý trong RAM; chưa có kết luận độ chính xác."
                if available
                else "Chưa thể chấm sâu: worker miễn phí chưa sẵn sàng."
            ),
            limitations=[
                "Không gọi API thu phí, không tải audio từ URL, không lưu audio hoặc model.",
                "Không thay điểm GOP/PLLR bằng văn bản ASR hay điểm giả.",
                "Cần hiệu chuẩn dữ liệu người học trước khi khẳng định độ chính xác.",
            ],
        ),
    )


def unavailable_status(
    requested_model: str, *, code: str, reason: str, available: bool = False
) -> ProviderStatus:
    return _provider(requested_model, available=available, code=code, reason=reason)


def validate_decoded_audio(decoded: DecodedAudio) -> None:
    """Worker must return the canonical PCM16 representation, not just metadata."""
    if decoded.sample_rate_hz != 16_000 or decoded.channel_count != 1:
        raise ValueError("worker did not return normalised 16 kHz mono PCM16")
    if not math.isfinite(decoded.duration_s) or not 0.05 <= decoded.duration_s <= 30:
        raise ValueError("worker audio duration exceeds 0.05–30 seconds")
    expected = round(decoded.duration_s * 16_000) * 2
    if not decoded.pcm16 or len(decoded.pcm16) % 2 or abs(len(decoded.pcm16) - expected) > 2:
        raise ValueError("PCM16 byte count is inconsistent with the duration")


def validate_reference(
    reference: ReferenceSpec, reference_f0_hz: list[float] | None = None
) -> None:
    """Check stored boundaries, duration, F0 cardinality and units before scoring."""
    if not 0 < reference.words[-1].end_s <= reference.duration_s + 1e-6:
        raise ValueError("reference word boundaries exceed the segment duration")
    for before, after in zip(reference.words, reference.words[1:], strict=False):
        if after.start_s < before.start_s or after.start_s < before.end_s:
            raise ValueError("reference word boundaries are not monotonic")
    if reference_f0_hz is not None and len(reference_f0_hz) not in {0, len(reference.words)}:
        raise ValueError("reference F0 must have one sample per word")
    if any(not math.isfinite(value) or not 0 < value <= 2000 for value in reference_f0_hz or []):
        raise ValueError("reference F0 must be positive and at most 2000 Hz")


def synthesize_unavailable_align(
    request: AlignLessonRequest,
    request_id: str,
    requested_model: str,
    *,
    code: str,
    message: str,
    reason: str | None = None,
) -> AlignLessonResponse:
    return AlignLessonResponse(
        status="unavailable",
        lesson_id=request.lesson_id,
        segment_id=request.segment_id,
        alignment=[],
        reference_f0_hz=[],
        f0_frame_hz=None,
        normalized_duration_s=None,
        provider=unavailable_status(requested_model, code=code, reason=reason or message),
        error=ServiceError(code=code, message=message, request_id=request_id),
    )


def synthesize_unavailable_evaluation(
    segment_id: str,
    request_id: str,
    requested_model: str,
    *,
    code: str,
    message: str,
) -> EvaluateShadowingResponse:
    return EvaluateShadowingResponse(
        status="unavailable",
        segment_id=segment_id,
        words=[],
        scores=None,
        intonation=None,
        wpm=None,
        pitch=None,
        coaching_vi=[],
        provider=unavailable_status(requested_model, code=code, reason=message),
        error=ServiceError(code=code, message=message, request_id=request_id),
    )


async def _can_run(adapter: object, probe: object) -> bool:
    if adapter is None:
        return False
    if probe is None:
        return True
    try:
        return bool(await probe.available())  # type: ignore[misc]
    except Exception:
        return False


async def align_lesson(
    request: AlignLessonRequest,
    adapters: EvaluationAdapters,
    *,
    request_id: str,
    audio: AudioBuffer | None,
    audio_validated: bool,
    requested_model: str,
) -> AlignLessonResponse:
    """Model-bound work only sees bytes supplied by the host, not an external URL."""
    if audio is None:
        return synthesize_unavailable_align(
            request,
            request_id,
            requested_model,
            code="external_audio_download_blocked",
            message=("No uploaded reference bytes were supplied; the service never fetches URLs."),
            reason=(
                "Validation cannot prove provenance; the application must send validated bytes."
            ),
        )
    if not audio_validated:
        return synthesize_unavailable_align(
            request,
            request_id,
            requested_model,
            code="service_unavailable",
            message="Reference audio has not passed the upload contract.",
        )
    if not await _can_run(adapters.reference_processor, adapters.reference_processor_probe):
        return synthesize_unavailable_align(
            request,
            request_id,
            requested_model,
            code="audio_processing_unavailable",
            message="No approved 16 kHz mono PCM decoder is connected for reference audio.",
        )
    if not await _can_run(adapters.aligner, adapters.aligner_probe):
        return synthesize_unavailable_align(
            request,
            request_id,
            requested_model,
            code="model_unavailable",
            message="No approved forced-alignment model worker is configured.",
        )
    try:
        decoded = await adapters.reference_processor.decode(audio)  # type: ignore[union-attr]
        validate_decoded_audio(decoded)
        aligned = await adapters.aligner.align(  # type: ignore[union-attr]
            reference_text=request.reference_text, words=request.reference_words, audio=audio
        )
        reference = ReferenceSpec(
            segment_id=request.segment_id,
            reference_text=request.reference_text,
            words=aligned.words,
            duration_s=aligned.duration_s,
        )
        validate_reference(reference)
        if not math.isclose(aligned.duration_s, decoded.duration_s, abs_tol=0.15):
            raise ValueError("aligner and decoder disagree on duration")
        if len(aligned.reference_f0_hz) != len(aligned.words):
            raise ValueError("missing per-word reference F0")
        frame_hz = len(aligned.reference_f0_hz) / aligned.duration_s
        if not 0 < frame_hz <= 1000:
            raise ValueError("reference F0 frame rate is invalid")
        if any(
            not math.isfinite(value) or not 0 < value <= 2000 for value in aligned.reference_f0_hz
        ):
            raise ValueError("reference F0 is invalid")
    except (ValueError, TypeError, KeyError, RuntimeError):
        return synthesize_unavailable_align(
            request,
            request_id,
            requested_model,
            code="provider_error",
            message="The alignment worker returned an invalid alignment contract.",
        )
    return AlignLessonResponse(
        status="aligned",
        lesson_id=request.lesson_id,
        segment_id=request.segment_id,
        alignment=aligned.words,
        reference_f0_hz=aligned.reference_f0_hz,
        f0_frame_hz=frame_hz,
        normalized_duration_s=aligned.duration_s,
        provider=_provider(
            requested_model,
            available=True,
            code="aligned",
            reason="The configured worker aligned bytes held only in request memory.",
        ),
    )


def _score_word(
    word: WordAlignment,
    word_gops: list[float],
    phonemes: list[tuple[str, float, float, float]],
) -> WordAssessment:
    if not word_gops or any(not math.isfinite(g) for g in word_gops):
        raise ValueError("missing word GOP")
    scored_phonemes: list[PhonemeAssessment] = []
    for symbol, start, end, gop in phonemes:
        if not (word.start_s - 1e-6 <= start < end <= word.end_s + 1e-6):
            raise ValueError("phoneme interval lies outside its word")
        if not math.isfinite(gop):
            raise ValueError("invalid phoneme GOP")
        scored_phonemes.append(
            PhonemeAssessment(
                symbol=symbol,
                start_s=start,
                end_s=end,
                gop_pllr=gop,
                score=gop_to_score(gop),
                status="assessed",
            )
        )
    if not scored_phonemes:
        raise ValueError("word has no acoustic phonemes")
    mean_gop = sum(word_gops) / len(word_gops)
    score = sum(phoneme.score for phoneme in scored_phonemes) / len(scored_phonemes)
    return WordAssessment(
        id=word.id,
        text=word.text,
        ipa=word.ipa,
        start_s=word.start_s,
        end_s=word.end_s,
        score=score,
        gop_pllr=mean_gop,
        status="assessed",
        phonemes=scored_phonemes,
    )


def build_scores(
    words: list[WordAssessment],
    *,
    intonation: float,
    wpm: float,
    reference_wpm: float,
    duration_s: float,
) -> Scores:
    """Documented, synthetic-testable four-component score formula."""
    assert words and reference_wpm > 0 and duration_s > 0
    accuracy = sum(word.score for word in words) / len(words)
    speed = max(wpm / reference_wpm, 0.01)
    fluency = 100 * math.exp(-2 * abs(math.log(speed)))
    target_duration = len(words) * 60 / reference_wpm
    fluency = max(0.0, min(100.0, fluency - max(0.0, duration_s - target_duration) * 2))
    completeness = 100 * sum(word.score >= 40 for word in words) / len(words)
    stress = 0.7 * intonation + 0.3 * accuracy
    overall = 0.4 * accuracy + 0.25 * fluency + 0.2 * completeness + 0.15 * stress
    return Scores(
        accuracy=accuracy,
        fluency=fluency,
        completeness=completeness,
        stress=stress,
        overall=overall,
    )


async def evaluate_shadowing(
    *,
    segment_id: str,
    reference_text: str,
    reference: ReferenceSpec | None,
    reference_meta: RetrievedAlignmentOut | None,
    student: AudioBuffer,
    audio_validated: bool,
    adapters: EvaluationAdapters,
    request_id: str,
    student_duration_s: float | None,
    requested_model: str,
) -> EvaluateShadowingResponse:
    """Deep score only with a prealigned reference and approved warm-started workers."""

    def unavailable(code: str, message: str) -> EvaluateShadowingResponse:
        return synthesize_unavailable_evaluation(
            segment_id, request_id, requested_model, code=code, message=message
        )

    if not audio_validated:
        return unavailable("service_unavailable", "Student audio has not passed upload validation.")
    if not await _can_run(adapters.processor, None):
        return unavailable("audio_processing_unavailable", "No approved PCM decoder is connected.")
    if not await _can_run(adapters.aligner, adapters.aligner_probe):
        return unavailable(
            "model_unavailable", "No approved forced-alignment model worker is configured."
        )
    if not await _can_run(adapters.scorer, adapters.scorer_probe):
        return unavailable("model_unavailable", "No approved GOP/F0 acoustic worker is configured.")
    if reference_meta is None or reference is None:
        return unavailable(
            "service_unavailable", "No prealigned segment is stored for this request."
        )
    try:
        validate_reference(reference, reference_meta.reference_f0_hz)
        if reference_meta.words != reference.words or (
            reference_meta.duration_s != reference.duration_s
        ):
            return unavailable(
                "provider_error", "Stored reference differs from the evaluation request."
            )
        if reference_text != " ".join(word.text for word in reference.words):
            return unavailable(
                "service_unavailable", "Reference text does not match stored alignment."
            )
        if not reference_meta.reference_f0_hz:
            return unavailable("service_unavailable", "Prealigned reference has no F0 features.")
        decoded = await adapters.processor.decode(student)  # type: ignore[union-attr]
        validate_decoded_audio(decoded)
        if student_duration_s is not None and abs(student_duration_s - decoded.duration_s) > 0.25:
            raise ValueError("declared duration disagrees with PCM")
        aligned = await adapters.aligner.align(  # type: ignore[union-attr]
            reference_text=reference_text, words=reference.words, audio=student
        )
        if not same_reference_words(aligned.words, reference.words):
            raise ValueError("the aligner changed the reference word sequence")
        features = await adapters.scorer.features(  # type: ignore[union-attr]
            text=reference_text,
            aligned_words=aligned.words,
            student=student,
            reference=reference_meta,
        )
        words = [
            _score_word(word, features.word_scores[word.id], features.phonemes[word.id])
            for word in aligned.words
        ]
        if len(features.reference_f0_hz) != len(reference_meta.reference_f0_hz):
            raise ValueError("scorer F0 does not follow the stored word grid")
        if (
            len(features.reference_intensity_db) != len(words)
            or not features.student_f0_hz
            or not features.student_intensity_db
        ):
            raise ValueError("missing DTW feature track")
        frame_hz = len(features.student_f0_hz) / decoded.duration_s
        if not math.isfinite(frame_hz) or not 0 < frame_hz <= 1000:
            raise ValueError("student F0 frame rate is invalid")
        pitch_score = dtw_pitch_similarity(features.reference_f0_hz, features.student_f0_hz)
        intensity_score = dtw_intensity_similarity(
            features.reference_intensity_db, features.student_intensity_db
        )
        intonation = 0.85 * pitch_score + 0.15 * intensity_score
        wpm = len(words) * 60 / decoded.duration_s
        reference_wpm = len(words) * 60 / reference_meta.duration_s
        scores = build_scores(
            words,
            intonation=intonation,
            wpm=wpm,
            reference_wpm=reference_wpm,
            duration_s=decoded.duration_s,
        )
        path, _ = dtw_path(features.reference_f0_hz, features.student_f0_hz)
        points = [
            PitchPoint(
                t_s=j / frame_hz,
                reference_hz=features.reference_f0_hz[i],
                student_hz=features.student_f0_hz[j],
            )
            for i, j in path
        ]
    except (ValueError, TypeError, KeyError, ZeroDivisionError, RuntimeError):
        return unavailable("provider_error", "The scoring worker returned an invalid contract.")

    return EvaluateShadowingResponse(
        status="scored",
        segment_id=segment_id,
        words=words,
        scores=scores,
        intonation=intonation,
        wpm=wpm,
        pitch=PitchTrack(
            frame_hz=frame_hz, points=points, dtw_path=path, student_f0_hz=features.student_f0_hz
        ),
        coaching_vi=explanations_for_failed_words(words),
        provider=_provider(
            requested_model,
            available=True,
            code="scored",
            reason="The approved warm-started worker graded in request memory.",
        ),
    )
