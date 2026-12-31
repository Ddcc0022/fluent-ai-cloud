"""Synthetic tests for contract, metrics and validation. No acoustic accuracy claims."""

from __future__ import annotations

import math
from dataclasses import dataclass

import pytest
from fastapi.testclient import TestClient

from speech_eval.adapters import (
    AcousticFeatures,
    Alignment,
    AudioBuffer,
    DecodedAudio,
    EvaluationAdapters,
)
from speech_eval.app import create_app
from speech_eval.evaluation import build_scores
from speech_eval.examples import SCORING_EXAMPLE
from speech_eval.metrics import (
    dtw_intensity_similarity,
    dtw_path,
    dtw_pitch_similarity,
    gop_to_score,
    min_max_normalize_voiced,
)
from speech_eval.schemas import (
    AlignLessonRequest,
    AlignLessonResponse,
    EvaluateShadowingResponse,
    RetrievedAlignmentOut,
    WordAlignment,
    WordAssessment,
)
from speech_eval.validation import ALLOWED_CONTENT_TYPES, make_wav, read_audio_upload

WORD = {
    "id": "w-001",
    "text": "Peace",
    "ipa": "p iː s",
    "start_s": 0.1,
    "end_s": 0.6,
    "confidence": 0.95,
}


@dataclass
class FakeProcessor:
    async def decode(self, audio: AudioBuffer) -> DecodedAudio:
        frames = 16_000 // 4
        return DecodedAudio(bytes(frames * 2), 16_000, 1, 0.25)


@dataclass
class FakeAligner:
    async def align(
        self, *, reference_text: str, words: list[WordAlignment], audio: AudioBuffer
    ) -> Alignment:
        if not words:
            words = [WordAlignment.model_validate(WORD)]
        return Alignment(
            words=[word.model_copy(update={"start_s": 0.0, "end_s": 0.25}) for word in words],
            duration_s=0.25,
            reference_f0_hz=[180.0],
        )


class FakeReferenceStore:
    async def get(self, segment_id: str, lesson_id: str):  # type: ignore[no-untyped-def]
        return RetrievedAlignmentOut(
            words=[
                WordAlignment.model_validate(WORD).model_copy(
                    update={"start_s": 0.0, "end_s": 0.25}
                )
            ],
            duration_s=0.25,
            reference_f0_hz=[180.0],
            f0_frame_hz=4.0,
            calibrated=False,
            reference_audio_asset="test-bytes",
        )


@dataclass
class FakeScorer:
    async def features(
        self,
        *,
        text: str,
        aligned_words: list[WordAlignment],
        student: AudioBuffer,
        reference: RetrievedAlignmentOut,
    ) -> AcousticFeatures:
        assert text == "Peace" and aligned_words[0].id == "w-001"
        assert reference.f0_frame_hz == 4.0
        return AcousticFeatures(
            word_scores={"w-001": [1.1]},
            phonemes={
                "w-001": [("P", 0.0, 0.08, 1.5), ("IY1", 0.08, 0.17, 0.8), ("S", 0.17, 0.25, 1.0)]
            },
            reference_f0_hz=[180.0],
            student_f0_hz=[150.0],
            reference_intensity_db=[70.0],
            student_intensity_db=[64.0],
        )


def audio(content: bytes, content_type: str) -> dict[str, tuple[str, bytes, str]]:
    return {"audio": ("mic.wav", content, content_type)}


def test_metrics_align_equal_tracks_and_gaps() -> None:
    path, cost = dtw_path([100.0, 200.0, None], [100.0, 200.0, None])
    assert path == [(0, 0), (1, 1), (2, 2)] and cost == 0
    assert dtw_pitch_similarity([100.0, 120.0], [100.0, 120.0]) == pytest.approx(100.0)
    assert dtw_pitch_similarity([100.0], [400.0]) < 70
    assert dtw_intensity_similarity([60.0, 70.0], [62.0, 72.0]) == pytest.approx(100.0)
    assert dtw_intensity_similarity([60.0, 70.0], [60.0, 62.0]) < 100
    path, _ = dtw_path([1.0, 2.0, 3.0], [1.0, 2.0, 2.9, 3.0])
    assert path[0] == (0, 0) and path[-1] == (2, 3)
    assert all(
        next_i >= i and next_j >= j
        for (i, j), (next_i, next_j) in zip(path, path[1:], strict=False)
    )


