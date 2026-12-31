"""CLI contract for Prompt 3. The no-network scaffold does not fetch a corpus."""

from __future__ import annotations

import json
import sys

import typer

from .manifest import load_manifest

app = typer.Typer(add_completion=False, no_args_is_help=True)


@app.command()
def run(
    source: str = typer.Option(..., "--source"),
    limit: int = typer.Option(100, "--limit", min=0),
    commercial_only: bool = typer.Option(False, "--commercial-only/--no-commercial-only"),
) -> None:
    manifest = load_manifest()
    names = {entry["name"] for group in manifest["groups"].values() for entry in group}
    if source not in names:
        raise typer.BadParameter(f"unknown source: {source}")
    if limit < 0:
        raise typer.BadParameter("--limit cannot be negative")
    typer.echo(
        json.dumps(
            {
                "source": source,
                "requested_limit": limit,
                "commercial_only": commercial_only,
                "emitted": 0,
                "verified_cloud_rows": 0,
                "status": "not_configured",
                "reason": "no cloud keys or streamed source bound",
            },
            sort_keys=True,
        )
    )


def main() -> None:
    app()


if __name__ == "__main__":
    sys.exit(main())
