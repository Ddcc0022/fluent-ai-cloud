"""Read the explicit Prompt 3 manifest. It is deliberately not a source downloader."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from harvest_shared.stream import LEGACY_FILE_SUFFIX

DEFAULT_MANIFEST = Path(__file__).with_name("sources_manifest.yaml")


def load_manifest(path: Path = DEFAULT_MANIFEST) -> dict[str, Any]:
    with path.open(encoding="utf-8") as handle:
        value = yaml.safe_load(handle)
    validate_manifest(value)
    return value


def validate_manifest(value: dict[str, Any]) -> None:
    if value.get("datasets_min_version") != ">=4.0.0":
        raise ValueError("manifest must require datasets >=4.0.0")
    if value.get("no_legacy_dataset_scripts") is not True:
        raise ValueError("legacy dataset scripts must be disallowed")
    if "sources" in value:
        for source in value["sources"]:
            if str(source.get("repo_id", "")).endswith(".py"):
                raise ValueError("repository scripts cannot be declared as sources")
            if not source.get("files") or any(
                str(path).lower().endswith(LEGACY_FILE_SUFFIX) for path in source["files"]
            ):
                raise ValueError("live source must select explicit Parquet/JSONL files")
            if not source.get("revision") or not source.get("upstream_license"):
                raise ValueError("live source must pin a revision and reviewed license")
        return
    groups = value.get("groups", {})
    if not {"commercial_safe", "verify_commercial"} <= groups.keys():
        raise ValueError("license groups must be separated")
    for group in groups.values():
        for source in group:
            if str(source.get("repo_id", "")).endswith(".py"):
                raise ValueError("repository scripts cannot be declared as sources")
            for pattern in source.get("input_files", []):
                if str(pattern).lower().endswith(LEGACY_FILE_SUFFIX):
                    raise ValueError("legacy .py dataset scripts are blocked")
            if source.get("network") == "hf" and not source.get("input_files"):
                raise ValueError(
                    "HF access must name Parquet/JSONL files instead of a Hub dataset config"
                )
