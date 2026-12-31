"""Public, versioned examples and failure modes for consumers of speech-eval."""

from __future__ import annotations

SCORING_EXAMPLE = {
    "contract_version": "2026-12-31",
    "status": "scored",
    "segment_id": "seg-001",
    "words": [
        {
            "id": "w-001",
            "text": "Peace",
            "ipa": "p iː s",
            "start_s": 0.1,
            "end_s": 0.6,
            "score": 83.2,
            "gop_pllr": 2.2,
            "status": "assessed",
            "phonemes": [
                {
                    "symbol": "P",
                    "start_s": 0.1,
                    "end_s": 0.2,
                    "gop_pllr": 1.3,
                    "score": 84.0,
                    "status": "assessed",
                },
                {
                    "symbol": "IY1",
                    "start_s": 0.2,
                    "end_s": 0.4,
                    "gop_pllr": 3.0,
                    "score": 86.0,
                    "status": "assessed",
                },
                {
                    "symbol": "S",
                    "start_s": 0.4,
                    "end_s": 0.6,
                    "gop_pllr": 2.3,
                    "score": 83.0,
                    "status": "assessed",
                },
            ],
            "coaching_vi": None,
        }
    ],
    "scores": {
        "accuracy": 83.2,
        "fluency": 91.0,
        "completeness": 100.0,
        "stress": 78.2,
        "overall": 86.0,
    },
    "intonation": 76.0,
    "wpm": 150.0,
    "pitch": {
        "frame_hz": 60.0,
        "student_f0_hz": [122.2, 126.0],
        "dtw_path": [[0, 0], [0, 1]],
        "points": [
            {"t_s": 0.0, "reference_hz": 187.0, "student_hz": 122.2},
            {"t_s": 0.0167, "reference_hz": 187.0, "student_hz": 126.0},
        ],
    },
    "coaching_vi": ["Nghe lại mẫu và đọc chậm các âm được tô đỏ."],
    "provider": {
        "requested_model": "self-hosted-worker",
        "model_available": True,
        "calibration_verified": False,
        "audio_is_normalized_16k_mono_pcm": True,
        "capability": {
            "name": "gop_pllr",
            "state": "available",
            "reason": "Synthetic example",
            "model": "self-hosted-worker",
            "probe": False,
        },
        "fallback": {
            "kind": "free_only",
            "available": True,
            "summary_vi": "Ví dụ, không phải kết quả chấm mẫu thật.",
            "limitations": ["Chưa hiệu chuẩn trên người học."],
        },
    },
    "error": None,
}
