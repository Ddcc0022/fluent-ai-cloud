"""Contract policies, not a deployable LLM or LanguageTool client."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

QUICK_CHECK_MAX_CHARACTERS = 8_000
FAST_API_MAX_DEBOUNCE_SECONDS = 3.5
DEEP_GRADE_NO_CHECKED_PROVIDER = "unconfigured"
DEEP_GRADE_ONLY_CODES = (
    "enabled",
    "disabled_deep_grade_unconfigured",
    "disabled_no_checked_free_runtime",
    "disabled_budget_guard",
)
DEEP_GRADE_REGISTRATION_CONTRACT = {
    "provider_registration": "required before service activation; credentials are cloud-side only",
    "protocol": "self-hosted OpenAI-compatible /v1/chat/completions",
    "auth_header": "Authorization: Bearer $DEEP_GRADE_API_KEY (must be injected server-side)",
    "supports_system_prompt": True,
    "allowed_response_formats": ["json_object", "json_schema_when_supported"],
    "candidate_registry": ["Qwen3-14B", "Gemma 4 26B A4B", "Qwen3.6-35B-A3B"],
    "requires": [
        "confirmed free container host: Modal Starter with scaledown_window=60",
        "license and model revision reviewed; no weights loaded in this package",
        "hard budget guard below $28/mo, no shared endpoint, no auto-upgrade",
        "model capability probe for strict schema output before enabling this route",
        "timeout/cancellation mapping and sanitized logging of no raw essay text",
    ],
}
DEEP_GRADE_JSON_CONTRACT = {
    "type": "json_schema",
    "strict": True,
    "schema": {
        "type": "object",
        "additionalProperties": False,
        "required": ["rubric", "scores", "excerpts", "model_revision"],
        "properties": {
            "rubric": {"enum": ["IELTS_WRITING_TASK_2", "CEFR"]},
            "scores": {
                "type": "object",
                "additionalProperties": False,
                "required": ["task_response", "coherence_cohesion", "lexical_resource", "grammar"],
                "properties": {
                    criterion: {"type": "number"}
                    for criterion in (
                        "task_response",
                        "coherence_cohesion",
                        "lexical_resource",
                        "grammar",
                    )
                },
            },
            "excerpts": {
                "type": "array",
                "maxItems": 100,
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["start", "end", "original", "explanation_vi", "upgrade"],
                    "properties": {
                        "start": {"type": "integer", "minimum": 0},
                        "end": {"type": "integer", "minimum": 0},
                        "original": {"type": "string"},
                        "explanation_vi": {"type": "string"},
                        "upgrade": {"type": "string"},
                    },
                },
            },
            "model_revision": {"type": "string"},
            "sample_answer": {"type": "string"},
        },
    },
}
QUICK_CHECK_ADAPTER_CONTRACT = {
    "endpoint": "/v2/check",
    "language": "en-US | en-GB",
    "language_param": "language",
    "timeout_seconds": 2.0,
    "max_concurrent": 2,
    "slow_client_debounce_seconds": 3.5,
    "public_fallback_debounce_seconds": 3.5,
    "applicable_services": ["spelling", "grammar", "style", "confused_words"],
    "request_text_as_form_not_query": True,
    "limits": {"max_text_characters": QUICK_CHECK_MAX_CHARACTERS, "max_matches": 100},
    "deployment": {
        "upstream": "erikvl87/languagetool:6.8 (verify upstream license before deployment)",
        "runtime": "Hugging Face Spaces Free CPU 16 GB; ngran model package; no local Docker",
        "fallback": "public LanguageTool after a debounced unavailable/space response",
        "hidden_services": "server-side env only; never ship endpoints/secrets to browser",
    },
}


class StrictWritingModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class QuickCheckRequest(StrictWritingModel):
    text: Annotated[str, Field(min_length=1, max_length=QUICK_CHECK_MAX_CHARACTERS)]
    language: Literal["en-US", "en-GB"] = "en-US"

    @model_validator(mode="after")
    def reject_blank_text(self) -> QuickCheckRequest:
        if not self.text.strip():
            raise ValueError("text must not be blank")
        return self


class QuickCheckMatch(StrictWritingModel):
    offset: int = Field(ge=0)
    length: Annotated[int, Field(ge=1, le=QUICK_CHECK_MAX_CHARACTERS)]
    message: str = Field(max_length=2_000)
    replacements: list[str] = Field(max_length=20)
    rule_id: str = Field(max_length=100)
    category: Literal["spelling", "grammar", "style", "confused_words", "other"] = "other"


class QuickCheckResponse(StrictWritingModel):
    matches: list[QuickCheckMatch] = Field(max_length=100)
    provider: Literal["self_hosted_space", "public_fallback"]
    degraded: bool = False


class WritingMetrics(StrictWritingModel):
    word_count: int = Field(ge=0)
    unique_word_count: int = Field(ge=0)
    type_token_ratio: float = Field(ge=0, le=1)
    sentence_count: int = Field(ge=0)
    average_sentence_length: float = Field(ge=0)


def raw_languagetool_offset(offset: int, length: int, text_length: int) -> tuple[int, int] | None:
    """Convert server offsets (often UTF-16) at the adapter boundary without changing content."""
    # This helper is NOT an index into a Python or JavaScript string. Adapter parsers must use
    # the documented units for their target (UTF-16 offset to UTF-16 editor half-open range);
    # this helper only rejects out-of-range ranges before conversion.
    if offset < 0 or length <= 0 or offset + length > text_length:
        return None
    return offset, offset + length


def map_languagetool_match(match: dict[str, object], text: str) -> QuickCheckMatch | None:
    """Translate an already-decoded /v2/check match to an exact, bounded editor range."""
    offsets = match.get("offset")
    length = match.get("length")
    if not isinstance(offsets, int) or isinstance(offsets, bool):
        return None
    if not isinstance(length, int) or isinstance(length, bool):
        return None
    start, end = offsets, offsets + length
    # The Cloud adapter must first translate LanguageTool UTF-16 offsets into Python code-point
    # positions. Reject any raw range that lands inside a surrogate pair or outside the text.
    if start < 0 or end <= start or end > len(text) or not text[start:end].isprintable():
        return None
    if 0xD800 <= ord(text[start]) <= 0xDFFF:
        return None
    raw_replacements = match.get("replacements", [])
    replacements = (
        [
            item["value"]
            for item in raw_replacements[:20]
            if isinstance(item, dict)
            and isinstance(item.get("value"), str)
            and len(item["value"]) <= 200
        ]
        if isinstance(raw_replacements, list)
        else []
    )
    message = match.get("message", "")
    rule = match.get("rule", {})
    rule_id = rule.get("id", "") if isinstance(rule, dict) else ""
    category = (
        rule.get("category", {}).get("id", "")
        if isinstance(rule, dict) and isinstance(rule.get("category"), dict)
        else ""
    )
    kind = {
        "TYPOS": "spelling",
        "GRAMMAR": "grammar",
        "STYLE": "style",
        "CONFUSED_WORDS": "confused_words",
    }.get(category, "other")
    return QuickCheckMatch(
        offset=start,
        length=end - start,
        message=message if isinstance(message, str) else "LanguageTool match",
        replacements=replacements,
        rule_id=rule_id if isinstance(rule_id, str) else "",
        category=kind,
    )


class WritingExcerpt(StrictWritingModel):
    start: int = Field(ge=0)
    end: int = Field(gt=0)
    original: str = Field(max_length=4_000)
    explanation_vi: str = Field(max_length=2_000)
    upgrade: str = Field(max_length=4_000)

    @model_validator(mode="after")
    def validate_range(self) -> WritingExcerpt:
        if self.end <= self.start:
            raise ValueError("end must be greater than start")
        return self


class WritingScores(StrictWritingModel):
    task_response: float = Field(ge=0, le=9)
    coherence_cohesion: float = Field(ge=0, le=9)
    lexical_resource: float = Field(ge=0, le=9)
    grammar: float = Field(ge=0, le=9)

    @model_validator(mode="after")
    def validate_final_band(self) -> WritingScores:
        values = (self.task_response, self.coherence_cohesion, self.lexical_resource, self.grammar)
        if any(not 0 <= value <= 9 or value * 2 != int(value * 2) for value in values):
            raise ValueError("IELTS scores must be finite and in 0.5 increments")
        return self


class WritingDeepGradeRequest(StrictWritingModel):
    text: Annotated[str, Field(min_length=1, max_length=QUICK_CHECK_MAX_CHARACTERS)]
    rubric: Literal["IELTS_WRITING_TASK_2", "CEFR"] = "IELTS_WRITING_TASK_2"


class WritingDeepGradeResponse(StrictWritingModel):
    rubric: Literal["IELTS_WRITING_TASK_2", "CEFR"]
    scores: WritingScores
    excerpts: list[WritingExcerpt] = Field(max_length=100)
    sample_answer: str | None = Field(default=None, max_length=8_000)
    model_revision: str = Field(max_length=200)


def map_deep_grade(raw: dict[str, object], text: str) -> WritingDeepGradeResponse:
    """Reject extra keys, invalid band steps, raw HTML and citation offsets not from this essay."""
    try:
        response = WritingDeepGradeResponse.model_validate(raw)
    except Exception:
        raise ValueError("deep-grade output failed the strict writing schema") from None
    for excerpt in response.excerpts:
        if excerpt.end > len(text) or text[excerpt.start : excerpt.end] != excerpt.original:
            raise ValueError("deep-grade excerpt must match the submitted text exactly")
    if any("<" in piece and ">" in piece for piece in [response.sample_answer or ""]):
        raise ValueError("raw HTML is not accepted")
    if any(
        "<" in piece and ">" in piece
        for excerpt in response.excerpts
        for piece in (
            excerpt.explanation_vi,
            excerpt.upgrade,
        )
    ):
        raise ValueError("raw HTML is not accepted")
    return response
