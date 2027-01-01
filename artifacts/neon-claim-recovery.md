# Fluent AI — Neon Claim Recovery Verified (2027-01-01)

- The Neon project `silent-pond-93671198` was claimed and the CLI OAuth
  session now maps to `nmnghia3011@gmail.com`. The CLI fetched the current
  pooled and direct connection strings for branch `br-plain-surf-bsoxet2r`;
  they were written only to temporary/high-restriction files, applied to
  Render environment and GitHub Actions secrets, then the temporary files were
  deleted. No connection string is printed or committed here.
- Render service `fluent-ai-fastapi-free` is `live` after redeploy. `/readyz`
  returns HTTP 200 with `{"status":"ready","database":"connected","cloud_only":true}`.
  A post-claim `POST /api/v1/auth/register` returned HTTP `201`, showing FastAPI
  is once again reading and writing the claimed Neon PostgreSQL database.
- The static preview remains at https://ddcc0022.github.io/fluent-ai-cloud/ and
  points to `https://fluent-ai-fastapi-free.onrender.com`. Render Free still
  sleeps after idle time and has a 50–60 second cold start; it is not a 24/7
  SLA.
- GitHub Actions secrets now hold the refreshed pooled/direct Neon URLs
  (names only checked). The old local `%TEMP%` connection file was removed.

## Remaining security and product work

- Revoke the Render API key shared in chat and replace it with a new
  least-privilege key; also rotate the password originally exposed in the
  previous Render env API response. Do not post secrets in chat.
- LanguageTool 6.8 was tested on Render Free 512 MB: it booted and served
  `/v2/languages`, but `/v2/check` timed out and the service restarted even at
  lower heap/one thread. The LT and writing-eval Render services were suspended
  and are not wired into the gateway.
- R2 remains disabled (Cloudflare requires enabling R2 through a billing-method
  flow; not purchased). Large-scale curriculum/AI data, real RAG uploads,
  speech/voice/deep-writing models, QLoRA training, under-600 ms latency,
  continuous uptime and full Browser Subagent E2E verification remain open.
