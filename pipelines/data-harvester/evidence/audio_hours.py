"""Measure open audio hours from public datasets-server metadata (no audio download).

For YODAS v3 the per-language `*_metadata` configs expose a `length` column (ms).
The datasets-server `/statistics` endpoint returns its mean per config, so total
hours = sum(mean_ms * num_rows / 1000 / 3600). This is an *upstream metadata
estimate*, not a stored total; configs whose statistics are unavailable are listed.
"""
from __future__ import annotations

import argparse
import json
import urllib.parse
import urllib.request
from typing import Any

API = "https://datasets-server.huggingface.co"


def _get(url: str, timeout: int = 30) -> dict[str, Any]:
    request = urllib.request.Request(url, headers={"User-Agent": "FluentAI-audio-hours/1.0"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def measure_yodas(dataset: str = "espnet/yodas3.1") -> dict[str, Any]:
    size = _get(f"{API}/size?dataset={urllib.parse.quote(dataset, safe='/')}")
    configs = size.get("size", {}).get("configs", [])
    total_ms = 0.0
    counted = 0
    missing: list[str] = []
    rows_counted = 0
    for config in configs:
        name = config.get("config", "")
        rows = int(config.get("num_rows") or 0)
        if not name.endswith("_metadata") or rows == 0:
            continue
        try:
            stats = _get(f"{API}/statistics?dataset={urllib.parse.quote(dataset, safe='/')}"
                         f"&config={urllib.parse.quote(name)}&split=train")
        except Exception:
            missing.append(name)
            continue
        entries = stats.get("statistics", [])
        entry = next((s for s in entries if s.get("column_name") == "length"), None)
        mean = (entry or {}).get("column_statistics", {}).get("mean")
        if not isinstance(mean, (int, float)) or mean < 0:
            missing.append(name)
            continue
        total_ms += float(mean) * rows
        rows_counted += rows
        counted += 1
    return {
        "dataset": dataset,
        "configs_counted": counted,
        "configs_missing": len(missing),
        "rows_counted": rows_counted,
        "estimated_hours": round(total_ms / 1000 / 3600, 1),
        "note": "Estimated from datasets-server length statistics (ms); not a stored total.",
    }




def build_audio_hours_report(output: str | None = None) -> dict[str, Any]:
    """Emit a compact, provenance-tagged audio-hours measurement document."""
    from datetime import UTC, datetime
    from pathlib import Path

    yodas = measure_yodas()
    caveat = (
        "The YODAS datasets-server metadata exposes about 4.07M rows (~1.07k hours); "
        "the 1.1M-hour figure is the upstream paper claim, not what the public metadata shows."
    )
    report = {
        "schema_version": 1,
        "generated_at": datetime.now(UTC).isoformat(),
        "note": ("Estimated audio hours from public datasets-server statistics only; "
                 "not a stored total."),
        "measurements": [yodas],
        "claimed_by_spec": {
            "yodas_v3_hours": 1100000,
            "total_audio_hours": 2185056,
            "commercial_safe_audio_hours": 2083356,
        },
        "caveat": caveat,
    }
    if output:
        body = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
        Path(output).write_text(body, encoding="utf-8")
    return report

def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", default="espnet/yodas3.1")
    parser.add_argument("--output", default="")
    args = parser.parse_args()
    if args.output:
        print(json.dumps(build_audio_hours_report(args.output), ensure_ascii=False))
    else:
        print(json.dumps(measure_yodas(args.dataset), ensure_ascii=False))


if __name__ == "__main__":
    main()
