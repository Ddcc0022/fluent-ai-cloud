"""Validated writing adapter contracts, with no live LanguageTool or paid/self-hosted grader."""

from uuid import UUID

import pytest

from rag_ingest.ingestion import IngestionFailure, ingest_markdown_in_memory
from rag_ingest.schemas import LicenseTier
from rag_ingest.writing import (
    DEEP_GRADE_JSON_CONTRACT,
    DEEP_GRADE_NO_CHECKED_PROVIDER,
    DEEP_GRADE_ONLY_CODES,
    DEEP_GRADE_REGISTRATION_CONTRACT,
    QUICK_CHECK_ADAPTER_CONTRACT,
    QuickCheckRequest,
    WritingScores,
    map_deep_grade,
    map_languagetool_match,
    raw_languagetool_offset,
)

ESSAY = "Students learn from synthetic examples. Teachers guides the lesson."


def deep_output(score=6.5, raw_html=False):
    return {
        "rubric": "IELTS_WRITING_TASK_2",
        "scores": {
            "task_response": score,
            "coherence_cohesion": 6,
            "lexical_resource": 6.5,
            "grammar": 5.5,
        },
        "excerpts": [
            {
                "start": 0,
                "end": 8,
                "original": ESSAY[:8],
                "explanation_vi": "Synthetic explanation",
                "upgrade": "<b>not allowed</b>" if raw_html else "Students grow.",
            }
        ],
        "model_revision": "synthetic-model@revision",
        "sample_answer": "<script>render()</script>" if raw_html else "A synthetic sample answer.",
    }


def test_quick_check_input_bounds_and_locale():
    assert QuickCheckRequest(text="Synthetic lesson.", language="en-GB").language == "en-GB"
    for payload in (
        {"text": "Synthetic lesson.", "language": "vi-VN"},
        {"text": ""},
        {"text": "x" * 8001},
        {"text": "Synthetic lesson.", "user_id": "untrusted"},
    ):
        try:
            QuickCheckRequest.model_validate(payload)
        except ValueError:
            pass
        else:
            raise AssertionError("Quick-check request must reject unsupported fields and sizes")


def test_offset_mapping_is_exact_and_rejects_stale_ranges():
    match = {
        "offset": ESSAY.index("guides"),
        "length": len("guides"),
        "message": "Synthetic grammar error",
        "replacements": [{"value": "guide"}, {"value": "guided"}],
        "rule": {"id": "SYNTHETIC_RULE", "category": {"id": "GRAMMAR"}},
    }
    mapped = map_languagetool_match(match, ESSAY)
    assert mapped is not None
    assert (mapped.offset, mapped.length) == (ESSAY.index("guides"), len("guides"))
    assert ESSAY[mapped.offset : mapped.offset + mapped.length] == "guides"
    assert mapped.replacements[:2] == ["guide", "guided"]
    assert mapped.category == "grammar"
    assert raw_languagetool_offset(20, 6, len(ESSAY)) == (20, 26)
    assert raw_languagetool_offset(20, 6, 5) is None
    assert map_languagetool_match({**match, "offset": len(ESSAY)}, ESSAY) is None
    assert map_languagetool_match({**match, "length": 0}, ESSAY) is None
    assert map_languagetool_match({**match, "length": "6"}, ESSAY) is None
    # UTF-16 units are not Python code points. The adapter must remap them before constructing
    # the exact editor span, so an unremapped, out-of-range span is rejected here.
    assert map_languagetool_match({**match, "offset": 20, "length": 1000}, ESSAY) is None


def test_quick_check_and_deep_grade_do_not_enable_services_or_accept_any_model_gate():
    assert DEEP_GRADE_NO_CHECKED_PROVIDER == "unconfigured"
    assert "disabled_deep_grade_unconfigured" in DEEP_GRADE_ONLY_CODES
    assert QUICK_CHECK_ADAPTER_CONTRACT["public_fallback_debounce_seconds"] >= 3.5
    assert QUICK_CHECK_ADAPTER_CONTRACT["slow_client_debounce_seconds"] >= 3.5
    assert QUICK_CHECK_ADAPTER_CONTRACT["applicable_services"] == [
        "spelling",
        "grammar",
        "style",
        "confused_words",
    ]
    assert (
        DEEP_GRADE_REGISTRATION_CONTRACT["protocol"]
        == "self-hosted OpenAI-compatible /v1/chat/completions"
    )
    assert DEEP_GRADE_JSON_CONTRACT["strict"]
    assert DEEP_GRADE_JSON_CONTRACT["schema"]["additionalProperties"] is False
    assert (
        DEEP_GRADE_JSON_CONTRACT["schema"]["properties"]["scores"]["additionalProperties"] is False
    )


