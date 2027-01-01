# Fluent AI — Round 1 progress (2027-01-01, after the Antigravity handoff)

## What was built in this round (committed, tested)

### 1. Grounded AI Tutor (new surface)
- API: `apps/api/src/fluent_api/ai_tutor.py` (deterministic engine) + `tutor_routes.py` (HTTP) registered in `main.py`.
- Endpoints (all owner-authenticated, `POST /api/v1/tutor/...`):
  - `text/analyze` — tokenize with offsets, readable-sentence spans, syllable-based rare words, explainable grammar rules (`a_vs_an`, `third_person_s`, `capital_i`, `double_space`, `space_before_punctuation`) + writing stats.
  - `segment/feedback` — joins commercial-safe lesson segment, Myers/LCS word diff, phoneme-aware Vietnamese coaching (final sounds, /v/-/w/, /th/-, etc.).
  - `catalog/search` — keyword-grounded search over commercial-safe vocabulary + lessons only.
  - `dialogue/turn` — level-scaffolded Socratic prompt, explicitly `engine=scripted:socratic-v1`, `available_llm=false`.
- Web: `/vi/learn/tutor` + `/en/learn/tutor` (`apps/web/src/app/[locale]/learn/tutor/page.tsx`), Zod-validated client (`tutor-api.ts`, `tutor-schemas.ts`), nav link, vi/en i18n, styles.
- D1 Worker parity: the same four routes + helper functions inline in `deploy/cloudflare-worker/index.ts` (deterministic logic mirrored).
- Tests: `apps/api/tests/test_tutor.py` (6), `tutor-schemas.test.ts` (4), `tutor/page.test.tsx` (3).

### 2. Writing Studio works without the optional LanguageTool service
- `apps/api/src/fluent_api/gateway.py`: `/api/v1/writing/quick-check` now falls back to `local_writing_quick_check()` (core deterministic rules) when the remote writing service is unconfigured/unreachable; the response is labelled `grammar.code = "local_rules"` and never claims LanguageTool answered.
- `apps/web/.../learn/writing/page.tsx`: quick check is enabled whenever the API is configured (`hasConfiguredApi()`), deep grading stays gated on the remote LLM service.
- Updated `tests/test_gateway.py` expectations + new `learn/writing/page.test.tsx`.

## Verification evidence (this session)
- `pnpm --filter @fluent/web exec tsc --noEmit` → clean.
- `pnpm --filter @fluent/web exec vitest run` → 12 files, 42 tests passed.
- `uv run pytest tests -q` (apps/api) → 31 passed.
- `uv run ruff check` on new/changed files → clean (2 pre-existing B008 in auth.py untouched).
- `next build` (with SWC env fixed) → 35 static pages incl. `/vi/learn/tutor` and `/en/learn/tutor`.
- Live checks: GitHub Pages `/vi/learn/tutor/` → HTTP 200 (deployed from main); FastAPI Render `/readyz` → 200.

## Still not deployed / open
- **Render FastAPI** has `autoDeploy: false` in `render.yaml` and no Render API key in this environment → the new `/api/v1/tutor/*` and local writing quick-check are in `main` but not yet live on `fluent-ai-fastapi-free.onrender.com`. A manual redeploy from the Render dashboard (or an API key) is required.
- **Cloudflare Worker** is deployed manually with wrangler and no Cloudflare credentials are available here → D1 parity routes are in `main` but the live worker still returns 404 for `/api/v1/tutor/*`. Run `npx wrangler deploy` in `deploy/cloudflare-worker` to publish.
- Still open from the handoff: >357.7M-record corpus ingest, 2.185M audio hours, 390,951 curriculum units, Python ASR/forced alignment, hybrid RAG uploads, WebRTC call mode, QLoRA training (all blocked by free-tier storage/training limits as documented in `Bao-cao-tien-do-du-an-Fluent-AI.docx`).
