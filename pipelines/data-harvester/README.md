# Cloud-only data harvester: Prompt 2 and Prompt 3 scaffold

**Status: scaffold plus a bounded public read-only smoke. No output dataset has been uploaded or
cloud-verified.** The real-smoke function reads at most 20 rows from an explicitly pinned Parquet
file. Fixture tests and read-only smoke say nothing about the 3,000 or 1,000,000 targets. Fluent
AI's source of truth is `AGENTS.md`; the data-specific hard limits are in
`.agents/rules/data-licensing.md`. No dataset, audio, model weight, or database is included.

## Entry points

From **this directory**, in a **cloud runner** with a bounded checkout and explicit
credentials:

```shell
python -m curriculum.cli --source simple_wiki --limit 20 --commercial-only
python -m ai_corpus.cli --source ultrachat_200k --limit 20 --commercial-only
```

Run from `pipelines/data-harvester` in a cloud runner's virtualenv. Both commands currently
validate the source name, limit, and command shape and print an honest `emitted: 0` report.
They intentionally do not run a live network harvest: no cloud connection is provisioned, and
upstream revisions and some licenses still need verification. A live job requires binding an
explicit cloud source iterator, cloud destination adapter, and checkpoint store using the
contracts here. The CLI is not evidence that the cloud destination or source is configured.

For a read-only smoke, from **this directory**, use a public pinned Parquet file and cap at 20
or fewer rows. There is no auth token or output upload; the command emits JSON only to stdout:

```shell
HF_HUB_DISABLE_TELEMETRY=1 uv run python -m ai_corpus.live_job --source fineweb_10bt --limit 2 --commercial-only
HF_HUB_DISABLE_TELEMETRY=1 uv run python -m ai_corpus.live_job --source ultrachat_sft --limit 2 --commercial-only
```

On PowerShell set `$env:HF_HUB_DISABLE_TELEMETRY='1'` first. The source, full Git commit, exact
Parquet file and upstream license are in `ai_corpus/live_allowlist.yaml`; the job checks the
pinned README card before reading. `rows_emitted` in this report is **a bounded read, not a
cloud-committed count**, so `cloud_rows_verified` remains 0. The job performs no upload or
checkpoint persistence, and is not evidence that a destination is configured.

## What is enforced

- `harvest_shared.model.HarvestRecord` mandates all six license fields: `source_name`,
  `source_url`, `license`, `license_tier`, `usage_policy`, and literal boolean
  `commercial_safe`. The validator rejects missing values and contradictory tier/boolean pairs.
  It does not infer a license or convert a string to a boolean. Public and research output routes
  are separate; `Catalogue.checked` refuses to put a research-only record in the public namespace.
- `ReadOnlyDatasetLoader` uses `datasets` (pin/check `>=4.0.0`), `streaming=True`, explicit
  Parquet/JSONL `data_files`, and `trust_remote_code=False`. Legacy `.py` dataset scripts are
  explicitly refused. The Prompt 3 processor uses an iterable's `.shuffle(seed=42,
  buffer_size=10_000)` **before** `.take(n)`; fixtures check that operation order. No implicit
  `download_and_prepare`, `.save_to_disk`, or local `load_from_disk` path exists.
- `RowWriter` rejects missing metadata, research/non-commercial rows when a public gate is used,
  known blocked URLs, replacement characters, short rows, and SHA-256 duplicates. The in-memory
  dedup window and resume cursor storage are bounded, and claim no scale proof. Checkpoints hold
  a source cursor, counts, fingerprints, and rejection counters, not rows.
- `Catalogue` provides Parquet (Zstandard by default when a cloud-side Parquet writer is wired)
  and JSONL batches through cloud adapters. The `HFSink`, `R2Sink`, and `PostgresSink` classes
  in this scaffold **fail closed** until a cloud caller binds an approved upload/DB adapter.
  They never use a local object store. Cloud jobs must apply provider quotas before uploads:
  public output only from `commercial_safe` rows, research in isolated private repos/prefixes,
  and an R2 size cap below 9.5 GiB. The sample `batch_rag_indexer.pgvector_sql()` is a reference
  contract for a cloud migration owner, not an applied migration.
- Prompt 2 declares lexical vocabulary, listening/dictation, reading, and writing sources in
  `curriculum/sources.py`; its heuristic CEFR estimate is not an official CEFR label. Prompt 3
  declares the Prompt 3 HF/Parquet groups and source review gates in
  `ai_corpus/sources_manifest.yaml`, including a WARC-only Common Crawl note (no WET). All
  upstream revisions are `PIN_BEFORE_ACTIVATION`. Mixed or uncertain terms remain research-only
  until a human verifies the pinned revision's license. VOA/Gutenberg/Kaikki and other declared
  sources are not automatically promoted to commercial-safe by membership in this registry.
- The project **hard-blocks scraping Oxford 3000/5000 and OpenSubtitles, and downloading YouTube
  audio/subtitles**. A small URL-marker rejection list supplements, not replaces, connector
  review. The scaffold does not scrape, download audio, query active Common Crawl indexes, or
  provide a YouTube connector.

## Remaining cloud work before a real harvest

1. Pin and record every upstream repository revision and selected file list; verify upstream
   `LICENSE` files and mixed-license subsets. Leave licenses ambiguous or unverified
   `research_only`/unavailable, not guessed. This is a blocker before activation.
2. Bind a cloud job to source-specific streaming connectors: HF file-slice APIs for the Prompt 3
   manifest; legitimate source APIs/dumps for Prompt 2 (RSS/libri/API/Gutendex/Tatoeba, etc.);
   optional DuckDB/trafilatura on **WARC** chunks. Do not route unknown web hosts through a
   generic scraper. No connector should download audio locally.
3. Bind cloud storage adapters and a quota-aware cloud checkpoint store; make batch idempotency
   and destination-partition routing explicit. HS/R2/Postgres paths may require separate public
   and `research_only` credentials. Upload only audited/cleared output and delete temporary
   cloud buffers. Token handling and R2/DB credentials stay in cloud secret stores.
4. Wire citation/licensing metadata, dedup keys, and quality checks into each connector; index
   only `commercial_safe=true` in the public retrieval store, `research_only` in a separate role.
   Run the displayed CLI contract checks with bounded cloud sources, inspect provider consoles,
   and record actual streamed and destination-committed counts. Those counts must be checked
   against the 3,000/1,000,000 goals rather than this scaffold's zero.

## Deterministic synthetic tests

`tests/` uses only tiny in-memory rows, a mocked loader, fake source metadata, and fake cloud
objects. No real corpus, Hub API, cloud key, Google Drive, audio, or local runtime store is read
or written. Run in cloud CI/Colab:

```shell
uv run --project pipelines/data-harvester pytest pipelines/data-harvester/tests
uv run --project pipelines/data-harvester ruff check pipelines/data-harvester
```

**Verified cloud-committed data count: 0.** The public read-only smoke is not an upload and does
not validate throughput, committed cloud objects, model-embedding index, or dataset capacity.
The two large near-term goals remain unmet.
