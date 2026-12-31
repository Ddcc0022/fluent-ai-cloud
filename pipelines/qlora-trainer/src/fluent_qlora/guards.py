"""Cloud-only execution and resource guards. This module never resolves a dataset."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .config import DatasetMixture, ManifestLicense
from .license_guard import public_https_url

ExecutionSurface = Literal["colab_free", "kaggle_free"]


class ComputePlan(BaseModel):
    model_config = ConfigDict(frozen=True, strict=True, extra="forbid")

    surface: ExecutionSurface
    gpu: Literal["T4"] = "T4"
    free_tier_confirmed: bool = False
    explicit_train_requested: bool = False
    incremental_cost_cap_usd: float = Field(default=0, ge=0, le=0)
    gpu_vram_gb: float = Field(default=0, ge=0, le=16)
    peak_ram_gb: float = Field(default=0, ge=0, le=32)
    available_ram_gb: float = Field(default=0, ge=0, le=32)
    ram_headroom_gb: float = Field(default=1, ge=0)
    wall_clock_spent_minutes: int = Field(default=0, ge=0)
    wall_clock_cap_minutes: int = Field(default=60, gt=0, le=180)
    peak_disk_gb: float = Field(default=0, ge=0)
    disk_cap_gb: float = Field(default=20, gt=0, le=20)
    disk_headroom_gb: float = Field(default=2, ge=0)
    free_space_gb: float = Field(default=0, ge=0)
    retries: int = Field(default=0, ge=0)

    @model_validator(mode="after")
    def free_caps(self) -> ComputePlan:
        if self.incremental_cost_cap_usd != 0:
            raise ValueError("incremental-paygo-budget-must-be-zero")
        if self.disk_cap_gb > 20:
            raise ValueError("temporary-cloud-disk-cap-must-not-exceed-20gb")
        if self.wall_clock_cap_minutes > 180:
            raise ValueError("temporary-cloud-session-cap-must-not-exceed-180-minutes")
        return self

    def blockers(self) -> list[str]:
        problems: list[str] = []
        if not self.free_tier_confirmed:
            problems.append("free-tier-not-confirmed")
        if not self.explicit_train_requested:
            problems.append("explicit-train-request-missing")
        if self.peak_ram_gb <= 0 or self.peak_ram_gb + self.ram_headroom_gb > self.available_ram_gb:
            problems.append("ram-headroom-exceeded")
        if self.peak_ram_gb > 32 or self.available_ram_gb > 32:
            problems.append("ram-profile-exceeds-cloud-tier")
        if self.peak_disk_gb <= 0:
            problems.append("disk-budget-exceeded")
        elif self.peak_disk_gb + self.disk_headroom_gb > self.disk_cap_gb:
            problems.append("disk-budget-exceeded")
        if self.free_space_gb < self.peak_disk_gb + self.disk_headroom_gb:
            problems.append("free-cloud-disk-unavailable")
        if self.wall_clock_spent_minutes >= self.wall_clock_cap_minutes:
            problems.append("session-wall-clock-exhausted")
        if self.retries > 2:
            problems.append("retry-budget-exhausted")
        return problems

    def assert_can_start(self) -> None:
        problems = self.blockers()
        if problems:
            raise GuardError(problems)


class TrainingJob(ComputePlan):
    """Explicit go/no-go for a future cloud training process, not a job submission."""

    model_id: str
    training_license: ManifestLicense
    dataset_mixture: DatasetMixture
    payload_available: bool = False

    def blockers(self) -> list[str]:
        problems = super().blockers()
        problems.extend(self.training_license.training_blockers())
        evaluation_blockers = self.dataset_mixture.evaluation.training_blockers()
        if evaluation_blockers:
            problems.extend(f"evaluation-{item}" for item in evaluation_blockers)
        for recipe in self.dataset_mixture.recipes:
            problems.extend(f"{recipe.name}-{item}" for item in recipe.training_blockers())
        if not self.payload_available:
            problems.append("reviewed-streaming-dataset-not-resolved")
        return problems


class GuardError(RuntimeError):
    """A bounded, actionable failure rather than a traceback from a half-run job."""

    def __init__(self, codes: list[str]):
        self.codes = tuple(dict.fromkeys(codes))
        super().__init__("training-guard: " + ", ".join(self.codes))


class OutputMode(BaseModel):
    model_config = ConfigDict(frozen=True, strict=True, extra="forbid")

    mode: Literal["adapter_only", "merged_local_transformers_only", "vllm_awq_fp8", "gguf_mlc"]
    destination_url: str
    verified_destination: bool = False

    @field_validator("destination_url")
    @classmethod
    def validate_destination_url(cls, value: str) -> str:
        if not public_https_url(value):
            raise ValueError("export-destination-must-be-a-public-https-url")
        return value

    def blockers(self) -> list[str]:
        problems: list[str] = []
        if self.mode != "adapter_only":
            problems.append("merged-or-quantized-export-not-implemented")
        if not self.verified_destination:
            problems.append("cloud-destination-not-verified")
        return problems


def free_cloud_space_gb(path: Path) -> float:
    """Measure the *cloud* runtime's scratch disk before it is used, never create data."""

    return shutil.disk_usage(path).free / (1024**3)


__all__ = ["GuardError", "ComputePlan", "OutputMode", "TrainingJob", "free_cloud_space_gb"]
