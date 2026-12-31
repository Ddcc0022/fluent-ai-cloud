"""Manifest validation and deterministic fingerprints; performs zero network I/O."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .config import DatasetMixture, TrainingPlan
from .license_guard import DatasetRecord, blocked_source_name, verified_commercial_license

_SHA40 = r"^[a-f0-9]{40}$"


class ManifestError(ValueError):
    """A deterministic preflight failure with stable machine-readable codes."""

    def __init__(self, code: str, message: str):
        self.code = code
        super().__init__(f"{code}: {message}")


class ModelPolicy(BaseModel):
    model_config = ConfigDict(frozen=True, strict=True, extra="forbid")

    model_id: str
    license: str
    license_source: str
    revision: str = Field(pattern=_SHA40)
    status: str
    approval_required: bool = True
    license_verified_on: str | None = None
    verified_by: str | None = None
    commercial_safe: bool
    training_eligible: bool
    rams_gb_note: str

    @field_validator("model_id")
    @classmethod
    def validate_model_id(cls, value: str) -> str:
        if value.count("/") != 1 or not all(part.strip() for part in value.split("/")):
            raise ValueError("model-id-must-use-hugging-face-owner/name")
        return value

    @model_validator(mode="after")
    def validate_policy(self) -> ModelPolicy:
        if blocked_source_name(self.model_id):
            raise ValueError("blocked-model-is-never-allowlisted")
        if (
            self.commercial_safe,
            self.license_verified_on,
            self.verified_by,
            self.training_eligible,
        ) != (True, None, None, False):
            # This checked-in classifier must not silently select a model for paid use.
            raise ValueError("shipped-scaffold-model-must-remain-unapproved")
        if self.commercial_safe and not verified_commercial_license(self.license):
            raise ValueError("model-license-not-a-reviewed-commercial-expression")
        if not self.license_source.startswith("https://"):
            raise ValueError("model-license-source-must-be-public-https")
        return self


class AllowlistedModels(BaseModel):
    model_config = ConfigDict(frozen=True, strict=True, extra="forbid")

    models: list[ModelPolicy] = Field(min_length=1)
    training_defaults: dict[str, Any]

    @model_validator(mode="after")
    def validate_unique_models(self) -> AllowlistedModels:
        ids = [item.model_id for item in self.models]
        if not ids or len(set(ids)) != len(ids):
            raise ValueError("allowlist-must-have-unique-models")
        return self


class TrainingManifests(BaseModel):
    model_config = ConfigDict(frozen=True, strict=True, extra="forbid")

    model_allowlist: list[str]
    unverified_models: tuple[str, ...]
    verified_models: tuple[str, ...]
    readiness_blockers: tuple[str, ...]


def load_yaml(path: Path) -> dict[str, Any]:
    """Parse the constrained artifact YAML without a YAML loader dependency.

    These manifests are deliberately flat mappings whose files live inside a git repository;
    no user input or network content is ever parsed by this path.
    """

    lines = [
        line.rstrip()
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]
    sections = {"recipes", "models", "training_defaults", "evaluation"}
    root: dict[str, Any] = {}
    section: list[dict[str, Any]] | dict[str, Any] | None = None
    item: dict[str, Any] | None = None
    for number, line in enumerate(lines, 1):
        if not line.startswith(" "):
            key, separator, rest = line.partition(":")
            if not separator:
                raise ManifestError("invalid-yaml", f"line {number} in {path}")
            if rest.strip():
                root[key] = _scalar(rest.strip())
                section = None
                item = None
            elif key in sections:
                section = [] if key in {"recipes", "models"} else {}
                root[key] = section
                item = None
            else:
                raise ManifestError("invalid-yaml", f"unsupported section {key} on line {number}")
            continue
        if section is None:
            raise ManifestError("invalid-yaml", f"unexpected indentation on line {number}")
        stripped = line.strip()
        if stripped.startswith("- ") and isinstance(section, list):
            item = {}
            section.append(item)
            stripped = stripped[2:]
        if item is not None and ":" in stripped and section and isinstance(section, list):
            key, _, rest = stripped.partition(":")
            if not rest.strip():
                raise ManifestError("invalid-yaml", f"missing value on line {number}")
            item[key] = _scalar(rest.strip())
        elif isinstance(section, dict) and ":" in stripped:
            key, _, rest = stripped.partition(":")
            if not rest.strip():
                raise ManifestError("invalid-yaml", f"missing value on line {number}")
            section[key] = _scalar(rest.strip())
        else:
            raise ManifestError("invalid-yaml", f"unexpected mapping on line {number}")
    if not root:
        raise ManifestError("invalid-yaml", f"empty mapping in {path}")
    return root


def _scalar(value: str) -> str | float | bool | None:
    if value in {"null", "~"}:
        return None
    if value == "true":
        return True
    if value == "false":
        return False
    if value.startswith('"') and value.endswith('"'):
        return json.loads(value)
    if len(value) == 40 and all(char in "0123456789abcdef" for char in value.casefold()):
        return value
    try:
        return float(value) if "." in value else int(value)
    except ValueError:
        return value


def load_model_allowlist(path: Path) -> AllowlistedModels:
    return AllowlistedModels.model_validate(load_yaml(path))


def load_dataset_mixture(path: Path) -> DatasetMixture:
    return DatasetMixture.model_validate(load_yaml(path))


def load_synthetic_records(path: Path) -> tuple[DatasetRecord, ...]:
    data = load_yaml(path)
    records = data.get("records")
    if not isinstance(records, list):
        raise ManifestError("invalid-record-list", f"expected records in {path}")
    return tuple(DatasetRecord.model_validate(row) for row in records)


def validate_record_set(records: list[dict[str, Any]]) -> tuple[DatasetRecord, ...]:
    """Reject a malformed batch before the future streamer allocates a training shard."""

    if not records:
        raise ManifestError("empty-record-list", "a training shard cannot be empty")
    return tuple(DatasetRecord.model_validate(row) for row in records)


def make_training_plan(
    *, model_manifest: Path, mixture_manifest: Path, model_id: str = "Qwen/Qwen3-8B"
) -> TrainingManifests:
    """Allowlist and strict config; do not run it or resolve its remote references."""

    defs = load_model_allowlist(model_manifest)
    if model_id not in {item.model_id for item in defs.models}:
        if blocked_source_name(model_id):
            raise ManifestError("blocked-model-is-never-allowlisted", model_id)
        raise ManifestError("model-not-allowlisted", model_id)
    mixture = load_dataset_mixture(mixture_manifest)
    plan = TrainingPlan.model_validate(
        {**defs.training_defaults, "model_id": model_id, "datasets": mixture.recipes}
    )
    policy = next(item for item in defs.models if item.model_id == plan.model_id)
    if not policy.commercial_safe:
        raise ManifestError("model-not-commercial-safe", plan.model_id)
    if not {recipe.name for recipe in plan.datasets} == {
        "conversation",
        "grammar_writing",
        "socratic",
        "tools_rubric",
    }:
        raise ManifestError("mixture-requires-the-four-prompt-9-recipes", str(plan.datasets))
    readiness_blockers: list[str] = []
    for recipe in mixture.recipes:
        readiness_blockers.extend(recipe.training_blockers())
    readiness_blockers.extend(mixture.evaluation.training_blockers())
    return TrainingManifests(
        model_allowlist=[item.model_id for item in defs.models],
        unverified_models=tuple(
            item.model_id
            for item in defs.models
            if not item.verified_by or not item.license_verified_on or not item.training_eligible
        ),
        verified_models=tuple(
            item.model_id
            for item in defs.models
            if item.verified_by
            and item.license_verified_on
            and item.training_eligible
            and item.commercial_safe
        ),
        readiness_blockers=tuple(dict.fromkeys(readiness_blockers)),
    )


def manifest_digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def rows_fingerprint(rows: list[dict[str, Any]]) -> str:
    canonical = json.dumps(rows, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


__all__ = [
    "AllowlistedModels",
    "ManifestError",
    "ModelPolicy",
    "TrainingManifests",
    "load_dataset_mixture",
    "load_model_allowlist",
    "load_synthetic_records",
    "load_yaml",
    "make_training_plan",
    "manifest_digest",
    "rows_fingerprint",
]
