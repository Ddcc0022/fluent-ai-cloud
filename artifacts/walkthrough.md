# Prompt 1 — Verified Cloud-Only Walkthrough

## Delivered

- Three Antigravity glob rules with valid frontmatter; two skills; no
  `.agents/workflows/`. Next.js/TypeScript/Zod bilingual UI, cloud-only status
  and scoped COOP/COEP headers are in the repository.
- FastAPI/SQLAlchemy/Pydantic 2 API with JWT access tokens, hashed rotating
  refresh tokens in the design, registration/login/logout/`/me`, placement and
  consent defaults. The API is **not hosted**.
- Alembic revision `0001_cloud_core` and SQLAlchemy models for the required
  tables. `document_chunks` has a `vector(1024)` HNSW index, `tsvector` GIN
  index, and access to the `research_only` namespace is not exposed by the public
  web schema. A full RLS/role test is still pending. No BGE-M3 ingestion is done.
- No Docker or DB on the developer computer. GitHub Actions temporarily provisions
  a PostgreSQL/pgvector service inside its cloud runner only for migration tests;
  it is destroyed with the job. No datasets, weights, user uploads, or hosted
  R2/MinIO data are on the developer computer.

## Verified

- Run [52964680136](https://github.com/Ddcc0022/fluent-ai-cloud/actions/runs/52964680136)
  (commit `e552673`): `pytest`, `alembic heads`, `tsc --noEmit`, Vitest and the
  Next.js static export passed.
- Its `postgres_migration` job ran `alembic upgrade head` against PostgreSQL 16
  with the `pgvector/pgvector:pg16` service image. `vector 1.0.0` and `pg_trgm 1.6`
  were created, the 11 public core tables (plus Alembic version) were created,
  and the HNSW/GIN index creation passed. This validates a fresh schema and
  migration, **not** a hosted Neon/Supabase DB, RLS, backup, rollback, or full
  auth/deployment flow.
- The free static preview is live at
  https://ddcc0022.github.io/fluent-ai-cloud/ (HTTP 200). Pages workflow
  [52966478547](https://github.com/Ddcc0022/fluent-ai-cloud/actions/runs/52966478547)
  deployed merged main (latest static build verified). Review the screenshots at
  [artifacts/pages-preview-desktop.png](./pages-preview-desktop.png) and
  [artifacts/pages-preview-register.png](./pages-preview-register.png). They were
  captured with the Playwright CLI after public URLs loaded, not with a Browser
  Subagent. `/vi/register/` and `/en/login/` returned HTTP 200. With no API
  base URL configured, the preview shows an explicit missing-backend notice
  instead of making a false sign-up/login claim.

## Not yet verified / can't be completed without a cloud connection

- No Neon/Supabase project or free API hosting account is connected, so no live
  registration/login or placement persistence, cloud migration, RLS/role test,
  browser session/refresh-cookie test, or cloud export/delete test was executed.
- No user-supplied R2 bucket, lifecycle rule or actual cloud quota check exists.
  The example config is a contract, not provisioned cloud state.
- Browser Subagent check of the **static preview** and authentication flow is
  not done; the Playwright capture is only a fallback. No screenshots exist for
  the live auth flow because there is no live API.
- API auth has a partial privacy-control surface only; export/delete endpoints,
  full consent history and UI settings are not yet complete. The current page
  will honestly fail register/login while no backend is hosted.

## Old baseline notes (replaced by the verified results above)

- Earlier API unit test used an in-memory SQLite fake and failed before the
  full PostgreSQL migration test was added. Those failures led to real fixes
  for shared enums, cloud connection URL selection and real index creation.
- The preview is public with no credentials in the repo. Restore repository
  visibility if the source should not stay public; a private free Pages preview
  is not available on this account.
