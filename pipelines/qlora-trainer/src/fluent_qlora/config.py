"""Typed validation for the cloud-only QLoRA training scaffold."""

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .license_guard import LicenseMetadata, blocked_source_name


class TrainingConfig(BaseModel):
    """The explicit one-line QLoRA configuration from the brief."""

    model_config = ConfigDict(frozen=True, strict=True)

    model_id: str = "Qwen/Qwen3-8B"
    max_seq_length: int = Field(default=4096, ge=4096, le=4096)
    lora_r: int = Field(default=16, ge=16, le=16)
    lora_alpha: int = Field(default=32, ge=32, le=32)
    quantization: str = "4-bit"
    use_gradient_checkpointing: str = "unsloth"
    max_steps: int = Field(default=30, ge=1, le=1000)
    eval_steps: int = Field(default=15, ge=1, le=1000)
    wall_clock_cap_minutes: int = Field(default=60, ge=1, le=180)
    billable_budget_usd: float = Field(default=0, ge=0, le=0)
    free_tier_required: bool = True

    @model_validator(mode="after")
    def validate_hardwired_policy(self) -> "TrainingConfig":
        if blocked_source_name(self.model_id):
            raise ValueError("blocked-model-is-never-allowlisted")
        if self.quantization != "4-bit":
            raise ValueError("qlora-quantization-must-be-4-bit")
        if self.use_gradient_checkpointing != "unsloth":
            raise ValueError("gradient-checkpointing-must-use-unsloth")
        if not self.free_tier_required:
            raise ValueError("free-tier-required")
        if self.eval_steps > self.max_steps:
            raise ValueError("eval-steps-must-fit-inside-run")
        return self

    def to_bruteforce_kwargs(self) -> dict[str, object]:
        return {
            "max_seq_length": self.max_seq_length,
            "lora_r": self.lora_r,
            "lora_alpha": self.lora_alpha,
            "quantization": self.quantization,
            "use_gradient_checkpointing": self.use_gradient_checkpointing,
        }


class TrainingPlan(TrainingConfig):
    """A contract copied from the manifest, with no downloads performed."""

    datasets: list["DatasetRecipe"] = Field(min_length=1)
    frozen_base_model: bool = True

    @model_validator(mode="after")
    def validate_frozen_base(self) -> "TrainingPlan":
        if not self.frozen_base_model:
            raise ValueError("base-model-must-remain-frozen")
        return self


class ManifestLicense(LicenseMetadata):
    """The six licensing fields required on every source record."""

    rights_verified: bool = False


class DatasetRecipe(ManifestLicense):
    name: str
    share: float = Field(gt=0, le=1)
    dataset_id: str
    revision: str
    split: str

    def training_blockers(self) -> list[str]:
        problems = super().training_blockers()
        if self.license_tier != "commercial_safe" or not self.commercial_safe:
            problems.append("license-not-commercial-safe")
        return problems


class EvaluationSpec(ManifestLicense):
    held_out_manifest: str
    forgetting_baseline_manifest: str
    require_disjoint_hashes: bool = True
    require_license_verified_before_resolving: bool = True

    def training_blockers(self) -> list[str]:
        problems = super().training_blockers()
        if self.license_tier != "commercial_safe" or not self.commercial_safe:
            problems.append("license-not-commercial-safe")
        return problems


class DatasetMixture(BaseModel):
    recipes: list[DatasetRecipe] = Field(min_length=1)
    evaluation: EvaluationSpec

    @model_validator(mode="after")
    def check_shares_and_names(self) -> "DatasetMixture":
        if not self.recipes:
            raise ValueError("empty-training-mixture")
        if abs(sum(item.share for item in self.recipes) - 1.0) > 1e-6:
            raise ValueError("training-mixture-must-total-1.0")
        names = [item.name for item in self.recipes]
        if len(set(names)) != len(names):
            raise ValueError("training-mixture-names-are-not-unique")
        return self


__all__ = [
    "DatasetMixture",
    "DatasetRecipe",
    "EvaluationSpec",
    "ManifestLicense",
    "TrainingConfig",
    "TrainingPlan",
]
