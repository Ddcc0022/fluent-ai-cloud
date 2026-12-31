# Speech evaluation service (Prompt 5)

Stateless FastAPI/Pydantic v2 boundary for lesson alignment and shadowing feedback. It owns no
auth, database, object storage, quota enforcement, lesson metadata, audio fetch, UI, or
deployment credentials. The consuming API authenticates its caller, applies upload and consent
policies, retrieves a commercial-safe stored reference, and persists validated results.

> **Implementation status:** the upload contract, numeric helpers, adapter interfaces and
> unavailable responses are implemented. A production ASR/forced aligner, Wav2Vec2 GOP/PLLR
> worker, Praat/Parselmouth worker, and learner calibration are **not connected or verified**.
> Scores and penalties below are formula tests with synthetic numbers, *not accuracy evidence.*
> No app endpoint or UI is wired by this package.

## API contract (`2026-12-31`)

- `POST /v1/align/lesson` accepts one of two content types:
  - `application/json` (`AlignLessonRequest`). This path has no in-memory audio when called by
    itself, so it intentionally returns **503** `external_audio_download_blocked` after request
    validation; the host must upload bytes instead of relying on a URL or asset path.
  - `multipart/form-data`: fields `lesson_id`, `segment_id`, `reference_text`,
    `reference_audio_asset` and `audio`. The asset field is identifier metadata only. It is
    **never resolved, downloaded or persisted**. Its upload form is also at
    `/v1/align/lesson/upload`. A reference host must separately associate the bytes with the
    asset when serving this operation; this service has no database or object-store client.
- `POST /v1/evaluate/shadowing` is **multipart/form-data**: `segment_id`, `reference_text`,
  one `audio` file, optional `duration_s`. The host injects a `ReferenceStore` before calling.
  A reference must already have aligned words and reference F0. This request does not accept
  the text of an ASR hypothesis as a substitute for phoneme scoring.
- `GET /healthz` reports capability state in the `CapabilitiesResponse` schema, never an
  unverified claim of model accuracy. Both unavailable deep endpoints use HTTP **503** with
  the full validated response schema, a machine-readable `ServiceError`, and a
  `ProviderStatus`. An unavailable response has no fake scores or zero-filled pitch array.
- API errors have stable safe codes (`invalid_request`, `invalid_audio_type`, `empty_audio`,
  `audio_too_large`, `invalid_audio_container`, `invalid_audio_duration`), a local message and
  `request_id`; an incoming `X-Request-ID` or a generated one is reflected in the response
  header. Never put credentials, raw audio or request text in upstream errors or logs.
- The schemas are in [`src/speech_eval/schemas.py`](src/speech_eval/schemas.py) and OpenAPI is
  generated at `/openapi.json`. The synthetic, importable `SCORING_EXAMPLE` is in
  [`src/speech_eval/examples.py`](src/speech_eval/examples.py); it explicitly has
  `calibration_verified: false` and is not a recorded learner result.

### Audio preconditions and upload limits

The endpoint accepts `audio/webm`, `audio/wav`, `audio/x-wav` and `audio/wave` (aliases
map to the container; unknown MIMEs are **415**). The WebM magic must be EBML. WAV magic must
be `RIFF` or `RF64`; a PCM format chunk is parsed for duration, accepted up to **30 seconds**
and from **0.05 seconds**. The name and extension of an uploaded file are ignored. Each
request reads at most **10 MiB + 1 byte** into memory, returning **413** above **10 MiB**
without persisting a temporary file. Bytes are dropped after the request.

The upload check is **not** proof that audio decodes or is speech. The approved cloud adapter's
`AudioProcessor` must return an in-memory `DecodedAudio` with **16 kHz, one channel, signed
linear PCM16** and a matching byte count. Model integrations must validate the decoder output;
the service does not run `ffmpeg`, torchaudio, a browser recorder, or a resampler here. This
service must never download audio or models itself. Model weights, caches and recordings stay
out of the request, out of the repository, and off the learner/developer disk.

## Raw fields and score formulas

- `WordAssessment` contains ordered IPA phonemes with individual start/end seconds,
  `gop_pllr` and 0–100 score. Words repeat the mean word GOP/PLLR and their mean phoneme score.
  `min_max_normalize_voiced` for optional F0 is in `metrics.py`.
- `gop_to_score(gop_pllr, threshold=0, temperature=2)` maps an **acoustic-model-provided** GOP /
  PLLR using a clipped sigmoid into `[5, 98]`. The threshold/temperature are a declared formula,
  **not calibrated to Speechocean762 or Vietnamese learners**. No text-ASR score is accepted
  under this field name.
