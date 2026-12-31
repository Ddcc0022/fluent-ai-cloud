"""Cloud-only adapter points. Importing this module has no Unsloth dependency."""

from __future__ import annotations

import importlib
import json
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol

from .config import DatasetMixture, TrainingConfig
from .evaluation import EvaluationReport, JudgeMetadata
from .guards import ComputePlan, GuardError, OutputMode, TrainingJob
from .license_guard import DatasetRecord
from .manifests import rows_fingerprint

RuntimeImporter = Callable[[str], Any]


class StreamingLoader(Protocol):
    """A cloud streaming implementation, not a local dataset materializer."""

    def stream(self, *, dataset_id: str, revision: str, split: str) -> list[DatasetRecord]: ...


class RuntimeHandle(Protocol):
    """Opaque future handle from a real free-cloud runtime; absent in unit tests."""

    def train_sft_and_dpo(self, *, config: TrainingConfig) -> str: ...


def import_optional_runtime(
    module_name: str, importer: RuntimeImporter = importlib.import_module
) -> Any:
    """Only call from an explicitly enabled cloud adapter, never during module import."""

    if module_name.casefold().startswith(("unsloth.studio", "unsloth_studio")):
        raise GuardError(["unsloth-studio-is-forbidden"])
    if module_name not in {"unsloth", "unsloth.qwen", "unsloth.gemma", "trl", "transformers"}:
        raise GuardError(["module-not-in-runtime-allowlist"])
    try:
        return importer(module_name)
    except ModuleNotFoundError as exc:
        raise GuardError(["optional-training-runtime-unavailable"]) from exc


def assert_no_studio_dependency(paths: list[Path]) -> None:
    """Catch accidental Studio installs or vendored interface packages before training."""

    forbidden = ("unsloth-studio", "unsloth_studio", "unsloth/studio")
    for dependency_file in (
        path for path in paths if path.name in {"pyproject.toml", "requirements.txt"}
    ):
        text = dependency_file.read_text(encoding="utf-8").casefold()
        if any(item in text for item in forbidden):
            raise GuardError(["unsloth-studio-is-forbidden"])


def count_tokens(text: str) -> int:
    """Clearly documented synthetic stand-in; not a real tokenizer quality claim."""

    return len(text.split())


def max_supervised_tokens(records: list[DatasetRecord]) -> int:
    return max(
        (count_tokens(message.content) for row in records for message in row.messages), default=0
    )


def enforce_token_budget(records: list[DatasetRecord], config: TrainingConfig) -> bool:
    """Placeholder budget; a pinned tokenizer must be wired before real 4k runs."""

    if max_supervised_tokens(records) >= config.max_seq_length:
        raise GuardError(["tokenizer-truncation-policy-required"])
    return True


def assert_disjoint_splits(
    train_rows: list[dict[str, Any]], held_out_rows: list[dict[str, Any]]
) -> str:
    train_hashes = {rows_fingerprint([row]) for row in train_rows}
    held_out_hashes = {rows_fingerprint([row]) for row in held_out_rows}
    if train_hashes & held_out_hashes:
        raise GuardError(["held-out-overlaps-training"])
    if not train_rows or not held_out_rows:
        raise GuardError(["training-and-held-out-both-required"])
    return rows_fingerprint(
        [
            {"train": sorted(train_hashes), "held_out": sorted(held_out_hashes)},
        ]
    )


def preflight_adapter(
    *,
    config: TrainingConfig,
    mixture: DatasetMixture,
    compute: ComputePlan,
    runtime: Any | None = None,
    payload_available: bool = False,
) -> dict[str, object]:
    """Safe no-op state if the future runtime is not installed or not authorized."""

    blockers = compute.blockers()
    for recipe in mixture.recipes:
        blockers.extend(f"{recipe.name}-{item}" for item in recipe.training_blockers())
    blockers.extend(f"evaluation-{item}" for item in mixture.evaluation.training_blockers())
    if not payload_available:
        blockers.append("reviewed-streaming-dataset-not-resolved")
    if runtime is None:
        blockers.append("runtime-not-injected")
    return {
        "ready": not blockers,
        "blockers": list(dict.fromkeys(blockers)),
        "mode": "cloud_only" if compute.surface in {"colab_free", "kaggle_free"} else "refused",
        "config": config.to_bruteforce_kwargs(),
        "surfaces": ["colab_free", "kaggle_free"],
        "evaluation": "before-after-forgetting",
        "fetches_model_weights": False,
        "runs_training": False,
    }


def describe_adapter_entry_points() -> dict[str, list[str]]:
    return {
        "colab": [
            "notebooks/cloud_unsloth_qlora_dpo.ipynb",
            "python -m fluent_qlora.cli preflight --model Qwen/Qwen3-8B",
        ],
        "kaggle": [
            "examples/kaggle_free_quickstart.py",
            "python -m fluent_qlora.cli preflight --model Qwen/Qwen3-8B",
        ],
    }


