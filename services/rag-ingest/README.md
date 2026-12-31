# `rag-ingest` contract scaffold

Standalone FastAPI + Pydantic v2 boundary for the **Prompt 7** ingestion/retrieval design and the
**Prompt 6** writing integration seams. It is not a live ingestion pipeline. No file is uploaded, no
database or model is loaded, and no bucket key or service token is configured here.

## Local contract tests

The tests run in memory from synthetic strings and fake adapters. They do not exercise PostgreSQL,
Cloudflare R2, Docling, LanguageTool, an embedding/reranker model, or a cloud provider. Using only
the existing Python environment on the development host:

```powershell
uv run --project services/rag-ingest --group dev pytest services/rag-ingest/tests -q
uv run --project services/rag-ingest --group dev ruff check services/rag-ingest
```

The package has its own `src/rag_ingest` boundary. The `/readyz` endpoint says `unconfigured` until
a host injects a real retrieval adapter. Authenticated routes use an injected async auth adapter,
which must derive `user_id` and `tenant_id` from the validated token; they never take these IDs from
the JSON body.

## Boundaries

| Area | Implemented contract | Explicitly left to cloud wiring |
|---|---|---|
| Safe upload intent | `POST /v1/uploads/presign` validates an allowlist, matches extension to MIME, caps the request at 25 MiB, and reserves capacity before signing. | Generate a short-lived **PUT-only** signed URL server-side; validate streamed/total bytes before accepting; never distribute a GET URL or credential. `PresignPort` intentionally does not return the URL. |
| Private R2 metadata | `private-user-documents` bucket; tenant/user-scoped key; required `Content-Type`; 24 h object lifecycle; 15 min presign an upload; 9.0 GB conservative cap below 9.5 GB. | R2 bucket policy, CORS, exact size race guard, TTL cleanup job and async retry. R2 signing URL must be placed in the private upload response by the host without exposing read access. |
| Bytes and parser | `validate_upload_bytes` checks a bounded header; signature constants and Office OOXML prefix/MIME mapping. | Validate a full stream, Office ZIP members and decompression/size ratios, then wire IBM Docling (no Marker-PDF default). No parser weights or package are bundled. |
| Markdown chunking | Pure Markdown parser maps heading path and page markers to `ChunkDraft`; assembly rejects budgets other than 512/64, retains overlap only inside one section, and rejects unclosed fences. | Supply an exact pinned BGE-M3 token counter, count headings inside the chunk too, deduplicate by content hash, and commit chunk records. The built-in ratio counter is a conservative estimate, not a tokenizer claim. |
| Hybrid retrieval | `HybridRetriever` builds scoped `RetrievalQuery` from server identity, accepts vector/text candidate lists, guards license/visibility/namespace/owner, does weighted RRF (`k=60`), caps to 20, optionally reranks, and returns only cited chunks. `HybridRetrievalAdapter` is the adapter seam. The unconfigured endpoint returns 503. | Implement pgvector HNSW + tsvector GIN SQL with the filters **before** nearest-neighbour cutoff, 1024-d BGE-M3 remote/self-hosted embeddings, then BGE reranker. `RerankedHit` exposes a semantic rank rather than mislabeling arbitrary reranker scores as RRF. |
| Grounding/dedup | Responses only contain stored chunk content and separate document/chunk/page/heading citation metadata; no fetched HTML. Cross-owner candidates are rejected twice: SQL-side and in the pure policy layer. | The actual SQL adapter and a PostgreSQL integration check are still needed to prove the policy holds at scale. The fake cannot establish PostgreSQL extension/index/privacy behavior. |
| Cleanup/delete | `ingest_markdown_in_memory` always calls the injected cleanup port, including embedding/schema failures; cleanup failure becomes `IngestionFailure` for retry. | Durable background retry/progress job, export/delete of original + derivatives + chunks, and transient cloud file lifecycle. No files are staged here. |
| Error envelope | `{"error": {"code", "message", "request_id", "details"?}}` with `X-Request-ID`, `Cache-Control: no-store`; validation/backend/storage failures map to stable codes without raw body/token echo. | Host logging/redaction, metrics, route-level quotas and queue status SSE. |

## Retrieval contract

