# Prompt 1 parallel scaffold verification

The three specialized agents are checked into `.agents/agents/`. A native subagent runtime was not
available in the authoring session, so CI dispatches perform isolated preflight checks on
three named cloud branches: `expert/devops-scaffold`, `expert/backend-scaffold`, and
`expert/frontend-scaffold`. Each branch starts from `codex/prompt-1-experts` and can be
reviewed independently. The cloud bindings did not create databases, buckets or paid resources.

The implementation itself keeps the existing Prompt 1 stack: static Next.js/Pages preview,
FastAPI API/schema, CI migration against a disposable PostgreSQL 16 + pgvector service on a
GitHub runner, and zero local app data/model storage. The static Pages preview uses an
explicit API URL; when absent it tells the user the API is not deployed.