def test_deep_grade_accepts_validated_json_half_band_scores_and_exact_offsets():
    parsed = map_deep_grade(deep_output(), ESSAY)
    assert parsed.scores.grammar == 5.5
    assert parsed.excerpts[0].start == 0 and parsed.excerpts[0].end == 8
    assert parsed.sample_answer == "A synthetic sample answer."
    for score in (0, 0.5, 9):
        assert WritingScores(**deep_output(score=score)["scores"]).task_response == score
    for score in (-0.5, 9.5, 6.25, float("nan"), "not a number"):
        with pytest.raises(ValueError):
            WritingScores(**deep_output(score=score)["scores"])


@pytest.mark.parametrize(
    "mutation",
    [
        lambda data: data.update({"unexpected": 1}),
        lambda data: data.update({"rubric": "native"}),
        lambda data: data["excerpts"][0].update({"start": -1}),
        lambda data: data["excerpts"][0].update({"original": "Written text"}),
        lambda data: data["excerpts"][0].update({"end": 1000}),
        lambda data: data["excerpts"][0].update({"explanation_vi": "<em>unsafe HTML</em>"}),
        lambda data: data.update({"sample_answer": "<div>unsafe HTML</div>"}),
    ],
)
def test_deep_grade_rejects_invalid_schema_ranges_and_html(mutation):
    data = deep_output()
    mutation(data)
    with pytest.raises(ValueError):
        map_deep_grade(data, ESSAY)


def test_ingest_is_in_memory_and_cleanup_runs_on_success_and_failure():
    class Embedder:
        def __init__(self, vectors):
            self.vectors = vectors
            self.batches = []

        async def embed_documents(self, texts):
            self.batches.append(texts)
            if isinstance(self.vectors, Exception):
                raise self.vectors
            return self.vectors

    class LifeCycle:
        def __init__(self):
            self.deletes = []

        async def delete(self, *, key, upload_id):
            self.deletes.append((key, upload_id))

    user_id = UUID("00000000-0000-0000-0000-000000000001")
    tenant_id = UUID("00000000-0000-0000-0000-000000000011")
    upload_id = UUID("00000000-0000-0000-0000-000000000051")

    async def run(vectors, commercial_safe=False, tier=LicenseTier.COMMERCIAL_SAFE):
        lifecycle = LifeCycle()
        records = await ingest_markdown_in_memory(
            markdown="Synthetic first sentence. Synthetic second sentence.",
            filename="notes.md",
            upload_id=upload_id,
            owner_id=user_id,
            tenant_id=tenant_id,
            license_tier=tier,
            embedder=Embedder(vectors),
            cleanup=lifecycle,
            object_key=f"private/temp/{upload_id}.md",
            commercial_safe=commercial_safe,
        )
        return records, lifecycle

    records, success_cleanup = asyncio_run(run([[0.0] * 1024]))
    assert len(records) == 1
    assert records[0].owner_id == user_id and records[0].tenant_id == tenant_id
    assert records[0].draft.ordinal == 0
    assert success_cleanup.deletes == [(f"private/temp/{upload_id}.md", upload_id)]

    with pytest.raises(IngestionFailure):
        asyncio_run(run([[0.0] * 1023]))
    with pytest.raises(IngestionFailure):
        asyncio_run(run(RuntimeError("synthetic embedding outage")))
    with pytest.raises(IngestionFailure):
        asyncio_run(
            run(
                [[0.0] * 1024],
                commercial_safe=True,
                tier=LicenseTier.RESEARCH_NON_COMMERCIAL,
            )
        )

    class TransientCleanUpFailure(LifeCycle):
        async def delete(self, *, key, upload_id):
            await super().delete(key=key, upload_id=upload_id)
            raise ConnectionError("synthetic cleanup retry needed")

    async def cleanup_fails():
        return await ingest_markdown_in_memory(
            markdown="Synthetic first sentence.",
            filename="notes.md",
            upload_id=upload_id,
            owner_id=user_id,
            tenant_id=tenant_id,
            license_tier=LicenseTier.COMMERCIAL_SAFE,
            embedder=Embedder([[0.0] * 1024]),
            cleanup=TransientCleanUpFailure(),
            object_key=f"private/temp/{upload_id}.md",
        )

    with pytest.raises(IngestionFailure):
        asyncio_run(cleanup_fails())


def asyncio_run(call):
    # Local pytest runner is synchronous; no outbound API or service execution is required.
    import asyncio

    return asyncio.run(call)