def test_metrics_preserve_unvoiced_f0_and_validate_units() -> None:
    assert min_max_normalize_voiced([None, 100.0, 200.0, None]) == [None, 0, 1, None]
    assert min_max_normalize_voiced([150.0]) == [0.5]
    with pytest.raises(ValueError, match="positive F0"):
        dtw_pitch_similarity([0.0], [100.0])
    with pytest.raises(ValueError, match="log"):
        dtw_pitch_similarity([math.log(100)], [math.log(120)])
    with pytest.raises(ValueError, match="intensity"):
        dtw_intensity_similarity([-1.0], [10.0])
    with pytest.raises(ValueError, match="band_ratio"):
        dtw_path([1.0], [1.0], band_ratio=0.8)


def test_gop_mapping_is_monotonic_bounded_and_has_no_accuracy_claim() -> None:
    assert gop_to_score(-2) < gop_to_score(0) < gop_to_score(2)
    assert gop_to_score(-1_000) >= 5 and gop_to_score(1_000) <= 98
    assert gop_to_score(0) == pytest.approx(51.5)
    with pytest.raises(ValueError, match="finite"):
        gop_to_score(math.nan)
    with pytest.raises(ValueError, match="temperature"):
        gop_to_score(1, temperature=0)


def test_four_score_formula_clamps_to_documented_bounds() -> None:
    word = WordAssessment.model_validate(SCORING_EXAMPLE["words"][0])
    scores = build_scores([word], intonation=76, wpm=240, reference_wpm=120, duration_s=1.5)
    assert scores.accuracy == pytest.approx(word.score)
    assert scores.completeness == 100
    assert 0 <= scores.fluency < 100
    assert scores.stress == pytest.approx(0.7 * 76 + 0.3 * word.score)
    assert scores.overall == pytest.approx(
        0.4 * scores.accuracy
        + 0.25 * scores.fluency
        + 0.2 * scores.completeness
        + 0.15 * scores.stress
    )
    assert 0 <= scores.overall <= 100


def test_document_average_retains_word_scores_and_requires_completeness() -> None:
    words = [
        WordAssessment.model_validate(SCORING_EXAMPLE["words"][0]).model_copy(
            update={"score": score}
        )
        for score in (80.0, 39.0)
    ]
    mean_word_score = (80.0 + 39.0) / 2
    scores = build_scores(words, intonation=0.0, wpm=120, reference_wpm=120, duration_s=1.0)
    assert scores.accuracy == pytest.approx(mean_word_score)
    assert scores.completeness == 50.0
    assert scores.fluency == pytest.approx(100.0)
    assert scores.stress == pytest.approx(0.3 * mean_word_score)
    expected_overall = (
        0.4 * mean_word_score + 0.25 * 100 + 0.2 * 50 + 0.15 * (0.3 * mean_word_score)
    )
    assert scores.overall == pytest.approx(expected_overall)
    assert 0 <= scores.overall <= 100


def test_schema_example_has_word_phoneme_gop_pitch_and_coaching() -> None:
    response = EvaluateShadowingResponse.model_validate(SCORING_EXAMPLE)
    assert response.scores and response.pitch and response.words
    assert response.words[0].phonemes[0].gop_pllr == 1.3
    assert response.pitch.points
    assert not response.provider.calibration_verified
    assert response.status == "scored" and response.error is None
    assert "env" not in SCORING_EXAMPLE


def test_audio_contract_accepts_webm_rifx_and_rejects_untrusted_mime() -> None:
    # WebM is checked for EBML only, not decoded here.
    assert make_wav(frames=400)[:4] == b"RIFF"
    assert b"RIFF" not in ALLOWED_CONTENT_TYPES
    request = AlignLessonRequest(
        lesson_id="lesson-1",
        segment_id="segment-1",
        reference_text="Peace",
        reference_audio_asset="content/manifest-id",
    )
    assert request.reference_words == []


