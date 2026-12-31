import json

import httpx
import pytest
from pydantic import ValidationError

from writing_eval.adapters import imports_for_frontend
from writing_eval.app import create_app
from writing_eval.schemas import Grade, GradeRequest, QuickCheckRequest
from writing_eval.settings import ConfigurationError, Settings
from writing_eval.stats import calculate_style_stats


def score(band=None, level=None):
    return {"band": band, "level": level, "explanation_vi": "Giải thích mẫu."}


def grade_payload(*, ielts=True):
    scores = {
        key: score(band=6.5 if ielts else None, level=None if ielts else "B2")
        for key in ("TR", "CC", "LR", "GRA")
    }
    return {
        "scores": scores,
        "sentence_revisions": [
            {
                "original": "It rain.",
                "explanation_vi": "Chia động từ theo chủ ngữ.",
                "upgraded": "It rains.",
            }
        ],
        "sample_answer": "A plain-text model answer.",
    }


def completion(content):
    return httpx.Response(
        200,
        json={"choices": [{"message": {"role": "assistant", "content": content}}]},
    )


def test_cpu_stats_and_missing_language_tool_are_independent():
    request = QuickCheckRequest(
        text="The good book is good. A good book is here!", language="en-GB"
    )
    stats = calculate_style_stats(request.text)
    assert stats.word_count == 10
    assert stats.sentence_count == 2
    assert stats.average_sentence_length == 5
    assert stats.type_token_ratio == 0.6
    assert stats.repeated_words == ["good"]
    assert sum(stats.cefr_distribution.values()) == 1.0
    assert set(stats.cefr_distribution) == {"A1", "A2", "B1", "B2", "C1", "C2"}


def test_cefr_fixture_does_not_classify_unknown_words():
    stats = calculate_style_stats("xyzzy frantic")
    assert stats.cefr_distribution == {key: 0 for key in ("A1", "A2", "B1", "B2", "C1", "C2")}


def test_invalid_grade_shapes_are_rejected():
    with pytest.raises(ValidationError):
        Grade.model_validate(
            {**grade_payload(), "scores": {**grade_payload()["scores"], "TR": score(6.25)}}
        )
    with pytest.raises(ValidationError):
        Grade.model_validate(
            {
                **grade_payload(),
                "scores": {**grade_payload()["scores"], "TR": score(band=None, level="B2")},
            }
        )
    with pytest.raises(ValidationError):
        Grade.model_validate(
            {
                **grade_payload(),
                "scores": {**grade_payload()["scores"], "TR": score(band=6, level="B2")},
            }
        )
    with pytest.raises(ValidationError):
        Grade.model_validate(
            {**grade_payload(), "scores": {**grade_payload()["scores"], "TR": score()}}
        )
    with pytest.raises(ValidationError):
        Grade.model_validate(
            {**grade_payload(), "scores": {**grade_payload()["scores"], "TR": score(level="X1")}}
        )


def test_cefr_requires_all_criteria_to_have_levels():
    assert not Grade.model_validate(grade_payload(ielts=False)).scores.TR.band
    with pytest.raises(ValidationError):
        Grade.model_validate(
            {**grade_payload(), "scores": {**grade_payload()["scores"], "TR": score(level="B2")}}
        )


@pytest.mark.asyncio
async def test_unconfigured_endpoints_are_honest_and_no_network_is_attempted():
    async def fail_on_network(request):
        raise AssertionError("Unexpected request")

    async with httpx.AsyncClient(transport=httpx.MockTransport(fail_on_network)) as client:
        transport = httpx.ASGITransport(app=create_app(Settings(), client))
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as api:
            check = await api.post("/api/v1/writing/quick-check", json={"text": "The book is old."})
            grade = await api.post(
                "/api/v1/writing/deep-grade",
                json={"prompt": "Describe your day.", "text": "The book is old."},
            )
            health = await api.get("/healthz")
    assert check.status_code == 200
    assert check.json()["stats"]["word_count"] == 4
    assert check.json()["matches"] == []
    assert check.json()["grammar"]["available"] is False
    assert check.json()["grammar"]["code"] == "not_configured"
    assert grade.json()["available"] is False
    assert grade.json()["grade"] is None
    assert {c["name"]: c["available"] for c in health.json()["capabilities"]} == {
        "quick_check": False,
        "deep_grade": False,
    }


