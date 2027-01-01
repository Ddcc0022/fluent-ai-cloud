# Cloudflare Worker + D1 free-tier API (Prompt 1 minimal + reading/vocabulary catalog)

This is a free **Cloudflare Workers Free + D1 SQLite** database API used to exercise
real registration, JWT access tokens, PBKDF2 password hashes, HttpOnly refresh
cookies/rotation, the A1–C2 demo placement and a small commercial-safe reading and
vocabulary catalog from the static GitHub Pages preview. It is intentionally **not**
the FastAPI/PostgreSQL/pgvector production backend: D1 cannot run the PostgreSQL
schema, vector search or migrations.

## Current deployed endpoint

`https://fluent-ai-disposable-api.fluent-cloudflare-worker-proto.workers.dev`

Health: `GET /healthz` → `{"status":"ok","database":"connected"}`.

The worker is limited to the GitHub Pages origin
`https://ddcc0022.github.io`; R2/Cloudflare Images/paid Workers features are
not used. Workers Free (100k requests/day, 10 ms CPU) and D1 Free limits apply;
unexpected quota failures must be handled as unavailable, not retried with a
paid plan.

## Re-deploy

Requirements: a Cloudflare account already connected through the provider
plugin/CLI, and a D1 DB created with `npx wrangler d1 create fluent-free`
replace `database_id` in `wrangler.toml` with the returned ID, then:

```powershell
npx wrangler d1 execute fluent-free --file schema-auth.sql --remote
npx wrangler d1 execute fluent-free --file schema-learning.sql --remote
npx wrangler secret put JWT_SECRET   # random secret >= 32 bytes, never commit it
npx wrangler deploy --name fluent-ai-disposable-api
```

`wrangler.toml` deliberately contains no JWT value. The current live prototype
must be rotated to the secret store before real use; do not copy the old
prototype value from a temp file. Use `wrangler deployments` to verify the
version and `GET /healthz` to verify the D1 binding.

## API contract

- `POST /api/v1/auth/register` → validates email/password (12+, upper/lower/
  digit), PBKDF2-SHA256 (100,000 iterations, per-user salt), D1 unique email,
  returns access token (15 min) and HttpOnly `SameSite=None; Secure` refresh
  cookie. Audio consent is optional and **false** by default.
- `POST /api/v1/auth/login`, `POST /api/v1/auth/refresh` (rotates hash; replaying
  old refresh revokes the family), `POST /api/v1/auth/logout`, `GET /me`.
- `GET /api/v1/placement/current`, `PATCH /api/v1/placement/answers` → a
  fixed A1–C2 demo; authenticated and owner-scoped D1 rows. This is not a
  validated test.
- `GET /api/v1/reading?cefr=A2&commercial_safe=true` and
  `GET /api/v1/reading/{id}` → public commercial-safe reading catalog/text
  from D1. `GET /api/v1/reading/{id}/questions` returns `[]` until questions
  are ingested. `GET /api/v1/vocabulary/{term}` → public commercial-safe word
  lookup from D1. These catalog reads do not need a session or credentials.
- Cross-origin allowlist is only `https://ddcc0022.github.io`; credentials only
  for that origin. The Worker proxy/gateway of the FastAPI project remains
  separate.

## Limits / security notes

No AI endpoint, RAG, upload, speech, voice, publisher data ingestion, CA/RLS,
or password/email recovery is present here. The live secret/DB is cloud-side,
not in the repo; DO NOT add Cloudflare tokens or JWT values to the repo. Before
using this as anything more than a free preview: add distributed rate limits,
verified account policies/consent history/export/delete, rotate the prototype
secret, and follow the project's security and licence gates.
