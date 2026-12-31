# Restore FastAPI after the Neon Free project is claimed

The claimed project is `silent-pond-93671198`, branch `br-plain-surf-bsoxet2r`.
FastAPI (`srv-dcrdp3uc6qcc739rpmhg`) is live but `/readyz` returns HTTP 500
because its Render env still holds the pre-claim Neon password. Neon's
claim transition rotated/invalidated credentials and the local CLI reports that
it no longer has an identity assertion for the claimed project.

1. Sign in at https://console.neon.tech, open the claimed project, branch
   `br-plain-surf-bsoxet2r`, and copy the **new pooled connection string**
   and the **direct/unpooled connection string** for role `neondb_owner`.
   Do not send the strings in chat.
2. In Render Dashboard, open `fluent-ai-fastapi-free` → Environment and replace
   `DATABASE_URL` (pooled) and `DATABASE_DIRECT_URL` (direct). Render starts the
   Python service on Python 3.12.10 and its code accepts Neon's URL options.
3. Save; wait for the new Render deploy to become `live`. Hit
   https://fluent-ai-fastapi-free.onrender.com/readyz. It should return
   `{"status":"ready","database":"connected","cloud_only":true}` with HTTP 200.
4. Update GitHub Actions Secrets `NEON_DATABASE_URL` and
   `NEON_DATABASE_URL_DIRECT` with the same new strings; delete any
   `%TEMP%\fluent-neon-claim\.env` holding the old password.
5. Redeploy a no-op change (or API trigger) if the app cached a failed pool;
   verify a test registration and login, including a page reload checking
   `/api/v1/auth/refresh`.
6. Revoke the Render API key previously shared in chat/deployed logs; create a
   new scoped key with Services Read/Write, and replace `RENDER_API_KEY` in
   GitHub Actions secrets.

The optional `fluent-lt-free` and `fluent-writing-eval-free` Render services
were suspended because LanguageTool 6.8 on 512 MB stayed unstable for
`/v2/check`; do not wire them into the writing gateway until a stable free
runtime is found. R2 remains disabled (Cloudflare requires enabling R2 with a
billing method; no paid plan is approved).
