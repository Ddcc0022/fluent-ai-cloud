# Fluent AI — cloud-only prompt 1

A zero-paid-API foundation for a bilingual English-learning platform. Source and tests run
in GitHub cloud CI/Codespaces; databases, datasets and models are not installed locally.
The app targets free managed services only when the account tier and quota are verified.

See `AGENTS.md` and `artifacts/prompt-1-implementation-plan.md`. Copy variable names from
`.env.cloud-free.example` to the cloud provider's secret store, never commit values.
Cloud-only mode avoids model weights, bulk datasets and application caches in IndexedDB,
OPFS or the Cache API. A sign-in cookie is retained by the browser for session security.

## Cloud verification

`pnpm --filter @fluent/web exec tsc --noEmit`, `pnpm --filter web exec vitest run`,
`uv run --project apps/api pytest apps/api/tests` and the GitHub Actions workflow.
PostgreSQL-only checks require a managed free test database and are not replaced by SQLite.
Deployment placeholders never provision billable hosting, R2 or AI services.

The database guard stops writes before 450 MB and external storage guard before 9.5 GB.
Cloud quotas still require dashboard monitoring; R2 lifecycle rules apply after the
configured age and may be delayed. No local Docker or database is used.
