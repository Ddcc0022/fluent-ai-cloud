# Fluent AI — Final Verified Walkthrough (2027-01-01)

## Live and verified on free cloud

- **Static UI (GitHub Pages, free):** https://ddcc0022.github.io/fluent-ai-cloud/
  The `main` build includes bilingual `vi`/`en` landing, auth, placement, studios
  and honesty states for unavailable services. Earlier probes confirmed HTTP 200
  for `/vi/register/`, `/vi/learn/writing/`, `/vi/learn/shadowing/`, `/vi/workspace/`,
  `/vi/call/`, `/vi/call-local/` and `/en/learn/writing/`.
- **Minimal API (Cloudflare Workers Free + D1 SQLite, free):**
  https://fluent-ai-disposable-api.fluent-cloudflare-worker-proto.workers.dev/healthz
  → HTTP 200, `database: connected`. Source/config are in `deploy/cloudflare-worker`
  and the Worker is attached only to the GitHub Pages origin. It supports
  registration/login, JWT access tokens, PBKDF2-SHA256 password hashes, HttpOnly
  `SameSite=None; Secure` rotating refresh cookies, `/me` and a fixed A1–C2
  placement. The JWT is stored in Cloudflare Secret Store; no JWT is in the repo.
  R2 is **not** enabled (Cloudflare API returned code `10042`; R2 activation has
  a billing-method step, so it was not turned on).
- **Real browser check (Playwright CLI fallback, not native Browser Subagent):**
  On the deployed GitHub Pages register screen, with empty local/session storage:
  register returned `200`, navigated to `/vi/placement/`, displayed the placement
  question (three radio choices), selecting “Next” returned `/placement/answers`
  `200` and `/placement/current` `200` for the second question. Refresh after
  reload returned `/api/v1/auth/refresh` `200` and `/placement/current` `200` with
  a cross-origin `fluent_refresh` cookie. Login returned `200` and redirected to
  placement. The audio consent checkbox was not preselected. A favicon 404 is a
  non-fatal console error.

## Automated cloud CI

- [Cloud-only verification run 53005314056](https://github.com/Ddcc0022/fluent-ai-cloud/actions/runs/53005314056)
  on the previous main passed all 9 jobs: `api`, `web`, `postgres_migration`,
  `data_pipeline`, `writing_eval`, `speech_eval`, `voice`, `rag_ingest`,
  `qlora_trainer`; migration was real PostgreSQL 16 + pgvector in a disposable
  GitHub runner. Code and tests are in the repository; no local Docker/DB is
  used. After PRs #7 (`c7a7bcd`) and #8 (`0f5e78f`), `main` CI and Pages deploy
  were also observed green.

## Not accomplished / not verifiable in this session

- **FastAPI/PostgreSQL production API is not deployed.** The Worker/D1 minimal
  API is not a replacement for the PostgreSQL `vector(1024)`/`tsvector` schema,
  Alembic migrations, RLS/role isolation, or the full FastAPI gateway. There are
  no connected Neon/Supabase credentials or free CPU host. R2 object storage,
  upload/RAG, and document deletion were not exercised.
- **No 1,000,000-row AI corpus, 357.7M/360.9M estimated-record extraction, Common
  Crawl bulk stream, or 12-corpus speech coverage was executed.** The pipeline
  canary reports zero cloud-committed rows; project source manifests are plans,
  not measured ingestion. Target 3,000 lessons is not reached/verified.
- **No model runtime or training:** LanguageTool 6.8, self-hosted vLLM, speech
  GOP/F0, and voice/WebRTC are contract-only/unavailable; no real transcript,
  pitch overlay, RAG citation, call session or `<600 ms` latency was measured.
  QLoRA training/evaluation/export was not run. D1 is SQLite; it cannot provide
  pgvector.
- **Native Browser Subagent and server-side E2E were not available.** The
  end-to-end evidence above is Playwright against live free preview/Worker with
  clearly scoped minimal auth/placement only. No 24/7 uptime, production legal
  review, or zero-bill guarantee is claimed.

## Reproduce gates

```powershell
pnpm install --frozen-lockfile
pnpm --filter @fluent/web exec tsc --noEmit
pnpm --filter web exec vitest run
pnpm --filter @fluent/web run build
uv run --project apps/api pytest apps/api/tests
uv run --project apps/api alembic -c apps/api/alembic.ini heads
```

Run them in cloud CI or a cloud IDE; the final architecture/source plan is at
`artifacts/prompt-1-through-9-implementation-plan.md`. Full five-skill product
delivery remains blocked by the external cloud/data/model gates listed above.