`GET /readyz` reports health for this isolated surface, not availability of a storage or model
provider. `POST /v1/rag/query` takes only `query`, `scope` (`lesson_only`, `user_docs`,
`global_knowledge`) and `top_k` (1–5). Owner and allowed tier come from the host auth adapter.
Tenant filtering applies to `user_docs`; public `global_knowledge` defaults to `commercial_safe`, and
`research_non_commercial` requires both an explicit host opt-in and the isolated `research_only`
namespace. The adapter must still apply these tuples in SQL; Python rechecking is defense in depth.

`vector_candidates` receives a 1024-value query vector and `RetrievalQuery.vector_arguments()` for a
bounded SQL query. The adapter must filter with `owner_id = :user_id`, `tenant_id = :tenant_id`,
scope and license before returning top candidates; `text_candidates` must use equivalent filters.
The dense SQL needs `vector(1024)`, HNSW/cosine or operator consistent with cosine similarity, and
`tsvector`/GIN with equivalent lexical scoring; **unit fakes do not verify PostgreSQL behavior**.
The API contract uses a maximum of 20 fused candidates and returns at most five. The v1 `/rag/query`
route does not yet receive an optional document ID, even though `HybridRetriever.search` has a
server-side `user_document_id` guard for a future call-mode adapter.

## Prompt 6 writing seams

`src/rag_ingest/writing.py` defines request/response models and guards, not live callers. The fast
consumer should wire **LanguageTool 6.8** at `POST {languageTool}/v2/check` with `language=en-US`
or `en-GB`, form-encoded text (not query-string text), a bounded request / timeout, and deduplication
for rapid typing. It reads `matches[]` as `offset`, `length`, `message`, optional `replacements[]`
and `rule.id/category.id`; suggestions map to a short exact editor range. The request is capped at
8,000 characters.

A self-hosted Spaces endpoint is preferred. If it is sleeping or times out, the fallback implementation
will need server-side public endpoint configuration, a >=3.5 s debounce **and** a cache/dedup guard.
The current schema exposes provider/degraded fields, but neither client nor fallback network calls are
built in this assignment. Do not expose a bearer token or endpoint secret in the browser.

For **deep-grade**, the contract requires `POST {deepGradeBase}/v1/chat/completions` on a confirmed
free, self-hosted OpenAI-compatible model server (`Qwen3-14B`, `Gemma 4 26B A4B` or
`Qwen3.6-35B-A3B` registry, approved only after license/runtime checks), with Modal
`scaledown_window=60`, a <$28/month kill-switch, no shared endpoint, no auto-upgrade and no paid
fallback. The provider registration contract, JSON schema strict/additionalProperties=false and
request context are in `DEEP_GRADE_REGISTRATION_CONTRACT` and `DEEP_GRADE_JSON_CONTRACT`; the custom
adapter will send the system prompt and user essay there, bound the token/time budget, then use
`map_deep_grade` to reject extras, invalid half-band scores, offsets that do not quote the request,
and raw HTML. The response contains only typed prose; render with React text, never untrusted HTML.
`DEEP_GRADE_NO_CHECKED_PROVIDER == "unconfigured"` means **do not activate the route** until a real
free provider is confirmed; this assignment does not claim a self-hosted model is available.

## Important gaps before product activation

- No live auth adapter, R2 account/bucket, SQL/pgvector driver, async job store, disposable
  PostgreSQL integration job, export/delete endpoints, or provider health probe.
- **The upload body** is contract-only. The file must still be independently checked when streamed; HTTP
  metadata and signature headers are never proof of the complete body or safe Office ZIP contents.
- The Markdown counter supplied here is an estimate; production must bind the pinned bilingual
  BGE-M3 tokenizer and include structural heading overhead when asserting the 512-token ceiling.
  `hybrid_search` reranking is modeled but no live embedding/rerank model is installed.
- Docling/PDF/DOCX/PPTX/XLSX/image/audio parsing, OCR, ASR, cloud audio staging, graceful retries,
  mocked success/failure with real cloud transport, and retention are not implemented yet. The
  service does not claim Prompt 6/7 live completion.
- A complete hybrid query is not transitive to the public API until the host supplies
  `Retrieval`; exposing `/rag/query` without a database is intentionally a 503.
