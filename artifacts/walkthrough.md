# Fluent AI — Verified Cloud Delivery Update (2027-01-01)

## Live FastAPI and PostgreSQL (free, Replace D1 for the real API path)

- **FastAPI on Render Free:** https://fluent-ai-fastapi-free.onrender.com
  (`srv-dcrdp3uc6qcc739rpmhg`, plan **free**, runtime Python). The latest observed
  deployment is `live`; `/healthz` and `/readyz` returned HTTP 200, the latter with
  `database: connected`. Render Freeallows no payment method and has 0.1 CPU/
  512 MB RAM plus sleep after about 15 minutes idle and 50–60 second cold start.
  It is not a 24/7 SLA.
- **PostgreSQL/pgvector on temporary Neon:** project `silent-pond-93671198`,
  branch `br-plain-surf-bsoxet2r`, region `aws-ap-southeast-1`. Created with
  Neon Claimable without a personal account or card. Expires 2027-01-03
  22:25:48 UTC (72 h from creation); claim with `neonctl claim accept` if it
  should be kept. Migration 0001→0002, `vector`, `pg_trgm`, HNSW vector index
  and GIN full-text index were verified by a GitHub Action; DB was about 8.7 MB.
  FastAPI `readyz` confirms its asyncpg connection to this temporary DB.
- **Static UI:** https://ddcc0022.github.io/fluent-ai-cloud/ is still deployed
  via GitHub Pages. Its latest Pages build sets
  `NEXT_PUBLIC_API_BASE_URL=https://fluent-ai-fastapi-free.onrender.com`.
  GitHub Pages build `53051942668` and the previous Pages deploy were green.
- **Real browser evidence (Playwright CLI, not native Browser Subagent):** on
  the public Pages register page, a new account was submitted, page navigated
  to `/vi/placement/`, `GET /placement/current` `200`; a later Playwright
  check showed three radio choices for the first placement question. Reload
  sent `POST /api/v1/auth/refresh` `200` and `GET /api/v1/placement/current`
  `200`; the HttpOnly cookie `fluent_refresh` was saved at domain
  `fluent-ai-fastapi-free.onrender.com`; localStorage/sessionStorage remained
  empty. A registration returned `201` on the Render FastAPI. Login after the
  last JWT rotation was not conclusively observed in the short check.

## Security cleanup required

- A Render API key was accidentally pasted into chat. **Revoke it** in Render
  Account Settings after the work is complete; replace the GitHub Actions
  secret `RENDER_API_KEY` with a new scoped key if it is needed later.
- While configuring env through Render API, its API response printed Neon
  connection strings and a generated JWT once in tool output. Do not reuse the
  printed values; **rotate the Neon role password** before claim/long-term use
  and rotate/avoid exposing secrets in tool outputs. The FastAPI JWT was later
  replaced with a newly generated value stored via Render's environment update
  (the response was discarded), and the service was redeployed.
- `NEON_DATABASE_URL` / `NEON_DATABASE_URL_DIRECT` remain in GitHub Actions
  secrets. Temporary Neon env is present in the local temp dir only for
  handoff; delete it after claim/rotation. No secret is committed to GitHub.

## Existing / still incomplete

- The earlier minimal Cloudflare Worker + D1 auth/placement API remains live
  at https://fluent-ai-disposable-api.fluent-cloudflare-worker-proto.workers.dev
  as a fallback but the static UI now uses FastAPI. Its D1 DB is not the
  Postgres schema.
- No R2 buckets were created (Cloudflare `10042` requires enabling R2 with a
  billing method). Small file storage could use D1 or GitHub Release assets,
  but uploads/large docs are not verified; use streamed public-domain URLs for
  open lessons.
- Prompt 2–3 real cloud ingestion and scale targets (3,000 lessons, 1,000,000
  records, 357.7M/360.9M estimates, 12 audio sources, Common Crawl) are not
  reached or verified on PostgreSQL.
- Prompt 4–9 studio/gateway contracts exist and CI verifies their tests, but
  speech/writing/voice models, RAG upload, QLoRA training, audio latency <600
  ms, live 24/7 operation and full Browser Subagent journey remain unverified
  or unavailable. Do not mark those goals complete.
