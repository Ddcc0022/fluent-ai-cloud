"""Free Kaggle T4 adapter entry point. Safe to import; it refuses a non-cloud host."""

from pathlib import Path

from fluent_qlora.cli import main


def launch() -> int:
    if not (Path("/kaggle/input").is_dir() and Path("/kaggle/working").is_dir()):
        raise RuntimeError("Run only in a free Kaggle notebook; no local data/model staging")
    return main(["preflight", "--surface", "kaggle_free"])


if __name__ == "__main__":
    raise SystemExit(launch())
