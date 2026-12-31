# Writing service boundary (Prompt 6)

An async FastAPI/Pydantic v2 adapter service with two independent self-hosted endpoints. It
does not own authentication, a database, quotas, UI/editor integration, question storage, or
model deployment. The consuming API should authenticate requests and persist user grades.

- `POST /api/v1/writing/quick-check`: English grammar/style matches, their checked text
  ranges, safe UI styling labels, and CPU statistics. Style statistics use a small
  hand-authored CEFR fixture, **not a validated full cefrpy vocabulary model**.
- `POST /api/v1/writing/deep-grade`: strict JSON from an application-selected compatible
  endpoint, with all four criteria and IELTS 0–9 half points or an explicit CEFR same-level
  interpretation. Sentence text may contain arbitrary characters: this service never
  requests, parses or renders HTML. The UI must display strings as text.

## Configuration and failure states

Set `WRITING_LANGUAGETOOL_URL=http://...:8010` for LanguageTool 6.8's `/v2/check`
compatibility contract (supports `en-US` and `en-GB`) and
`WRITING_LLM_BASE_URL=https://...` for an OpenAI-compatible `/chat/completions` host. The
latter has configurable `WRITING_LLM_MODEL` and optional `WRITING_LLM_API_KEY` for a
self-hosted server that enforces one. Also available: `WRITING_REQUEST_TIMEOUT_SECONDS`.

There are no defaults for provider URLs; there is no free public service fallback, no paid
provider, no redirect following, and no model/credential download. Blank or unset URLs make
only their respective tier unavailable. A rejected or unreachable endpoint, timeout, or
malformed response leaves the affected tier unavailable. Quick-check still returns CPU
statistics on LanguageTool failure. A failed grade has no partial grade object.

Inference servers must support the strict JSON-schema request (`response_format` JSON
schema, plus vLLM's `guided_json`). If the server cannot enforce this, the response can be
rejected for nonconforming JSON. Do not put an arbitrary server base URL in request bodies
(SSRF control). **A live LanguageTool 6.8 instance and an actual self-hosted inference
server have not been verified here.** Docker, Supabase, databases, model downloads and
local runtime volumes are not part of this scaffold.