@pytest.mark.asyncio
async def test_quick_check_maps_language_tool_errors_and_styling():
    async def upstream(request):
        assert request.url == "http://lt/v2/check"
        assert request.content != b""
        return httpx.Response(
            200,
            json={"matches": [{**match, "offset": 0, "length": 0}]},
        )

    match = {
        "message": "Possible typo",
        "shortMessage": "Typing error",
        "replacements": [{"value": "apple"}],
        "context": {"text": "Aple!", "offset": 0, "length": 4},
        "rule": {
            "id": "MORFOLOGIK_RULE_EN_US",
            "description": "Spelling mistake",
            "issueType": "misspelling",
        },
    }
    body = {"text": "Aple!", "language": "en-GB"}
    async with httpx.AsyncClient(transport=httpx.MockTransport(upstream)) as client:
        transport = httpx.ASGITransport(
            app=create_app(Settings(languagetool_url="http://lt"), client)
        )
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as api:
            bad_range = await api.post("/api/v1/writing/quick-check", json=body)
            assert bad_range.json()["grammar"]["code"] == "upstream_error"

    async def valid(request):
        assert request.url == "http://lt/v2/check"
        assert "en-GB" in request.content.decode("utf-8")
        m = {**match, "offset": 0, "length": 4}
        return httpx.Response(
            200, json={"matches": [m, {**m, "rule": {**m["rule"], "issueType": "style"}}]}
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(valid)) as client:
        transport = httpx.ASGITransport(
            app=create_app(Settings(languagetool_url="http://lt/"), client)
        )
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as api:
            result = (await api.post("/api/v1/writing/quick-check", json=body)).json()
    assert result["grammar"]["available"] is True
    assert [(m["offset"], m["length"], m["rule_type"]) for m in result["matches"]] == [
        (0, 4, "spelling"),
        (0, 4, "style"),
    ]
    assert result["matches"][0]["replacements"] == ["apple"]
    assert {item["color"] for item in imports_for_frontend(result["matches"])} == {"red", "purple"}


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("transport_result", "code"),
    [
        (httpx.ReadTimeout("timed out"), "timeout"),
        (httpx.ConnectError("unavailable"), "upstream_error"),
        (httpx.Response(503, text="<script>upstream failure</script>"), "upstream_error"),
        (httpx.Response(200, json={"not_matches": True}), "upstream_error"),
    ],
)
async def test_quick_check_preserves_stats_on_failure(transport_result, code):
    async def upstream(request):
        if isinstance(transport_result, Exception):
            raise transport_result
        return transport_result

    async with httpx.AsyncClient(transport=httpx.MockTransport(upstream)) as client:
        transport = httpx.ASGITransport(
            app=create_app(Settings(languagetool_url="http://lt"), client)
        )
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as api:
            response = await api.post("/api/v1/writing/quick-check", json={"text": "One sentence."})
    result = response.json()
    assert result["stats"]["word_count"] == 2
    assert result["grammar"]["available"] is False
    assert result["grammar"]["code"] == code
    assert "script" not in response.text


