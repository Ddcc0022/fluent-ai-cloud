# Fluent AI QLoRA trainer — cloud-only scaffold

This package is a **validated scaffold, not a trained model or an executable training run**. Unit
tests use four self-authored rows and a fake runtime. No model weights, datasets, adapters, or
evaluation scores were downloaded, materialized, trained, or published. The checked-in model
allowlist has placeholder revisions and explicitly unverified rights; the dataset mixture is
marked `verify_commercial` and is refused until a human fills in approved cloud references.

The core entry points target **Google Colab Free T4** and **Kaggle Free T4**. The planned runtime
is Unsloth core (Apache 2.0) plus PEFT/TRL/Transformers, never Unsloth Studio (AGPL). The optional
`cloud` extra is not installed or exercised by unit tests. It must be explicitly installed in the
free cloud environment; the repository never includes a remote-code flag or legacy dataset
loading script. Do not install the hub publisher while evaluating this scaffold.

## Contracts and safety gates

- **Configuration:** Pydantic strict models pin 4-bit QLoRA, `r=16`, `alpha=32`,
  `max_seq_length=4096`, and `use_gradient_checkpointing="unsloth"`. Any extension outside the
  prompt’s vector must be separately reviewed. Runtime calls are not implemented.
- **Model and data license gates:** explicit fixed model allowlist, never a remote model list
  expansion; each source and record has all six metadata fields (`source_name`, `source_url`,
  `license`, `license_tier`, `usage_policy`, `commercial_safe`). Public commercial training
  additionally requires `commercial_safe=true`, a recognized reviewed license expression, and a
  human `rights_verified=true` decision. The checked-in examples intentionally fail until that
  review is recorded outside the public scaffold.
- **Mixture:** reviewed cloud SFT datasets at 40% conversation, 25% grammar/writing, 20% Socratic
  pedagogy, and 15% tool-call/rubric. The placeholder `cloud://` references are unverified and
  do not resolve. DPO and quantized exports are contract-only; they are not implemented.
- **Held-out evaluation:** a separate held-out manifest and general-baseline manifest, split
  hashes, pre/post domain and forgetting scores. `not_run` carries zero scores; `evaluated`
  requires a valid judge, both manifests’ fingerprints, and completed disjointness/leakage
  checks. A model judge needs pinned license/provenance and validation evidence.
- **Guards:** refuse missing explicit training request, unconfirmed free tier, paid incremental
  budget, RAM/disk headroom, expired session wall-clock cap, excess retries, unverified dataset or
  output, unavailable optional runtime, and any weights upload. `preflight` is metadata-only;
  `train`, `evaluate`, and `export` return `not_implemented` with exit code 2.
- **Outputs:** adapter-only is the only future approved mode; vLLM AWQ/FP8 and GGUF/MLC outputs
  are declared but blocked as unimplemented. The future destination must be an approved cloud
  reference and the uploader verified. Free hosting quotas and model VRAM fit are not verified
  here and must be confirmed on the chosen account.

## Entry points

- Colab: `notebooks/cloud_unsloth_qlora_dpo.ipynb` (metadata-only preflight in a cloud kernel).
- Kaggle: `examples/kaggle_free_quickstart.py` (no local dataset or model access).
- CLI: after installing this package in the cloud (or setting `PYTHONPATH=src`):

```powershell
python -m fluent_qlora.cli preflight --model Qwen/Qwen3-8B --surface colab_free
python -m fluent_qlora.cli train  # reports not_implemented, exit 2
```

The self-contained YAML reader supports only these flat repository-local manifests, not arbitrary
YAML or untrusted input. A future real streamer needs `datasets>=4.0.0`, streaming cloud Parquet
with a pinned revision, shard bounds, and no `download_and_prepare`/script mode. No such streamer
or real free-GPU execution exists in this commit.

To replace a blocked gate, a reviewer must choose a model revision and license source, populate
the cloud-only training and separate held-out manifests, verify rights, attach a real pinned
tokenizer and streaming loader, run on an explicit free cloud tier, and retain the run ID,
adapter commit, held-out evidence, and costs in cloud artifacts. A green unit suite below does
**not** prove weights, data, GPU capacity, or a run.
