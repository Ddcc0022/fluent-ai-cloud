---
name: verify-feature
description: Run API/UI tests and authentic Browser Subagent visual checks for a completed feature or milestone.
---

# Verify a feature

1. Verify the source under test is on the approved cloud branch/workspace. Don't start Docker, a local DB, or download data/model weights for checks. Keep secrets in cloud CI secrets or the cloud environment, never in command arguments or repository files.
2. Run the relevant cloud CI or Codespaces tasks. The minimum gates are:
   - `uv run --project apps/api pytest apps/api/tests` — health and auth API tests; run PostgreSQL vectors/schema/role tests only where a managed test DB is actually available. Distinguish fake/mocked tests from real PostgreSQL validation.
   - `pnpm --filter web exec tsc --noEmit` and `pnpm --filter web run build` — type and Pages-compatible build.
   - `pnpm --filter web exec vitest run` — validation, session, placement, locale and privacy-flow tests.
3. Validate rule/skill YAML and line limits, exact globs, no `.agents/workflows/`, schema/Alembic heads and no committed secrets. Review `git diff` and check unconfigured cloud deploy settings fail explicitly.
4. Launch or find the deployed cloud web/API URL using only free-tier services confirmed in the environment. Open a **Browser Subagent** (not just an HTTP request). In the `/vi` locale: inspect the landing/status, register a unique test user, sign out and back in, reload to test the HttpOnly refresh flow, then log out and test error handling. Check that no access/refresh token is in Web Storage and no large app model/data cache is created. Capture desktop and mobile screenshots with a temporary path in the cloud; do not paste secrets or real user data into the report.
5. Inspect browser console and failed requests. If feasible, test the fixed bilingual placement A1–C2 flow and language switch. If screenshots, cloud APIs, Browser Subagent or PostgreSQL are unavailable, list each failed/unrun gate and its cause. A Playwright script is a fallback UI check, not proof that a Browser Subagent ran.
6. Write a concise `artifacts/walkthrough.md` with changes, exact test commands/status, cloud SQL/DDL evidence where available, screenshot references and remaining blockers. Never mark the milestone complete when the required verification failed.