@pytest.mark.asyncio
@pytest.mark.parametrize(("ielts", "standard"), [(True, "ielts"), (False, "cefr")])
async def test_deep_grade_requests_strict_json_and_validates_response(ielts, standard):
    content = json.dumps(grade_payload(ielts=ielts))

    async def upstream(request):
        assert str(request.url) == "https://grader/v1/chat/completions"
        assert request.headers["Authorization"] == "Bearer test-key"
        data = json.loads(request.content)
        assert data["model"] == "model-id"
        assert data["temperature"] == 0
        assert data["stream"] is False
        assert data["response_format"]["type"] == "json_schema"
        assert data["response_format"]["json_schema"]["strict"] is True
        assert data["guided_json"] == data["response_format"]["json_schema"]["schema"]
        assert "TR" in data["guided_json"]["properties"]["scores"]["properties"]
        return completion(content)

    settings = Settings(
        llm_base_url="https://grader/v1", llm_model="model-id", llm_api_key="test-key"
    )
    async with httpx.AsyncClient(transport=httpx.MockTransport(upstream)) as client:
        transport = httpx.ASGITransport(app=create_app(settings, client))
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as api:
            response = await api.post(
                "/api/v1/writing/deep-grade",
                json={
                    "prompt": "Describe your day.",
                    "text": "The book is old.",
                    "standard": standard,
                },
            )
    assert response.status_code == 200
    assert response.json()["available"] is True
    assert response.json()["grade"] == grade_payload(ielts=ielts)
    if ielts:
        assert response.json()["grade"]["scores"]["TR"]["band"] == 6.5
    else:
        assert response.json()["grade"]["scores"]["TR"]["level"] == "B2"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("response", "code"),
    [
        (httpx.ReadTimeout("timed out"), "timeout"),
        (httpx.ConnectError("unavailable"), "invalid_or_unavailable"),
        (httpx.Response(500, text="provider secret"), "invalid_or_unavailable"),
        (completion("<script>raw LLM HTML</script>"), "invalid_or_unavailable"),
        (completion("```json\n" + json.dumps(grade_payload()) + "\n```"), "invalid_or_unavailable"),
        (
            completion(json.dumps({**grade_payload(), "html": "<b>unsafe</b>"})),
            "invalid_or_unavailable",
        ),
        (
            completion(
                json.dumps(
                    {**grade_payload(), "scores": {**grade_payload()["scores"], "TR": score(6.25)}}
                )
            ),
            "invalid_or_unavailable",
        ),
        (completion(json.dumps(grade_payload())), None),
    ],
)
async def test_deep_grade_fails_closed_without_partial_grade(response, code):
    # The final case is an IELTS grade received for a CEFR request.
    request_standard = "cefr" if code is None else "ielts"
    code = code or "invalid_or_unavailable"

    async def upstream(request):
        if isinstance(response, Exception):
            raise response
        return response

    async with httpx.AsyncClient(transport=httpx.MockTransport(upstream)) as client:
        transport = httpx.ASGITransport(
            app=create_app(Settings(llm_base_url="https://grader/v1"), client)
        )
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as api:
            response = await api.post(
                "/api/v1/writing/deep-grade",
                json={
                    "prompt": "Describe your day.",
                    "text": "A plain sentence.",
                    "standard": request_standard,
                },
            )
    assert response.status_code == 200
    assert response.json()["available"] is False
    assert response.json()["grade"] is None
    assert response.json()["code"] == code
    assert "provider secret" not in response.text
    assert "script" not in response.text
    assert "```" not in response.text


def test_configuration_rejects_external_secret_material_and_safe_error_messages():
    assert Settings(languagetool_url="https://lt.example:443/").languagetool_url
    for URL_field in ("languagetool_url", "llm_base_url"):
        with pytest.raises(ValidationError):
            Settings(**{URL_field: "ftp://bad"})
        with pytest.raises(ValidationError):
            Settings(**{URL_field: "https://username:password@host/x"})
        with pytest.raises(ValidationError):
            Settings(**{URL_field: "https://host/x?key=secret"})
    message = str(
        ConfigurationError("llm_base_url must not contain credentials, query, or fragment")
    )
    assert "password" not in message


@pytest.mark.asyncio
async def test_validation_errors_are_structured_and_do_not_reflect_text():
    app = create_app(Settings())
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as api:
        response = await api.post(
            "/api/v1/writing/deep-grade", json={"prompt": "   ", "text": "SECRET"}
        )
        bad_locale = await api.post(
            "/api/v1/writing/quick-check", json={"text": "A sentence.", "language": "fr-FR"}
        )
    assert response.status_code == 422
    assert response.json()["detail"][0]["type"] == "value_error"
    assert "SECRET" not in response.text
    assert bad_locale.status_code == 422
    with pytest.raises(ValidationError):
        GradeRequest(prompt="Task", text="Essay", standard="ielts", rubric="NOPE")
