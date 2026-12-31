# Fluent AI — Additional Live Verification (2027-01-01)

## Confirmed core path

- Github Pages preview: https://ddcc0022.github.io/fluent-ai-cloud/ (HTTP 200).
- FastAPI Render Free service: https://fluent-ai-fastapi-free.onrender.com
  Status live, `/healthz` HTTP 200, `/readyz` HTTP 200 with
  `{"status":"ready","database":"connected","cloud_only":true}`. The Pages build
  uses this FastAPI URL, not the older Cloudflare Worker D1 fallback.
- Neon temporary PostgreSQL (Claimable) project `silent-pond-93671198` was
  migrated with `0001_cloud_core → 0002_api_foundations`. A GitHub Actions run
  confirmed `vector`, `pg_trgm`, 13 public tables, `vector(1024)` HNSW index,
  `search_vector` GIN index and DB size around 8.7 MB. It expires
  2027-01-03 22:25:48 UTC unless claimed. The previously printed Neon password
  must be rotated before retention.
- Earlier browser checks against Pages/FastAPI confirmed registration and reload
  via HttpOnly `fluent_refresh` (refresh 200), an empty local/session storage,
  and the first placement question showing radio options. A complete login after
  the latest JWT rotation was not conclusively measured.

## LanguageTool/Writing experiment on Render Free (not wired)

- A Render Free Docker service `fluent-lt-free` built the pinned
  `erikvl87/languagetool:6.8` image from the repository `Dockerfile`, with
  `Java_Xms=96m`, `Java_Xmx=300m` and no ngrams. `/v2/languages` briefly returned
  HTTP 200 and a test `/v2/check` was logged by the instance as completed, but
  the service restarted (`502`) after text checks. After reducing heap to 256 MB
  and one check thread, `/v2/check` still timed out and the service returned
  502. This is an instability/RAM limitation on the 512 MB Free instance, not a
  verified writing feature.
- `fluent-writing-eval-free` and `fluent-lt-free` were suspended through the
  Render API (HTTP 202) to stop using free quota. FastAPI was not pointed at
  either service, so the writing gateway remains explicit `unavailable` instead
  of reporting fake grammar results.
- R2 is not enabled: Cloudflare API rejected bucket creation with code `10042`
  and requires billing-method activation. No R2 or paid plan was purchased.

## Still open

Real large-scale curriculum/AI ingestion, RAG uploads, model speech/voice/
writing deep grading, QLoRA training, sub-600 ms latency, continuous 24/7
operation, and the full Browser Subagent E2E journey remain unverified. Do not
treat this document or CI contract tests as completion evidence for those.