- A concrete worker's adapter contract is `decoded PCM16 -> aligner word intervals ->
  scorer.per_word GOP/PLLR and phoneme intervals/F0/intensity`. The aligner must preserve the
  reference word sequence exactly. No adapter is bundled. If any part is missing, failing a
  probe, or producing malformed output, the answer is explicit unavailable/503.
- `dtw_path` uses monotone steps and a configurable band. It computes local Euclidean cost;
  `None` marks unvoiced pitch and does not receive a fabricated pitch or duration bonus.
  The schema carries one reference F0 point per aligned word, whereas `student_f0_hz` can
  hold a frame-level track. A production integration must pass voiced-only value tracks
  (no fabricated pitch), not acoustically uncalibrated frame pitch inferred from word samples.
- `Scores` has the four returned components in addition to `overall`:
  - **Accuracy** = mean word score.
  - **Completeness** = percentage of words with score at least 40.
  - **Fluency** = `100*exp(-2*|ln(student WPM/reference WPM)|)`, then a penalty of 2 per excess
    second relative to reference word timing, clamped to 0–100. `wpm = words*60/duration`.
  - **Stress/intonation contribution** = `0.7*intonation + 0.3*accuracy`; intonation =
    `0.85*pitch_similarity + 0.15*intensity_similarity`. Pitch similarity is based on a log-Hz
    DTW cost; intensity is normalized by each track's mean.
  - **Overall** = `0.4*accuracy + 0.25*fluency + 0.2*completeness + 0.15*stress`.
- The synthetic pitch overlay is `PitchTrack`: student F0 is retained, reference/student F0 and
  DTW indices are exposed as `points`. These arrays are for a Canvas/SVG overlay in the app.
  No UI code is owned here. Every score maps to the declared Vietnamese static coaching
  templates in `adapters.explanations_for_failed_words`; it never emits HTML or raw LLM HTML.
- The current availability response is truthful but **does not implement the "free client"
  grading path**. A bounded optional browser extract could be a separate caller-side feature;
  this service neither pretends that it is GOP/PLLR nor executes/downloads a large model
  client-side. `free_client_fallback` is unavailable in health. An embedding app can show an
  explicit unavailable state and let the user re-record locally. It must not claim accuracy
  or keep audio by default.

## Adapter and deployment boundary

### Consuming API integration hooks

1. Authenticate the learner and verify existing audio-collection consent before accepting an
   upload. By default this service stores no recording and starts no collection. The
   application enforces the consent record and a temporary artifact TTL; this service must not
   be exposed as an unauthenticated public endpoint. Never pass session/cookies or user
   attributes to a model worker; an adapter only gets the validated audio, text, aligned words
   and prealigned reference data needed for that one call.
2. Resolve the lesson and `segment_id` through the commercial-safe, public-catalog scope.
   Enforce `commercial_safe=true` and reject `research_only` references before populating
   `EvaluationAdapters.references`. The service has no catalog query and treats stored words,
   timing, and F0 as trusted input after the app-facing validation contract passes.
3. For `/v1/align/lesson`, the batch host must upload the reference file bytes through the
   multipart route (`reference_audio_asset` remains metadata). After status `aligned`, persist
   the commercial-safe word grid and reference F0 in the app's versioned record; do not
   auto-publish an unapproved research source. The service cannot write a DB and no persistent
   alignment hook is bundled in this release.
4. For `/v1/evaluate/shadowing`, the consuming API first looks up the stored segment by
   authenticated lesson scope, then injects a read-only `ReferenceStore`. Persist only the
   app-approved subset of the scored JSON (attempt version, aggregate and per-word scores,
   provider/contract metadata) and honor short TTL/audio deletion rules. Optional recordings
   remain in the host's private cloud object store with signed access; no local copy is kept.
   An app should use failures to show the explicit "chưa có mẫu chấm sâu" state, not turn an
   unavailable response into a score. See [`schemas.py`](src/speech_eval/schemas.py),
   [`app.py`](src/speech_eval/app.py), and the response `contract_version` for the boundary.

`EvaluationAdapters` in [`src/speech_eval/adapters.py`](src/speech_eval/adapters.py) contains the
injectable protocols; [`evaluation.py`](src/speech_eval/evaluation.py) composes them with the
pure metrics. An approved **cloud** worker can provide them without putting weights or an
audio buffer in the repo/disk. `ReferenceStore` must be read-only for this operation, scoped to
a verified commercial-safe lesson segment supplied by the host. `SPEECH_EVAL_REQUESTED_MODEL`
is descriptive metadata only, not a selector for a remote provider. No provider endpoint,
paid API, public model download, credential, DB, Docker service, or `trust_remote_code` is part
of this service. Production status must distinguish a real self-hosted/free cloud runtime
from this tested contract. No Modal shared endpoint may be used; any separate Modal worker
must be approved for the free credits and use `scaledown_window=60` below the budget cap.

**Remaining model/deployment blockers:** no approved cloud account or worker artifact is
available here; no Wav2Vec2/GOP weights or teacher-forced phoneme posteriors are available; no
Praat/Parselmouth adapter (ideally cloud worker or remote-compatible microservice) is bundled;
no `/v1/align/lesson` persistence hook or authenticated consuming API integration exists yet;
frame-level voiced reference F0 segmentation and true zero framewise posteriors are not
model-backed; no 10 real Speechocean762 correlations (CC BY 4.0, Chinese-native speakers — not
Vietnamese calibration) or browser pitch-overlay verification has been run. Boundary accuracy,
latency, free GPU/RAM capacity and production uptime are **not promised**. See the coordinator
for the external host, model/weight license review, calibrated dataset job and app integration.

## Verification

```powershell
uv run --project services/speech-eval pytest services/speech-eval/tests
uv run --project services/speech-eval ruff check services/speech-eval
```

Tests are unit/contract tests with a muted synthetic PCM WAV fixture and function stubs. They
do not claim to prove decoding of codec streams (including arbitrary WebM), real speech, a
real aligner, a GPU worker, audio capture, expert-score correlation, API auth or deployment.
