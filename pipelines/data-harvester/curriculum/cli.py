"""CLI contract from Prompt 2. The scaffold has no provisioned source connector or cloud keys."""

from __future__ import annotations

import json
import sys
from dataclasses import asdict, dataclass

import typer

from harvest_shared.writer import RowWriter

from .sources import BLOCKED, SOURCES

app = typer.Typer(add_completion=False, no_args_is_help=True)


@dataclass
class RunResult:
    source: str
    requested_limit: int
    emitted: int
    rejected: dict[str, int]


def _validate(source: str, limit: int) -> int:
    if source in BLOCKED:
        raise typer.BadParameter("hard-blocked source; no scraping/download connector exists")
    if source not in SOURCES:
        raise typer.BadParameter(f"unknown source; choose from {', '.join(SOURCES)}")
    if limit < 0:
        raise typer.BadParameter("--limit must be nonnegative")
    return limit


def run_source(source: str, limit: int, rows: list[dict] | None = None) -> RunResult:
    """Gate rows from a caller-bound cloud iterator; None means no live connector is bound."""
    limit = _validate(source, limit)
    if rows is None:
        return RunResult(source=source, requested_limit=limit, emitted=0, rejected={})
    if len(rows) > limit:
        raise ValueError("connector exceeded the requested bounded row limit")
    illegal = [
        row
        for row in rows
        if row.get("license_tier") != "commercial_safe" or row.get("commercial_safe") is not True
    ]
    if illegal:
        raise ValueError(f"source {source!r} lacks an unambiguous commercial_safe license")
    writer = RowWriter(max_fingerprints=limit or 1)
    for row in rows:
        text = row.get("text")
        if isinstance(text, str):
            writer.accept(row, text)
    return RunResult(
        source=source,
        requested_limit=limit,
        emitted=writer.emitted,
        rejected={reason.value: count for reason, count in writer.rejected.items()},
    )


@app.callback(invoke_without_command=True)
def command(
    source: str = typer.Option(..., "--source", help="Declared curriculum source name"),
    limit: int = typer.Option(20, "--limit", min=0, help="Bounded source rows to read"),
    commercial_only: bool = typer.Option(
        False, "--commercial-only/--no-commercial-only", help="Do not emit non-commercial rows"
    ),
) -> None:
    """Validate the bounded source request; this binary contains no live source fetcher."""
    # A caller-bound cloud connector passes its bounded iterator through run_source().
    result = run_source(source, limit, None)
    typer.echo(json.dumps(asdict(result), sort_keys=True))


@app.command("manifest")
def manifest() -> None:
    """Show the declared registry, including sources requiring license or access review."""
    typer.echo(
        json.dumps({key: asdict(value) for key, value in SOURCES.items()}, indent=2, sort_keys=True)
    )


def main() -> None:
    command()


if __name__ == "__main__":
    sys.exit(main())
