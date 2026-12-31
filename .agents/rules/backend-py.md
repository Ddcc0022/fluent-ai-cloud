---
trigger: glob
globs: "apps/api/**/*.py, services/**/*.py"
description: Async FastAPI, cloud PostgreSQL, public/research isolation, and quota safety.
---

# Backend Python

- Use FastAPI async handlers, Pydantic v2 request/response/settings models, and SQLAlchemy 2.0 async sessions. Do not block the event loop with synchronous cloud clients.
- Connect API traffic to the managed Supabase/Neon PostgreSQL endpoint from the cloud environment. Use a direct connection for migrations, a transaction-safe pooled connection for traffic, TLS, low pool sizes, and bounded exponential retry for transient sleep/cold-start/connection errors. Retry connections or safe reads; do not blindly replay writes.
- Return structured errors with a stable code, safe message, request ID and minimal details. Emit structured logs without passwords, tokens, cookies, raw audio/text PII, or connection strings.
- **Storage cap:** monitor managed DB size and stop accepting data-bearing writes before 450 MB; do not silently bypass a quota guard. Keep the API's state in the managed cloud database, never a developer machine or local Docker volume. Harden the app against requests that intentionally inflate storage.
- **Separate data:** public API/catalog queries must scope `commercial_safe=true` and the appropriate public table/schema. `research_only` is a distinct schema/namespace with least-privilege roles; do not query it from public endpoints. User-owned data must also filter by the authenticated `user_id`; never trust user/tier/schema IDs from request payloads.
- Auth: short-lived JWT access tokens, opaque hashed refresh tokens, rotation/reuse revocation, HttpOnly SameSite cookies and Origin/CSRF checks. Consent defaults off for optional audio collection and can be revoked; support the authenticated user's cloud data export and deletion without exposing secrets.
- Never add paid AI APIs or Modal shared endpoints. Validate free-tier quotas before deploying services; keep Modal scale-down at 60 seconds when present.
- Test in cloud CI without a local database service. A physical PostgreSQL integration check must verify vector/extension/schema/privacy assumptions; an in-memory fake cannot prove PostgreSQL-only behavior.
