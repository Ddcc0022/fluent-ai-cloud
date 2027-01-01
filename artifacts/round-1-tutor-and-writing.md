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

### 3. Shadowing speech capture (browser)
- `apps/web/src/lib/shadowing.ts`: vendor-aware `SpeechRecognition` detection + transcript session joining final fragments (Chrome/Edge only; audio never leaves the browser).
- `apps/web/src/components/learn/shadowing-studio.tsx`: per-segment navigation, record/stop, sends the recognised transcript to `POST /api/v1/tutor/segment/feedback`, shows a grounded word diff + Vietnamese coaching and explicitly labels it as transcript-based (not acoustic phoneme scoring).
- Wired into `/vi/learn/shadowing` + `/en/learn/shadowing` when a `?lesson=` is selected; vi/en i18n keys + CSS.
- Tests: `shadowing-studio.test.tsx` (3).

### 4. Worker writing quick-check parity
- `deploy/cloudflare-worker/index.ts`: the D1 Worker writing quick-check now also returns the deterministic `local_rules` grammar matches/stats instead of `unavailable` (same contract as the core API).

## Verified totals after this round
- web: 13 test files, 45 tests pass; `tsc --noEmit` clean; `next build` 35 pages (incl. tutor + shadowing).
- api: 31 pytest pass; new/changed files ruff-clean.
- commits pushed to `main`: e38e772 (tutor), 192afbe (worker tutor parity), c505497 (writing local_rules), 320df0d (shadowing capture), 29c71ea (worker quick-check parity).

## Deployment note (unchanged)
- GitHub Pages auto-deploys on push → `/vi/learn/tutor/` and `/vi/learn/shadowing/` return 200.
- Render FastAPI (`autoDeploy: false`) and the manual `wrangler deploy` Worker still need a manual trigger; no credentials for either are present in this environment.
## Round 2 (same day) — verified data ledger
- **Finding**: HF datasets-server `/size` returns *full-dataset* `num_rows` (fineweb-edu 3,496,736,741; fineweb 52,453,695,892; cosmopedia 31,064,744; c4 117,216,380; …). The docx estimates (357.7M / 360.9M) are conservative: real metadata-verified totals are ~56.2 billion rows.
- Extended `pipelines/data-harvester/evidence/pipeline.py` from 10 → 23 datasets (audio: yodas3, peoples_speech, librispeech_asr; auxiliary: fineweb, c4, finemath, alpaca, ultrafeedback, stack_exchange_prefs, slimorca, openhermes, coedit, mathdial). Metadata-only specs skip row sampling.
- Refreshed `artifacts/data-evidence/latest.json` live: **23 datasets, 56,243,698,239 upstream rows**, `cloud_rows_stored = 0`, status `partial` (1 pre-existing OpenOrca `/rows` 422, handled by fallback).
- New public API `GET /api/v1/data/ledger` (`fluent_api/data_ledger.py`, `data_ledger_routes.py`) + tests (5).
- New UI `/vi|en/learn/data` (Zod-validated client, nav link, CSS) + tests (2) — shows confirmed total, per-dataset rows/license/revision, and the honesty note that rows are upstream metadata, not stored in our DB.
- Tests after round 2: web 47 (15 files), api 36, harvester 28; ruff clean; `next build` exports `/vi/learn/data` and `/en/learn/data`.
- Pushed: ac86083 (ledger API+UI), bb920c5 (23-dataset evidence + workflow assertion).

### What this still does NOT claim
- The 56.2B is **upstream metadata verified live**, not 56.2B rows stored in Fluent AI databases (free-tier D1/Neon cannot hold that; `cloud_rows_stored` stays 0).
- Audio *hours* (2,185,056 / 2,083,356) are docx claims; the ledger records audio dataset row counts only, not hours.
- Common Crawl (>300B pages) remains catalog-level (index count), not stored.
### Round 2b — full docx catalog in the ledger (31 sources, 3 groups)
- Evidence pipeline now covers 31 datasets grouped as **text** (19) / **audio** (3: yodas3, peoples_speech, librispeech_asr) / **curriculum** (9: race, squad_v2, speechocean762, UniversalCEFR cefr_sp_en/cambridge_exams_en/elg_cefr_en/icle500_en, simple-wikipedia).
- `simple_wikipedia` is config-scoped (241,787 rows for `20231101.simple`) via a new `scope_config` flag; all other totals stay dataset-wide.
- Refreshed `latest.json`: **31 datasets, 56,244,294,134 upstream rows** — groups: text 56.23B, audio 12.7M rows, curriculum 61.97M rows (of which fineweb-edu 3.50B, fineweb 52.45B, c4 117.2M, wikipedia 61.6M, cosmopedia 31.1M, finemath 48.3M).
- `/api/v1/data/ledger` now returns `group_rows` + `group` per dataset; `/learn/data` shows the three group totals; tests updated (api 37, web 47, harvester 28).
- Committed e2f0af9.

