"""Tiny synthetic unit tests for the scaffold; nothing here trains or downloads a model."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from pydantic import ValidationError

from fluent_qlora.adapters import (
    assert_disjoint_splits,
    assert_no_studio_dependency,
    describe_adapter_entry_points,
    enforce_token_budget,
    evaluate_before_after,
    import_optional_runtime,
    not_run_evaluation,
    preflight_adapter,
    train_adapter,
    upload_adapter,
)
from fluent_qlora.cli import main
from fluent_qlora.config import DatasetMixture, TrainingConfig
from fluent_qlora.evaluation import EvaluationReport, JudgeMetadata
from fluent_qlora.guards import ComputePlan, GuardError, OutputMode, TrainingJob
from fluent_qlora.license_guard import DatasetRecord, blocked_source_name
from fluent_qlora.manifests import (
    load_dataset_mixture,
    load_yaml,
    make_training_plan,
    manifest_digest,
    rows_fingerprint,
)

ROOT = Path(__file__).resolve().parents[1]
MODEL_MANIFEST = ROOT / "manifests" / "allowlisted_models.yaml"
MIXTURE_MANIFEST = ROOT / "manifests" / "dataset-mixture.yaml"
SYNTHETIC = ROOT / "tests" / "fixtures" / "synthetic-records.json"


def synthetic_rows() -> list[dict[str, object]]:
    return json.loads(SYNTHETIC.read_text(encoding="utf-8"))["records"]


def record(row: dict[str, object]) -> DatasetRecord:
    return DatasetRecord.model_validate(row)


class FakeRuntime:
    def __init__(self) -> None:
        self.calls = 0

    def train_sft_and_dpo(self, *, config: object) -> str:
        self.calls += 1
        return "synthetic-adapter-id"


def ready_job(mixture: DatasetMixture) -> TrainingJob:
    verification = {"rights_verified": True}
    safe = {
        "source_name": "synthetic training fixture only",
        "source_url": "https://example.invalid/training-fixture",
        "license": "CC0-1.0",
        "license_tier": "commercial_safe",
        "usage_policy": "synthetic_unit_test_only",
        "commercial_safe": True,
        **verification,
    }
    return TrainingJob.model_validate(
        {
            "surface": "colab_free",
            "free_tier_confirmed": True,
            "explicit_train_requested": True,
            "gpu_vram_gb": 16,
            "peak_ram_gb": 12,
            "peak_disk_gb": 10,
            "available_ram_gb": 32,
            "free_space_gb": 12,
            "model_id": "Qwen/Qwen3-8B",
            "payload_available": True,
            "training_license": safe,
            "dataset_mixture": {
                "recipes": [
                    dict(
                        safe,
                        **{
                            "name": row.name,
                            "share": row.share,
                            "dataset_id": row.dataset_id,
                            "revision": row.revision,
                            "split": row.split,
                        },
                    )
                    for row in mixture.recipes
                ],
                "evaluation": dict(
                    safe,
                    held_out_manifest=mixture.evaluation.held_out_manifest,
                    forgetting_baseline_manifest=mixture.evaluation.forgetting_baseline_manifest,
                ),
            },
        }
    )


def output_mode(mode: str = "adapter_only", verified: bool = True) -> OutputMode:
    return OutputMode(
        mode=mode,
        destination_url="https://huggingface.co/example/synthetic-adapter",
        verified_destination=verified,
    )


@pytest.mark.parametrize(
    ("parameter", "value"),
    [
        ("max_seq_length", 2048),
        ("lora_r", 8),
        ("lora_alpha", 16),
        ("quantization", "8-bit"),
        ("use_gradient_checkpointing", "true"),
        ("billable_budget_usd", 1),
        ("free_tier_required", False),
    ],
)
def test_training_config_rejects_any_policy_deviation(parameter: str, value: object) -> None:
    with pytest.raises(ValidationError):
        TrainingConfig.model_validate({"model_id": "Qwen/Qwen3-8B", parameter: value})


def test_one_prompt_9_configuration_is_validated() -> None:
    config = TrainingConfig()
    assert config.to_bruteforce_kwargs() == {
        "max_seq_length": 4096,
        "lora_r": 16,
        "lora_alpha": 32,
        "quantization": "4-bit",
        "use_gradient_checkpointing": "unsloth",
    }


def test_manifest_allowlist_and_40_25_20_15_slices() -> None:
    plan = make_training_plan(model_manifest=MODEL_MANIFEST, mixture_manifest=MIXTURE_MANIFEST)
    mixture = load_dataset_mixture(MIXTURE_MANIFEST)
    assert ["Qwen/Qwen3-8B", "Qwen/Qwen3-14B", "Qwen/Qwen3-8B-Base"] == plan.model_allowlist
    assert plan.unverified_models == tuple(plan.model_allowlist)
    assert {row.name: row.share for row in mixture.recipes} == {
        "conversation": 0.40,
        "grammar_writing": 0.25,
        "socratic": 0.20,
        "tools_rubric": 0.15,
    }
    assert "license-not-commercial-safe" in plan.readiness_blockers
    assert "rights-not-human-verified" in plan.readiness_blockers


def test_manifest_rejects_unlisted_or_forbidden_model() -> None:
    with pytest.raises(ValueError, match="model-not-allowlisted"):
        make_training_plan(
            model_manifest=MODEL_MANIFEST,
            mixture_manifest=MIXTURE_MANIFEST,
            model_id="Example/Not-In-Allowlist",
        )
    with pytest.raises(ValueError, match="blocked-model"):
        make_training_plan(
            model_manifest=MODEL_MANIFEST,
            mixture_manifest=MIXTURE_MANIFEST,
            model_id="Unsloth Studio/evil",
        )


@pytest.mark.parametrize(
    "missing",
    [
        "source_name",
        "source_url",
        "license",
        "license_tier",
        "usage_policy",
        "commercial_safe",
    ],
)
def test_each_of_six_license_fields_is_required(missing: str) -> None:
    row = synthetic_rows()[0]
    del row[missing]
    with pytest.raises(ValidationError):
        record(row)


@pytest.mark.parametrize(
    "bad_value",
    [
        {"source_name": "Oxford 3000"},
        {"source_name": "OpenSubtitles"},
        {"source_url": "http://example.invalid/no-tls"},
        {"license_tier": "verify_commercial"},
        {"license": "CC-BY-NC-SA-4.0"},
        {"commercial_safe": False},
    ],
)
def test_license_and_provenance_contradictions_are_rejected(bad_value: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        record(synthetic_rows()[0] | bad_value)


def test_synthetic_conversations_and_held_out_disjoint_guard() -> None:
    rows = [record(row) for row in synthetic_rows()]
    training = rows[:2]
    held_out = rows[2:]
    assert max(len(row.messages) for row in training) >= 2
    assert all(row.rights_verified is False for row in rows)
    digest = assert_disjoint_splits(
        [row.model_dump(mode="json") for row in training],
        [row.model_dump(mode="json") for row in held_out],
    )
    assert len(digest) == 64
    with pytest.raises(GuardError, match="held-out-overlaps-training"):
        assert_disjoint_splits(
            [row.model_dump(mode="json") for row in training],
            [row.model_dump(mode="json") for row in training],
        )


def test_default_noop_and_no_training_when_unverified() -> None:
    mixture = make_training_plan(model_manifest=MODEL_MANIFEST, mixture_manifest=MIXTURE_MANIFEST)
    config = TrainingConfig()
    plan = ComputePlan(surface="colab_free", available_ram_gb=32)
    state = preflight_adapter(
        config=config, mixture=load_dataset_mixture(MIXTURE_MANIFEST), compute=plan
    )
    assert state["ready"] is False
    assert state["fetches_model_weights"] is False
    assert state["runs_training"] is False
    assert "runtime-not-injected" in state["blockers"]
    assert "reviewed-streaming-dataset-not-resolved" in state["blockers"]
    assert mixture.model_allowlist


def test_guard_rejects_ram_disk_time_cost_retry_and_missing_confirmation() -> None:
    mixture = load_dataset_mixture(MIXTURE_MANIFEST)
    job = ready_job(mixture)
    assert job.blockers() == []
    for change in (
        {"peak_ram_gb": 31, "available_ram_gb": 32, "ram_headroom_gb": 2},
        {"peak_disk_gb": 19},
        {"free_space_gb": 1},
        {"wall_clock_spent_minutes": 60},
        {"retries": 3},
        {"free_tier_confirmed": False},
        {"explicit_train_requested": False},
    ):
        updated = job.model_copy(update=change)
        assert updated.blockers(), change
        with pytest.raises(GuardError):
            updated.assert_can_start()


def test_export_only_verified_adapter_and_no_unapproved_upload() -> None:
    assert (
        OutputMode(
            mode="adapter_only",
            destination_url="https://huggingface.co/example/synthetic-adapter",
            verified_destination=True,
        ).blockers()
        == []
    )
    assert "merged-or-quantized-export-not-implemented" in output_mode("vllm_awq_fp8").blockers()
    assert "cloud-destination-not-verified" in output_mode(verified=False).blockers()
    assert upload_adapter(output=output_mode(), artifact_url=None)["uploaded"] is False
    assert upload_adapter(output=output_mode(), artifact_url="https://bad")["uploaded"] is False


def test_lazy_runtime_injection_and_explicit_guard_before_train() -> None:
    mixture = load_dataset_mixture(MIXTURE_MANIFEST)
    runtime = FakeRuntime()
    assert train_adapter(run=ready_job(mixture), output=output_mode(), runtime=runtime) == (
        "synthetic-adapter-id"
    )
    assert runtime.calls == 1
    with pytest.raises(GuardError, match="runtime-not-injected"):
        train_adapter(run=ready_job(mixture), output=output_mode(), runtime=None)
    with pytest.raises(GuardError, match="unsloth-studio-is-forbidden"):
        assert_no_studio_dependency([ROOT / "does-not-exist"])
        # The allowlist stays tiny, but does not permit the Studio product.
        import_optional_runtime("unsloth.studio")
    assert "notebooks/cloud_unsloth_qlora_dpo.ipynb" in describe_adapter_entry_points()["colab"][0]
    assert "examples/kaggle_free_quickstart.py" in describe_adapter_entry_points()["kaggle"][0]


def test_before_after_forgetting_and_fail_closed_report_contract() -> None:
    rows = [record(row) for row in synthetic_rows()]
    held_out = [rows[2]]
    baseline = [record(synthetic_rows()[3] | {"id": "synthetic-general-baseline"})]
    report = evaluate_before_after(
        held_out=held_out,
        baseline=baseline,
        before_predict=lambda row: 0.4,
        after_predict=lambda row: 0.7,
        scorer=lambda row, prediction: prediction,
    )
    assert report.evaluation_split == "held_out"
    assert report.summary()["held_out_gain"] == pytest.approx(0.3)
    assert report.summary()["general_baseline_delta"] == pytest.approx(0.3)
    assert report.disjoint_data_verified and report.leakage_audit_passed
    failed = evaluate_before_after(
        held_out=held_out,
        baseline=baseline,
        before_predict=lambda row: 0.4,
        after_predict=lambda row: 0.7,
        scorer=lambda row, prediction: prediction,
        failed=True,
    )
    assert failed.status == "failed" and failed.reason == "evaluation-runtime-failed"
    empty = not_run_evaluation()
    assert empty.status == "not_run" and empty.before is None and empty.after is None
    with pytest.raises(ValidationError, match="unavailable-judge"):
        EvaluationReport.model_validate(
            report.model_dump()
            | {"judge": JudgeMetadata(kind="not_available", code_version="test").model_dump()}
        )
    with pytest.raises(ValidationError, match="must-state-reason"):
        EvaluationReport.model_validate(
            empty.model_dump() | {"reason": None, "created_at": datetime.now(UTC)}
        )


def test_token_budget_synthetic_and_cli_fail_safe(capsys: pytest.CaptureFixture[str]) -> None:
    tiny = [record(synthetic_rows()[0])]
    assert enforce_token_budget(tiny, TrainingConfig()) is True
    with pytest.raises(GuardError, match="tokenizer-truncation-policy-required"):
        enforce_token_budget(
            tiny,
            TrainingConfig.model_construct(max_seq_length=1, eval_steps=1, max_steps=1),
        )
    assert main(["train"]) == 2
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "not_implemented"
    assert manifest_digest(SYNTHETIC) == manifest_digest(SYNTHETIC)
    assert rows_fingerprint(tiny[0].model_dump(mode="json")) == rows_fingerprint(
        tiny[0].model_dump(mode="json")
    )
    assert blocked_source_name("Unsloth_Studio") == "unsloth studio"
    assert load_yaml(MIXTURE_MANIFEST)["evaluation"]["held_out_manifest"].startswith("cloud://")
