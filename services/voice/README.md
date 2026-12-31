# Fluent Voice — isolated Prompt 8 contract

This directory is a mergeable **contract scaffold**, not a deployed call engine. It models
browser routing, authorized top-three RAG input, self-hosted provider capabilities, and the
Pipecat pipeline plan. There are no model weights, audio recordings, databases, paid SDKs,
shared Modal endpoints, or model downloads in this package.

## Routes and state

- `GET /health` reports whether every stage has an explicitly enabled self-hosted provider.
- `POST /v1/route` returns cloud WebRTC by default and an explicit browser-speech fallback
  when it is offline or a capability snapshot says required free GPU stages are unavailable.
  Only both opt-in switches on an eligible device return the optional local branch.
- `POST /v1/rag/search` takes verified user identity from server middleware, checks
  user-document ownership, requires the source to return the same scope, and returns at
  most three sorted plain-text/citation records. Transcripts, documents, and queries are
  memory-only for this adaptor. No body `user_id` is accepted at the contract boundary.
- `POST /v1/call/plans` uses a configured allowlist to compose SmallWebRTC/LiveKit stages.
  Any missing provider yields `state=unavailable`, not a fabricated working call. Plans
  include the Pipecat barge-in hook, a 60-second scale-down ceiling, and stage timing spans.

The API scaffold's `X-User-Id` dependency is a test seam for a trusted gateway, **not**
authentication. Production must replace it with the application's verified session/JWT
dependency, enforce origin policy, and only then bind the service. The RAG source must
already filter `commercial_safe=true` and permitted owner/license records; this service
alone is not the source of authorization. No raw LLM text is rendered as HTML.

## Runtime and evidence gaps

The package runs unit tests with in-memory fakes. A real self-hosted Modal Starter/Space
deployment, Pipecat and model runtimes, SmallWebRTC with Cloudflare Calls TURN, LiveKit,
consent/retention storage, and OpenTelemetry exporters are external integration work. Keep
those paths unavailable until the account has a confirmed free quota and lawful model
build. The <600 ms answer-to-answer goal, real barge-in cancellation, GPU cold-start,
provider throughput, and p50/p95 over 20 turns have **not been measured**. The measured
latency test is required before calling any branch production-ready. Mobile/network
routing and optional WebGPU cache cleanup belong to the web route owner.

## Verify

From the repository root, in cloud CI or an ephemeral cloud environment:

```powershell
uv run --project services/voice pytest services/voice/tests -q
uv run --project services/voice ruff check services/voice/src services/voice/tests
```