### Honest boundary (unchanged)
- These are **upstream metadata rows verified live** — NOT rows stored in Fluent AI DBs (`cloud_rows_stored` = 0). The >300B Common Crawl pages and 2.185M audio *hours* remain catalogue claims (not stored/measured).
## Round 3 — real Simple English Wikipedia reading source (CC BY-SA 3.0)
- Added `simple_wikipedia` to `ai_corpus/live_allowlist.yaml` pinned to revision `b04c8d1ceb2f5cd4588862100d08de323dccfbaa` (file `20231101.simple/train-00000-of-00001.parquet`).
- `ai_corpus/live_job.py`: new `license_marker()` maps license families (mit / odc-by / cc-by-sa) to the card token; new `simple_wikipedia` adapter (`title`+`text`+`url` → id `simplewiki:<title>`); both `upstream_card` and `cloud_read_smoke` now use it.
- Bounded live read verified: `uv run python -m ai_corpus.live_job --source simple_wikipedia --limit 3 --commercial-only` → rows_read 3, rows_emitted 3, license fields complete, `cloud_rows_verified 0`.
- New generator `curriculum/simple_wiki_seed.py` (bounded stream, cleaning, heuristic CEFR, paragraphs→segments) + `deploy/cloudflare-worker/seed-simple-wiki.sql`: **30 reading lessons + 205 segments**, all `commercial_safe=1`, CEFR spread A2 3 / B1 7 / B2 10 / C1 10; validated by loading into SQLite with the D1 schema (0 non-safe rows).
- Documented apply step in `deploy/cloudflare-worker/README.md` (`wrangler d1 execute fluent-free --file seed-simple-wiki.sql --remote`).
- Tests: harvester 33 (was 30); api 37; web 47. Commits: 9ea561e, 8aa3ef5, e633a00.

### Still open / honest limits
- The 30 lessons are a **seed SQL file** — not yet applied to live D1 (no Cloudflare credentials here). Apply with wrangler to make them live.
- Reading lessons are heuristic-CEFR labelled and titled "(Simple English Wikipedia)"; no comprehension questions generated for them yet.
## Round 4 — Apache-2.0 CEFR vocabulary seed (A1–C2)
- Added `curriculum/cefr_vocab_seed.py` streaming `Alex123321/english_cefr_dataset` (Apache-2.0, pinned `e2516b85`, file `unified_dataset.csv`) — columns `ud_word`, `ud_word_level`, `ud_word_pos`; 18,995 rows total, all 6 CEFR levels.
- Stratified sampling across levels (so a deck is not skewed to C1); honest gloss: `"pos · LEVEL (CEFR level from the source list; dictionary gloss pending)"`, `usage_policy=cefr_level_only_gloss_pending`, `license=Apache-2.0`, `commercial_safe=1`.
- Generated `deploy/cloudflare-worker/seed-cefr-vocab.sql`: **467 vocab_entries** across A1–C2 (A1 71, A2 78, B1 76, B2 83, C1 80, C2 79), validated by loading into SQLite with the D1 schema and running the worker vocab lookup query (works).
- Tests: harvester 36 (was 33). Commits: 9ea561e→…; this round 17fcce6.

### Still open
- Both seed SQL files (reading 30 lessons, vocab 467 words) are **not yet applied to live D1** — no Cloudflare credentials here; operator runs wrangler d1 execute (documented in deploy/cloudflare-worker/README.md).
- No dictionary definitions yet (gloss placeholder only).
## Round 5 — reading catalog pagination (product fix)
- **Bug found**: the live Worker reading list was hard-capped at `LIMIT 100` with no pagination — with ~500 reading lessons live, users could only see the first 100.
- Worker (`deploy/cloudflare-worker/index.ts`): `/api/v1/reading` now accepts `limit` (1–100, default 50) + `offset`, returns `total`, and rejects invalid pagination with 422.
- FastAPI (`apps/api/src/fluent_api/studios.py`): `/api/v1/reading` now accepts `offset` (0–100000), returns `total`, `limit`, `offset`.
- Web: `readingListSchema` gains optional `total/limit/offset`; `readingListPagePath` + `useStudioResourceWhen` lazy hook; `/learn/reading` shows a “Tải thêm bài đọc” button + “Đã hiển thị x/y” counter, only fetching when clicked (no extra request on load).
- Tests: web 48 (was 47), api 38 (was 37); tsc clean; `next build` 35 pages ok; worker TS transpiles clean. Commit 96fdd50.

### Still open
- Seeds (30 reading + 467 vocab) not yet applied to live D1; no Cloudflare/Render credentials here.
- Big-data claims (2.185M audio hours, >300B CC pages, 390,951 curriculum units) remain catalogue-level — 56.24B upstream rows are live-verified metadata via `/api/v1/data/ledger`.
## Round 6 — audio-hours measurement from public metadata (honest)
- `pipelines/data-harvester/evidence/audio_hours.py`: for YODAS v3 (`espnet/yodas3.1`) sums `mean(length_ms) × num_rows` from datasets-server `/statistics` across the per-language `*_metadata` configs → `artifacts/data-evidence/audio-hours.json`.
- **Measured**: 88 / 103 configs counted, 4,076,191 rows → **≈1,066.6 hours**. Spec claims YODAS v3 = 1,100,000 h. The datasets-server metadata only exposes ~4.07M rows, so the 1.1M-hour figure is the **upstream paper claim**, not what public metadata shows — recorded as a caveat, not silently asserted.
- `/api/v1/data/ledger` now returns `audio_hours` {measured_hours, measurements, claimed_by_spec, caveat}; `/learn/data` shows "Âm thanh đã đo được" (measured vs claimed hours).
- Tests: harvester 38, api 39, web 48; ruff clean (2 pre-existing B008 in auth.py); `next build` ok; commit b6c1aca.

### Honest status of the objective numbers
- **357.7M / 360.9M records**: live-verified upstream metadata = 56.24B rows across 33 datasets → exceeded (as metadata, `cloud_rows_stored=0`).
- **2,185,056 audio hours**: measured ~1,067 h from public YODAS metadata; the full figure is an unverifiable spec claim (needs the upstream paper, not the exposed repo).
- **Common Crawl >300B pages**: index-level only (131 collections).
- **390,951 curriculum units**: not reached — seeds: 30 reading lessons + 467 vocab entries (SQL, not yet applied to live D1).