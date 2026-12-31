# Fluent AI — Walkthrough for Cloud-Only Delivery

## Delivered in cloud

- Main merge `5e5c486` / verified head `f00d57c`: free GitHub Pages preview at
  https://ddcc0022.github.io/fluent-ai-cloud/. The public static site includes
  bilingual `vi`/`en` landing/auth/placement, learning screens for listening,
  dictation, reading, vocabulary, writing, shadowing, document workspace, and
  cloud/local call routes. Route probes returned HTTP 200 for these paths at the
  deployed preview.
- Cloud CI [53005314056](https://github.com/Ddcc0022/fluent-ai-cloud/actions/runs/53005314056)
  on main passes all nine jobs: API tests (21) and Alembic heads, web
  `tsc --noEmit`/Vitest 32/static export 33 pages, PostgreSQL 16 + pgvector
  migration 0001→0002 in a temporary GitHub runner, and deterministic contract
  suites for data pipeline, writing, speech, voice, RAG ingest, and QLoRA guards.
  No database, Docker, model weight, dataset or object storage is running on the
  user's computer.
- The authenticated gateway keeps rate-limit identity equal to the verified
  account ID (not a bearer token), validates cloud service URLs, rejects
  caller-selected cross-owner/global RAG scope, validates multipart audio consent
  and size, and returns explicit unavailable responses when external models are
  not configured.
- Rules, skills, agents, source-harvesting config, automated tests and READMEs
  exist in the repository. Source/license instances in the scaffold always carry
  the six required metadata fields (or fail closed). Data/scaffold tests and
  CI logs are not a claim that live content was ingested.

## Not delivered — remaining concrete blockers

- **No paid or unverified services were activated.** No Neon/Supabase DB,
  Cloudflare R2 bucket/TURN credentials, hosted FastAPI, self-hosted vLLM,
  LanguageTool 6.8 runtime, Modal/HF model worker, or cloud GPU exists in this
  environment. Repository deployment manifests and contracts are not live
  services.
- **No real signup/login, database user persistence, placement save, PDF/DOCX
  upload/RAG retrieval, call WebRTC session or model speech/writing grade was
  exercised in a Browser Subagent.** Static route loading is not equivalent to
  the live user flow. The Pages UI correctly shows API-unavailable state.
- **Ingest/coverage targets are not reached:** actual fetched cloud-committed
  rows verified at 0; no real cloud run verified the `>=3,000` curriculum
  lessons, `>=1,000,000` AI corpus rows (or the 357.7M/360.9M estimates), the
  Common Crawl archive, or 2,185,056 hours/12 speech sources. Bounded canary
  source reads in project scripts are not full coverage.
- **QLoRA training/eval/export is contract-only and not run.** Model revisions
  and rights require pinning; no free GPU job was started. Speech accuracy,
  Vietnamese calibration, Writing live LanguageTool/vLLM scoring, and voice
  `<600 ms` target are not measured.
- **Cloud and legal blockers:** cloud account credentials/free-tier limits must
  be provisioned and confirmed by the account owner; pipeline/model license and
  commercial use need review. No secret or billing credential is committed.

## Verification boundaries

The nine CI jobs prove tests and static build plus a fresh temporary PostgreSQL
migration. They do not prove durable cloud DB availability, RLS/real upload,
production traffic, cloud storage lifecycle, browser end-to-end use, data volume,
model accuracy, latency, uptime or a perpetual zero bill. Those require the
running free cloud services and independent verification, and are recorded here
as open rather than passed.

## Reproducible gate

```text
gh run view 53005314056 -R Ddcc0022/fluent-ai-cloud
pnpm install --frozen-lockfile
pnpm --filter @fluent/web exec tsc --noEmit
pnpm --filter web exec vitest run
pnpm --filter @fluent/web run build
uv run --project apps/api pytest apps/api/tests
uv run --project apps/api alembic -c apps/api/alembic.ini heads
```

The source list/coverage plan is in
[`prompt-1-through-9-implementation-plan.md`](./prompt-1-through-9-implementation-plan.md).
The previous implementation notes and preview images remain in this folder and
Git history for traceability; this document supersedes any earlier wording that
could be read as claiming the full platform is live.
