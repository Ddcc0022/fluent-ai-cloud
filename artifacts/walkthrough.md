# Prompt 1 — Walkthrough (cloud-only initial implementation)

## Changes made

- Added the three flat Antigravity glob rules under `.agents/rules/` with valid
  `trigger: glob` frontmatter and the requested literal globs. Added two concise
  skills under `.agents/skills/`; no `.agents/workflows/` directory.
- Added a cloud-only monorepo: Next.js App Router with TypeScript strict and Zod,
  bilingual `vi`/`en` dictionaries, register/login screens, a fixed A1–C2 demo
  placement flow, an in-memory access token client and HttpOnly refresh-cookie
  usage. Added the cloud-only status banner and scoped COOP/COEP headers for a
  future `/call-local` route (no such route is implemented yet).
- Added FastAPI/Pydantic v2/SQLAlchemy 2.0 async API with health, register/login,
  refresh-cookie issuance, logout, `/me`, and placement endpoints. Signed-in users
  are checked against PostgreSQL-backed request sessions. Refresh rotation/reuse
  and per-user or research-role isolation are not fully exercised in the cloud test.
- Added SQLAlchemy models and an Alembic revision for `users`, `lessons`,
  `lesson_segments`, `vocab_entries`, `user_srs_cards`, `user_documents`,
  `document_chunks`, `learning_attempts`, `vietnamese_pronunciation_samples`
  and `cloud_quota_guard`. The PostgreSQL migration includes `vector(1024)`,
  `tsvector` GIN, HNSW, and separate `research_only` schema. A completed database
  migration, role/RLS proof and vector query have **not** yet run on cloud PostgreSQL.
- Added `.env.cloud-free.example`, `.devcontainer/devcontainer.json` and GitHub
  Actions workflow. No local Docker, DB, MinIO, service or model weight download
  was started. No credentials, cloud project or R2 lifecycle rule was provisioned.
- The implementation is on the private GitHub branch `codex/prompt-1-cloud`, not
  merged into `main`. Cloud deploy is intentionally not activated.

## Automated verification (GitHub Actions)

Final run: https://github.com/Ddcc0022/fluent-ai-cloud/actions/runs/52961749121
(commit `335b831`). Both jobs passed:

- API: `uv run pytest tests` passed. It covers health, connection retry logic,
  A1–C2 question-bank coverage, and a register → login → `/me` flow issued refresh
  cookies using an in-memory SQLite unit fake. Then `uv run alembic heads` passed.
- Web: `tsc --noEmit`, Vitest and `next build` passed. Vitest checks dictionary
  key parity and Zod validation in the current small test set.

The test DB for API unit checks is temporary/in-memory in the GitHub runner. SQLite
does not validate the PostgreSQL `vector(1024)`/`tsvector` path. CI did not connect
to a managed PostgreSQL, run a migration, verify R2 prefixes or rule lifecycle,
or exercise Supabase/Modal/FastAPI hosting. Those deployment checks remain open.

## Browser verification

**Not run.** No live deployed web/API URL or managed test-database credentials
were available to this session, and there is no callable Browser Subagent for
this deployment. The Codespace was opened by the user, but the current GitHub auth
lacked the `codespace` OAuth scope for remote control. Therefore there are no
screenshots and no claim that real register/login, refresh after reload, bilingual
UI or placement has been browser-verified. Playwright on the developer machine
was not used as a substitute for Browser Subagent or as a local backend.

## Open items before calling Prompt 1 fully delivered

1. Confirm the user should provision free-tier accounts/credentials in the cloud
   secret store (Neon/Supabase, R2, optional hosting). Verify account plan and
   quotas first: no upgrade or billable hosting; stop if fast Free CPU hosting
   is unavailable.
2. Run Alembic against a dedicated cloud PostgreSQL test database and inspect
   database extension availability, constraints, isolation, vector index, and
   migration rollback. Only after validation, apply to the intended cloud DB.
3. Add end-to-end privacy export/delete, consent history/revocation, refresh
   rotation/reuse and database quota guard tests; implement the settings UI.
4. Deploy a confirmed-free preview, then run Browser Subagent on `/vi` and `/en`
   for the register/login/reload/placement flow with desktop/mobile screenshots
   and console/network review. Update this walkthrough with links and evidence.

## Cloud-only limits

The code and CI use temporary GitHub runner disk and a source workspace, not a
database/service on the user's machine. A hosted app is not running yet. Free
credits/caps are not unlimited, and no guarantee of a perpetual zero bill exists
without checking account usage and the actual changes to provider pricing.