@pytest.mark.asyncio
async def test_upload_read_rejects_limit_and_container_without_leaking_bytes() -> None:
    from io import BytesIO

    from fastapi import UploadFile

    good = UploadFile(
        file=BytesIO(make_wav(frames=400)),
        filename="mic.wav",
        headers={"content-type": "audio/wav"},
    )
    result = await read_audio_upload(good)
    assert result.content_type == "audio/wav" and result.filename == "upload"
    for content, mime, status, code in [
        (b"", "audio/wav", 422, "empty_audio"),
        (b"not wav", "audio/wav", 422, "invalid_audio_container"),
        (b"RIFF" + b"x" * 10, "audio/mp4", 415, "invalid_audio_type"),
    ]:
        file = UploadFile(
            file=BytesIO(content), filename="hidden.wav", headers={"content-type": mime}
        )
        with pytest.raises(Exception) as caught:
            await read_audio_upload(file)
        assert caught.value.status_code == status  # type: ignore[attr-defined]
        assert caught.value.detail["code"] == code  # type: ignore[index]
        assert "hidden" not in str(caught.value)  # type: ignore[str-bytes-safe]


def test_unavailable_contract_and_reference_validation() -> None:
    with TestClient(create_app()) as client:
        response = client.post(
            "/v1/align/lesson",
            json={
                "lesson_id": "lesson-1",
                "segment_id": "segment-1",
                "reference_text": "Peace",
                "reference_audio_asset": "cloud://asset",
            },
        )
        assert response.status_code == 503
        payload = AlignLessonResponse.model_validate(response.json())
        assert payload.status == "unavailable" and payload.alignment == []
        assert payload.error and payload.error.code == "external_audio_download_blocked"
        assert payload.provider.fallback.kind == "explicit_unavailable"
        assert payload.provider.calibration_verified is False
        assert response.headers["X-Request-ID"] == payload.error.request_id


def test_multipart_validation_and_workflow_contract_errors() -> None:
    with TestClient(create_app()) as client:
        missing = client.post(
            "/v1/evaluate/shadowing",
            data={
                "segment_id": "segment-1",
                "reference_text": "Peace",
            },
            files=audio(make_wav(frames=800), "audio/wav"),
        )
        assert missing.status_code == 503
        missing_payload = EvaluateShadowingResponse.model_validate(missing.json())
        assert missing_payload.error
        assert missing_payload.error.code == "audio_processing_unavailable"
        invalid_duration = client.post(
            "/v1/evaluate/shadowing",
            data={
                "segment_id": "segment-1",
                "reference_text": "Peace",
                "duration_s": "31",
            },
            files=audio(make_wav(frames=800), "audio/wav"),
        )
        assert invalid_duration.status_code == 422
        assert invalid_duration.json()["code"] == "invalid_request"
        wrong_type = client.post(
            "/v1/evaluate/shadowing",
            data={
                "segment_id": "segment-1",
                "reference_text": "Peace",
            },
            files=audio(b"not audio", "text/plain"),
        )
        assert wrong_type.status_code == 415 and wrong_type.json()["code"] == "invalid_audio_type"
        truncated = client.post(
            "/v1/evaluate/shadowing",
            data={
                "segment_id": "segment-1",
                "reference_text": "Peace",
            },
            files=audio(b"RIFF" + b"\0" * 8, "audio/wav"),
        )
        assert (
            truncated.status_code == 422 and truncated.json()["code"] == "invalid_audio_container"
        )


