---
name: db-migration
description: Plan, apply, and verify an expand-and-contract Alembic migration on a cloud-managed Supabase or Neon PostgreSQL database.
---

# Cloud database migration

1. Confirm the target is the intended cloud test/production project and its backup/restore capability. Never create a local PostgreSQL service. Inspect the current Alembic head, schema names, extensions and free-tier storage use before changing anything.
2. Prepare two releases when changing existing structures. **Expand** adds nullable columns, backfills in bounded batches, introduces compatible API code and new indexes. Expand must keep the previous deployable code working. **Contract** removes old columns/constraints/indexes only after traffic uses the new version and a restore point exists.
3. Run ordinary DDL through the cloud **direct** database URL, not a transaction-mode pooled URL. Separate destructive migrations from additive ones; keep migration DDL small and time-bounded.
4. For a PostgreSQL index on live data, issue `CREATE INDEX CONCURRENTLY` (and `DROP INDEX CONCURRENTLY` where applicable) outside an enclosing transaction. In Alembic, set an autocommit block and assert a non-transactional connection is used; do not place `CONCURRENTLY` inside a normal upgrade transaction. If index creation fails, inspect/fix the invalid index and retry deliberately.
5. Keep `public` commercial data and `research_only` isolated. Verify extension availability (`vector`, `pg_trgm`), schema/role permissions, `user_id`/license isolation constraints, vector(1024) HNSW and tsvector GIN indexes, and quota guard thresholds. Do not assume pgvectorscale exists on a free database host; only add its index when the extension is actually available and tested.
6. Execute upgrade/head/downgrade checks in cloud CI or a disposable cloud test database. Run Python integration tests and inspect `alembic heads`. Review cost/storage impact; never run migrations on a developer machine. If credentials or PostgreSQL extension support are absent, mark the migration check blocked rather than claiming success.
7. Record revision, database checks, failures and rollback limits in the Walkthrough. Do not use destructive `downgrade` as the default production rollback.
