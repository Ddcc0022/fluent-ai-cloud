---
trigger: glob
globs: "pipelines/**/*.py"
description: Cloud-to-cloud data ingestion, streaming datasets, and six-field licensing.
---

# Data and licensing

- Run data harvesters and QLoRA jobs **cloud-to-cloud** on free cloud compute: stream via RAM/cloud buffers to Hugging Face Hub supported Parquet, managed PostgreSQL, or approved cloud object storage. Do not stage large datasets, audio, weights, or intermediate Parquet on a developer/user disk; temporary cloud files must be bounded and deleted after use.
- Pin/pin-check `datasets >= 4.0.0`. Read the cloud repository as streaming Parquet; do not force `download_and_prepare`, materialize an entire dataset locally, or fall back to loading legacy `*.py` dataset scripts. Never pass `trust_remote_code=True`.
- Every harvested record **must** carry all six values: `source_name`, `source_url`, `license`, `license_tier` (`commercial_safe`, `verify_commercial`, or `research_non_commercial`), `usage_policy`, and boolean `commercial_safe`. Reject records missing required metadata; do not enable commercial use based on an inference or an untrusted default.
- Only `commercial_safe` content may enter public catalog paths. Place `verify_commercial` and `research_non_commercial` data in isolated `research_only`/Hugging Face research repositories and bucket prefixes. Never make research assets public or leak them to production retrieval.
- Hard-block `Oxford 3000/5000`, `OpenSubtitles`, and downloading YouTube audio/subtitles. YouTube embeds use only the official IFrame Player API.
- Respect provider quotas and license obligations before upload. Do not upload credentials or raw PII into public datasets. Run tests in cloud CI and record what ran cloud-side.