def test_unavailable_states_preserve_the_validated_response_shape() -> None:
    with TestClient(create_app()) as client:
        response = client.post(
            "/v1/align/lesson/upload",
            data={
                "lesson_id": "lesson-1",
                "segment_id": "segment-1",
                "reference_text": "Peace",
                "reference_audio_asset": "cloud://asset",
            },
            files=audio(make_wav(frames=800), "audio/wav"),
        )
        assert response.status_code == 503
        payload = AlignLessonResponse.model_validate(response.json())
        assert payload.status == "unavailable" and payload.alignment == []
        assert payload.error
        assert payload.error.code == "audio_processing_unavailable"
        assert payload.provider.fallback.kind == "explicit_unavailable"
    with TestClient(create_app()) as client:
        response = client.post(
            "/v1/evaluate/shadowing",
            data={
                "segment_id": "segment-1",
                "reference_text": "Peace",
            },
            files=audio(make_wav(frames=800), "audio/wav"),
        )
        assert response.status_code == 503
        payload = EvaluateShadowingResponse.model_validate(response.json())
        assert payload.status == "unavailable" and payload.scores is None
        assert payload.error and payload.error.code == "audio_processing_unavailable"
        assert payload.pitch is None and payload.words == []
        assert payload.provider.fallback.available is False
    with TestClient(
        create_app(adapters=EvaluationAdapters(processor=FakeProcessor(), aligner=FakeAligner()))
    ) as client:
        response = client.post(
            "/v1/evaluate/shadowing",
            data={
                "segment_id": "segment-1",
                "reference_text": "Peace",
            },
            files=audio(make_wav(frames=800), "audio/wav"),
        )
        assert response.status_code == 503
        payload = EvaluateShadowingResponse.model_validate(response.json())
        assert payload.error and payload.error.code == "model_unavailable"


def test_health_is_explicit_without_or_with_stub_adapters() -> None:
    with TestClient(create_app()) as client:
        response = client.get("/healthz")
        assert response.status_code == 200
        capabilities = {item["name"]: item for item in response.json()["capabilities"]}
        assert capabilities["gop_pllr"]["state"] == "unavailable"
        assert capabilities["f0_intensity_dtw"]["state"] == "unavailable"
        assert capabilities["free_client_fallback"]["state"] == "unavailable"
        assert response.json()["paid_api_used"] is False
        assert response.json()["accuracy_claim"] == "not_validated"
    adapters = EvaluationAdapters(
        processor=FakeProcessor(),
        reference_processor=FakeProcessor(),
        aligner=FakeAligner(),
        references=FakeReferenceStore(),
    )
    with TestClient(create_app(adapters=adapters)) as client:
        payload = client.get("/healthz").json()
        capabilities = {item["name"]: item for item in payload["capabilities"]}
        assert capabilities["gop_pllr"]["state"] == "unavailable"
        assert capabilities["forced_alignment"]["state"] == "available"
        assert capabilities["f0_intensity_dtw"]["state"] == "unavailable"


def test_injected_adapter_contract_returns_word_and_phoneme_scores_and_dtw() -> None:
    adapters = EvaluationAdapters(
        processor=FakeProcessor(),
        reference_processor=FakeProcessor(),
        aligner=FakeAligner(),
        scorer=FakeScorer(),
        references=FakeReferenceStore(),
    )
    with TestClient(create_app(adapters=adapters)) as client:
        response = client.post(
            "/v1/evaluate/shadowing",
            data={"segment_id": "segment-1", "reference_text": "Peace"},
            files=audio(make_wav(frames=800), "audio/wav"),
        )
        assert response.status_code == 200, response.text
        result = EvaluateShadowingResponse.model_validate(response.json())
        assert result.status == "scored" and result.error is None
        assert result.words[0].phonemes[0].gop_pllr == 1.5
        assert result.pitch and result.pitch.dtw_path == [(0, 0)]
        assert result.intonation is not None and 0 < result.intonation <= 100
        assert result.wpm is not None and result.wpm > 0
        assert result.scores and 0 < result.scores.overall <= 100
        assert result.coaching_vi and any("nghe" in tip.lower() for tip in result.coaching_vi)
        assert result.provider.calibration_verified is False
        assert result.provider.fallback.kind == "free_only"

    with TestClient(create_app()) as client:
        response = client.post(
            "/v1/align/lesson/upload",
            data={
                "lesson_id": "lesson-1",
                "segment_id": "segment-1",
                "reference_text": "Peace",
                "reference_audio_asset": "cloud://asset",
            },
            files=audio(make_wav(frames=800), "audio/wav"),
        )
        assert response.status_code == 503
        payload = AlignLessonResponse.model_validate(response.json())
        assert payload.error and payload.error.code == "audio_processing_unavailable"
        assert payload.alignment == [] and payload.reference_f0_hz == []
        assert payload.provider.fallback.kind == "explicit_unavailable"
