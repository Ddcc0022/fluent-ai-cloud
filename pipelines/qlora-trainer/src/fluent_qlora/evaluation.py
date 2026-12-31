"""Evaluation report contract. The scaffold produces no real model scores."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class MetricValue(BaseModel):
    model_config = ConfigDict(frozen=True, strict=True, extra="forbid")

    higher_is_better: bool = True
    value: float | None = None
    sample_count: int = Field(default=0, ge=0)
    notes: str = Field(default="", max_length=500)


class ScoreSummary(BaseModel):
    model_config = ConfigDict(frozen=True, strict=True, extra="forbid")

    domain_metric: float = Field(ge=0, le=1)
    general_baseline_metric: float = Field(default=0.5, ge=0, le=1)
    rows: int = Field(ge=1)


class JudgeMetadata(BaseModel):
    """Do not let an unavailable judge masquerade as a genuine held-out score."""

    model_config = ConfigDict(frozen=True, strict=True, extra="forbid")

    kind: Literal["deterministic", "human", "model", "not_available"]
    model_id: str | None = None
    revision: str | None = None
    license: str | None = None
    license_source_url: str | None = None
    validated_on: str | None = None
    code_version: str

    @model_validator(mode="after")
    def validate_model_judge(self) -> JudgeMetadata:
        if self.kind == "model":
            if not all(
                (
                    self.model_id,
                    self.revision,
                    self.license,
                    self.license_source_url,
                    self.validated_on,
                )
            ):
                raise ValueError("model-judge-requires-pinned-and-licensed-provenance")
        return self


class TrainingReport(BaseModel):
    """A measured outcome whenever a runtime actually produces one."""

    model_config = ConfigDict(frozen=True, strict=True, extra="forbid")

    status: Literal["trained", "not_run", "failed"]
    model_id: str
    base_revision: str
    adapter_revision: str | None
    config_digest: str
    dataset_manifest_digest: str
    evaluation_split: Literal["held_out"]
    elapsed_seconds: float = Field(default=0, ge=0)
    peak_vram_gb: float | None = Field(default=None, ge=0, le=16)
    failure_code: str | None = None
    failure_detail: str | None = Field(default=None, max_length=1000)
    cloud_artifact_url: str | None = None
    code_commit: str
    created_at: datetime

    @model_validator(mode="after")
    def validate_measured_result(self) -> TrainingReport:
        if self.status == "trained" and not (self.adapter_revision and self.cloud_artifact_url):
            raise ValueError("trained-report-requires-adapter-and-cloud-artifact")
        if self.status == "failed" and not self.failure_code:
            raise ValueError("failed-report-requires-failure-code")
        return self


class MetricDelta(BaseModel):
    model_config = ConfigDict(frozen=True, strict=True, extra="forbid")

    higher_is_better: bool
    before: float
    after: float

    @property
    def delta(self) -> float:
        return self.after - self.before

    @property
    def regression(self) -> float:
        return max(0.0, -self.delta if self.higher_is_better else self.delta)


class EvaluationReport(BaseModel):
    """Before/after, held-out evaluation and explicit catastrophic-forgetting tracking."""

    model_config = ConfigDict(frozen=True, strict=True, extra="forbid")

    status: Literal["evaluated", "not_run", "failed"]
    reason: str | None = None
    evaluation_split: Literal["held_out"] = "held_out"
    held_out_manifest_id: str | None = None
    held_out_manifest_sha256: str | None = None
    forgetting_baseline_manifest_id: str | None = None
    forgetting_baseline_manifest_sha256: str | None = None
    disjoint_data_verified: bool = False
    leakage_audit_passed: bool = False
    judge: JudgeMetadata
    before: ScoreSummary | None = None
    after: ScoreSummary | None = None
    forgetting: MetricValue | None = None
    metrics: dict[str, MetricValue] = Field(default_factory=dict)
    code_commit: str
    created_at: datetime

    @model_validator(mode="after")
    def validate_evidence(self) -> EvaluationReport:
        has_scores = self.before is not None and self.after is not None
        has_baseline = self.forgetting is not None
        has_names = bool(
            self.held_out_manifest_id
            and self.forgetting_baseline_manifest_id
            and self.held_out_manifest_sha256
            and self.forgetting_baseline_manifest_sha256
        )
        if self.status == "evaluated":
            if self.judge.kind == "not_available":
                raise ValueError("unavailable-judge-cannot-report-evaluated")
            if not (has_scores and has_baseline and has_names):
                raise ValueError("evaluated-report-requires-held-out-and-forgetting-evidence")
            if not (self.disjoint_data_verified and self.leakage_audit_passed):
                raise ValueError("evaluated-report-requires-data-integrity-evidence")
        elif self.status in {"not_run", "failed"} and not self.reason:
            raise ValueError("unrun-or-failed-report-must-state-reason")
        return self

    def summary(self) -> dict[str, float | str]:
        """Lossless summary; negative general-baseline delta reveals regressions."""

        result: dict[str, float | str] = {"status": self.status}
        if self.before is not None and self.after is not None:
            result["held_out_before"] = self.before.domain_metric
            result["held_out_after"] = self.after.domain_metric
            result["held_out_gain"] = self.after.domain_metric - self.before.domain_metric
            result["general_baseline_before"] = self.before.general_baseline_metric
            result["general_baseline_after"] = self.after.general_baseline_metric
            result["general_baseline_delta"] = (
                self.after.general_baseline_metric - self.before.general_baseline_metric
            )
        return result


__all__ = [
    "EvaluationReport",
    "JudgeMetadata",
    "MetricDelta",
    "MetricValue",
    "ScoreSummary",
    "TrainingReport",
]
