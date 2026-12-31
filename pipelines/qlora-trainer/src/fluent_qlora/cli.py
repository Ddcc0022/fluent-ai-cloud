"""Import-safe command line: preflight reports a plan and never trains in this scaffold."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from .adapters import preflight_adapter
from .config import TrainingConfig
from .guards import ComputePlan
from .manifests import load_dataset_mixture, make_training_plan


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["preflight", "train", "evaluate", "export"])
    parser.add_argument("--model", default="Qwen/Qwen3-8B")
    parser.add_argument("--surface", choices=["colab_free", "kaggle_free"], default="colab_free")
    parser.add_argument(
        "--manifest-dir",
        type=Path,
        default=Path(__file__).resolve().parents[2] / "manifests",
    )
    parser.add_argument("--confirm-free-tier", action="store_true")
    parser.add_argument("--allow-train", action="store_true")
    return parser


def _preflight(args: argparse.Namespace) -> dict[str, object]:
    manifests_path = args.manifest_dir
    manifests = make_training_plan(
        model_manifest=manifests_path / "allowlisted_models.yaml",
        mixture_manifest=manifests_path / "dataset-mixture.yaml",
        model_id=args.model,
    )
    mixture = load_dataset_mixture(manifests_path / "dataset-mixture.yaml")
    config = TrainingConfig(model_id=args.model)
    plan = ComputePlan(
        surface=args.surface,
        free_tier_confirmed=bool(args.confirm_free_tier),
        explicit_train_requested=bool(args.allow_train),
        gpu_vram_gb=16,
        available_ram_gb=32,
    )
    return {
        **preflight_adapter(config=config, mixture=mixture, compute=plan),
        "allowlist": manifests.model_allowlist,
        "unverified_models": list(manifests.unverified_models),
        "slices": {recipe.name: recipe.share for recipe in mixture.recipes},
    }


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv if argv is not None else [])
    if args.command == "preflight":
        print(json.dumps(_preflight(args), indent=2, sort_keys=True))
        return 0
    print(
        json.dumps(
            {
                "status": "not_implemented",
                "reason": "no approved free-cloud runtime or verified training dataset",
            }
        )
    )
    return 2


def preflight_main() -> int:
    return main(sys.argv[1:])


def train_main() -> int:
    return main(["train", *sys.argv[1:]])


def evaluate_main() -> int:
    return main(["evaluate", *sys.argv[1:]])


def export_main() -> int:
    return main(["export", *sys.argv[1:]])


__all__ = ["export_main", "evaluate_main", "main", "preflight_main", "train_main"]


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