def train_adapter(*, run: TrainingJob, output: OutputMode, runtime: RuntimeHandle | None) -> str:
    """Refuse incomplete preflight, then hand off to an injected real future runtime."""

    problems = run.blockers() + output.blockers()
    if runtime is None:
        problems.append("runtime-not-injected")
    if problems:
        raise GuardError(problems)
    return runtime.train_sft_and_dpo(config=run)


def evaluate_before_after(
    *,
    held_out: list[DatasetRecord],
    baseline: list[DatasetRecord],
    before_predict: Any,
    after_predict: Any,
    scorer: Any,
    recording_after: list[dict[str, Any]] | None = None,
    failed: bool = False,
) -> EvaluationReport:
    """Small deterministic injection seam; the caller owns genuine model predictions."""

    if failed:
        return EvaluationReport.model_validate(
            {
                "status": "failed",
                "reason": "evaluation-runtime-failed",
                "judge": JudgeMetadata(
                    kind="deterministic", code_version="synthetic-test-stub"
                ).model_dump(),
                "code_commit": "uncommitted",
                "created_at": datetime.now(UTC),
            }
        )
    if recording_after is not None:
        recording_after.append({"phase": "evaluation-start"})

    if any(row.split != "eval" for row in held_out) or any(row.split != "eval" for row in baseline):
        raise GuardError(["evaluation-requires-held-out-splits"])
    if not held_out or not baseline:
        raise GuardError(["evaluation-requires-held-out-records"])
    keys = lambda rows: [rows_fingerprint([row.model_dump(mode="json")]) for row in rows]  # noqa: E731
    if set(keys(held_out)) & set(keys(baseline)) or any(
        left.model_dump() == right.model_dump() for left in held_out for right in baseline
    ):
        raise GuardError(["held-out-and-background-baseline-overlap"])

    def scores(rows: list[DatasetRecord], predict: Any) -> list[float]:
        return [float(scorer(row, predict(row))) for row in rows]

    before_scores = scores(held_out, before_predict)
    after_scores = scores(held_out, after_predict)
    baseline_before = scores(baseline, before_predict)
    baseline_after = scores(baseline, after_predict)
    if any(
        value < 0 or value > 1
        for value in before_scores + after_scores + baseline_before + baseline_after
    ):
        raise ValueError("evaluation metric must lie in [0, 1]")
    average = lambda values: sum(values) / len(values)  # noqa: E731
    if recording_after is not None:
        recording_after.append(
            {
                "phase": "evaluation-complete",
                "before_scores": before_scores,
                "after_scores": after_scores,
            }
        )
    return EvaluationReport.model_validate(
        {
            "status": "evaluated",
            "held_out_manifest_id": "in-memory-held-out",
            "held_out_manifest_sha256": rows_fingerprint(keys(held_out)),
            "forgetting_baseline_manifest_id": "in-memory-general-baseline",
            "forgetting_baseline_manifest_sha256": rows_fingerprint(keys(baseline)),
            "disjoint_data_verified": True,
            "leakage_audit_passed": True,
            "judge": JudgeMetadata(
                kind="deterministic", code_version="synthetic-test-stub"
            ).model_dump(),
            "before": {
                "domain_metric": average(before_scores),
                "general_baseline_metric": average(baseline_before),
                "rows": len(held_out),
            },
            "after": {
                "domain_metric": average(after_scores),
                "general_baseline_metric": average(baseline_after),
                "rows": len(held_out),
            },
            "forgetting": {"higher_is_better": True, "value": average(baseline_before)},
            "code_commit": "uncommitted",
            "created_at": datetime.now(UTC),
        }
    )


def not_run_evaluation() -> EvaluationReport:
    """An honest initial default before any attempt has produced evidence."""

    return EvaluationReport.model_validate(
        {
            "status": "not_run",
            "reason": "no-approved-free-gpu-run",
            "judge": JudgeMetadata(kind="not_available", code_version="scaffold").model_dump(),
            "code_commit": "uncommitted",
            "created_at": datetime.now(UTC),
        }
    )


def upload_adapter(*, output: OutputMode, artifact_url: str | None = None) -> dict[str, object]:
    """No untrusted weight push: provide an explicit contract for a future verified uploader."""

    blockers = output.blockers()
    if artifact_url:
        blockers.append("artifact-uploader-not-implemented")
    return {
        "ready": not blockers,
        "blockers": list(dict.fromkeys(blockers)),
        "uploaded": False,
        "destination_url": output.destination_url,
    }


def dump_report(report: EvaluationReport | Any) -> str:
    return json.dumps(report.model_dump(mode="json"), indent=2, sort_keys=True)


__all__ = [
    "assert_disjoint_splits",
    "assert_no_studio_dependency",
    "describe_adapter_entry_points",
    "dump_report",
    "enforce_token_budget",
    "evaluate_before_after",
    "import_optional_runtime",
    "max_supervised_tokens",
    "not_run_evaluation",
    "preflight_adapter",
    "train_adapter",
    "upload_adapter",
]
