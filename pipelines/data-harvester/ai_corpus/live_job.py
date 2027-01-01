"""Bounded real Hub stream job; cloud output only, no implicit credentials or data cache."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

from harvest_shared.checkpoint import Checkpoint, ScanCheckpoint
from harvest_shared.dedup import fingerprint
from harvest_shared.model import Destination, RejectionReason
from harvest_shared.writer import RowWriter

from .manifest import load_manifest
from .stream_processor import clean_text

ALLOWLIST = Path(__file__).with_name("live_allowlist.yaml")
HEX_REVISION = re.compile(r"^[0-9a-f]{40}$")


def checked_source(allowlist: dict[str, Any], source_id: str) -> dict[str, Any]:
    source = next((item for item in allowlist["sources"] if item["id"] == source_id), None)
    if source is None:
        raise ValueError(f"no source {source_id!r} in the narrow live allowlist")
    if not HEX_REVISION.fullmatch(source["revision"]):
        raise ValueError("live source revision must be pinned to a full Git commit")
    paths = source["files"]
    if not paths or any(path.lower().endswith(".py") for path in paths):
        raise ValueError("live source must declare non-Python data files")
    if any(path.startswith(("/", "../")) or ".." in path.split("/") for path in paths):
        raise ValueError("live source must have relative, traversal-free file paths")
    if source["format"] not in {"parquet", "jsonl"}:
        raise ValueError("only Parquet and JSONL live streams are allowed")
    if not source["upstream_license"] or not source["source_url"]:
        raise ValueError("live source lacks reviewed license/source evidence")
    return source


def upstream_card(source: dict[str, Any], hub: Any) -> str:
    """Read only the small card of the pinned revision and check the declared license family."""
    path = f"datasets/{source['repo_id']}/resolve/{source['revision']}/README.md"
    raw = hub.get_text(path, revision=source["revision"]).lower()
    expected = license_marker(source["upstream_license"])
    if expected not in raw:
        raise ValueError("upstream card license no longer agrees with the narrow allowlist")
    return raw


def license_marker(upstream_license: str) -> str:
    """Map a declared license family to the token the dataset card must contain."""
    lowered = upstream_license.lower().replace(" ", "-")
    if lowered == "mit":
        return "license: mit"
    if lowered.startswith("odc-by"):
        return "license: odc-by"
    if lowered.startswith("cc-by-sa"):
        return "creativecommons.org/licenses/by-sa"
    raise ValueError("unsupported upstream license family for the live allowlist")


def source_text(source: dict[str, Any], row: dict[str, Any]) -> tuple[str, str, str] | None:
    """Map declared columns only; never accept header, IP, or user metadata from chat corpora."""
    if source["id"] == "ultrachat_sft":
        parts = row.get(source["messages_field"])
        if not isinstance(parts, list) or not parts:
            return None
        lines: list[str] = []
        text_parts: list[str] = []
        for part in parts:
            if not isinstance(part, dict):
                return None
            role, content = part.get("role"), part.get("content")
            if role not in {"system", "user", "assistant", "tool"} or not isinstance(content, str):
                return None
            lines.append(f"{role}: {content}")
            text_parts.append(content)
        ident = hashlib.sha256("\n".join(text_parts).encode("utf-8")).hexdigest()
        return "\n".join(lines), ident, ""
    if source["id"] == "fineweb_10bt":
        text = row.get(source["text_field"])
        ident = row.get(source["source_id_field"])
        url = row.get(source["source_url_field"])
        if not isinstance(text, str) or not isinstance(ident, str):
            return None
        if not isinstance(url, str) or not url.startswith(("http://", "https://")):
            return None
        return text, ident, url
    if source["id"] == "simple_wikipedia":
        text = row.get(source["text_field"])
        title = row.get("title")
        url = row.get(source["source_url_field"])
        if not isinstance(text, str) or not isinstance(title, str):
            return None
        if not isinstance(url, str) or not url.startswith(("http://", "https://")):
            return None
        ident = f"simplewiki:{title}"
        return text, ident, url
    raise ValueError("no checked source adapter")


def bounded_source_rows(
    source: dict[str, Any], hub: Any, limit: int, seed: int = 42, buffer_size: int = 32
) -> Any:
    """Bind the pinned repo file list; never discover a script or rely on a dataset config."""
    out = hub.stream_files(
        repo_id=source["repo_id"],
        revision=source["revision"],
        files=source["files"],
        format=source["format"],
        limit=limit,
    )
    return out.shuffle(seed=seed, buffer_size=buffer_size).take(limit)


def source_metadata(source: dict[str, Any], upstream_url: str = "") -> dict[str, Any]:
    return {
        "source_name": source["source_name"],
        "source_url": upstream_url or source["source_url"],
        "license": source["license"],
        "license_tier": "commercial_safe",
        "usage_policy": source["usage_policy"],
        "commercial_safe": True,
    }


def parquet_part(rows: list[dict[str, Any]]) -> bytes:
    from io import BytesIO

    import pyarrow as pa
    import pyarrow.parquet as pq

    buf = BytesIO()
    pq.write_table(pa.Table.from_pylist(rows), buf, compression="zstd")
    return buf.getvalue()


def run_live(
    *,
    source_ids: list[str],
    limit: int,
    hub: Any,
    checkpoint_store: Any,
    commercial_only: bool,
    run_id: str = "live",
) -> dict[str, Any]:
    """Read one bounded cloud stream, retaining only public output metadata in this result.

    ``hub`` is an explicit cloud wrapper around RAM Parquet file handles in the HF file system:
    ``get_text`` obtains the pinned license card and ``stream_files`` yields rows. The wrapper's
    put is never called by this dry-export function. A separate destination runner must bind an
    authenticated repo and verify bytes before any cloud count is recorded.
    """
    allowlist = load_manifest(ALLOWLIST)
    if limit < 1 or limit > allowlist["max_rows"]:
        raise ValueError("live limit is outside the tiny verified cap")
    if not commercial_only:
        raise ValueError("production live selection requires --commercial-only")
    reports: list[dict[str, Any]] = []
    for source_id in source_ids:
        source = checked_source(allowlist, source_id)
        upstream_card(source, hub)
        writer = RowWriter(max_fingerprints=limit)
        sha = hashlib.sha256()
        manifest_rows: list[dict[str, Any]] = []
        read = 0
        cursor = None
        for row in bounded_source_rows(
            source, hub, limit, allowlist["shuffle_seed"], allowlist["shuffle_buffer_size"]
        ):
            read += 1
            selected = source_text(source, row) if isinstance(row, dict) else None
            if selected is None:
                writer.reject(RejectionReason.INVALID_LICENSE)
                continue
            text, ident, url = selected
            cleaned = clean_text(text)
            accepted = writer.accept(source_metadata(source, url), cleaned or "")
            if accepted is None:
                continue
            digest = fingerprint(cleaned)
            sha.update(digest.encode("ascii"))
            manifest_rows.append(
                {
                    "source_name": source["source_name"],
                    "source_url": source["source_url"],
                    "source_revision": source["revision"],
                    "id_sha256": hashlib.sha256(ident.encode("utf-8")).hexdigest(),
                    "content_sha256": digest,
                }
            )
            cursor = ident
        checkpoint = Checkpoint(Destination.HF, f"{run_id}-{source_id}", checkpoint_store)
        checkpoint.state = ScanCheckpoint(
            cursor=cursor,
            processed=checkpoint.state.processed + read,
            rejected=writer.rejected,
            seen=[*checkpoint.state.seen, *writer.dedup.seen],
            done=True,
        )
        checkpoint.save()
        if len(manifest_rows) != len(writer.dedup.seen):
            raise ValueError("row accounting failed; no output commit requested")
        reports.append(
            {
                "source_id": source_id,
                "repo_id": source["repo_id"],
                "revision": source["revision"],
                "files": source["files"],
                "license_fields": source_metadata(source),
                "upstream_license": source["upstream_license"],
                "upstream_card_checked": True,
                "rows_read": read,
                "rows_emitted": len(manifest_rows),
                "rows_cloud_verified": 0,
                "rejections": {key.value: count for key, count in writer.rejected.items()},
                "checkpoint_committed": True,
                "dedup_window": len(writer.dedup.seen),
                "sha256_of_content_digests": sha.hexdigest(),
            }
        )
    return {
        "run_id": run_id,
        "sources": reports,
        "exported_rows": 0,
        "cloud_rows_verified": 0,
        "note": "No authenticated cloud destination was provided; no output objects were uploaded.",
    }


def cloud_read_smoke(*, source_id: str, limit: int, commercial_only: bool) -> dict[str, Any]:
    """Use only public, pinned HTTPS Parquet streams; emit a metadata-only report, no artifacts.

    RAM files are bounded to a single file and at most ``max_rows`` rows. This does not upload
    output and does not constitute a cloud-verified count. No secret is required for public HF.
    """
    allowlist = load_manifest(ALLOWLIST)
    if limit < 1 or limit > allowlist["max_rows"] or not commercial_only:
        raise ValueError("use a positive limit <= 20 with --commercial-only for this smoke")
    source = checked_source(allowlist, source_id)
    import httpx
    from datasets import load_dataset

    revision = source["revision"]
    base = f"https://huggingface.co/datasets/{source['repo_id']}/resolve/{revision}/"
    card = httpx.get(f"{base}README.md", follow_redirects=True, timeout=30)
    card.raise_for_status()
    expected = license_marker(source["upstream_license"])
    if expected not in card.text.lower():
        raise ValueError("pinned upstream card license no longer matches the allowlist")
    paths = [base + path for path in source["files"]]
    if any(not path.startswith(base) or path.endswith(".py") for path in paths):
        raise ValueError("declared upstream path escaped the pinned HTTPS dataset snapshot")
    # datasets' own Parquet loader reads row groups on demand over an upstream open file handle.
    stream = load_dataset(
        "parquet",
        data_files={"train": paths},
        split="train",
        streaming=True,
        trust_remote_code=False,
    )
    batch = stream.shuffle(
        seed=allowlist["shuffle_seed"], buffer_size=allowlist["shuffle_buffer_size"]
    ).take(limit)
    writer = RowWriter(max_fingerprints=limit)
    sha = hashlib.sha256()
    read = 0
    for raw in batch:
        read += 1
        row = dict(raw)
        selected = source_text(source, row)
        if selected is None:
            writer.reject(RejectionReason.INVALID_LICENSE)
            continue
        text, _, url = selected
        accepted = writer.accept(source_metadata(source, url), clean_text(text) or "")
        if accepted is None:
            continue
        sha.update(fingerprint(clean_text(text) or "").encode("ascii"))
    return {
        "mode": "read-only-public-smoke",
        "source_id": source_id,
        "repo_id": source["repo_id"],
        "revision": revision,
        "files": source["files"],
        "license_fields": source_metadata(source),
        "rows_read": read,
        "rows_emitted": writer.emitted,
        "rejections": {k.value: v for k, v in writer.rejected.items()},
        "digest_of_emitted_hashes": sha.hexdigest(),
        "cloud_rows_verified": 0,
        "note": "Metadata-only read smoke; zero cloud output objects uploaded or inspected.",
    }


def job_main() -> None:
    """Fail closed in an unconfigured runner instead of discovering datasets or local output."""
    raise RuntimeError(
        "cloud job needs explicit authenticated Hub RAM-stream and destination adapters; "
        "no credential or download fallback is available"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Bounded public HF Parquet read smoke")
    parser.add_argument("--source", required=True)
    parser.add_argument("--limit", type=int, required=True)
    parser.add_argument("--commercial-only", action="store_true")
    args = parser.parse_args()
    try:
        print(
            report_json(
                cloud_read_smoke(
                    source_id=args.source, limit=args.limit, commercial_only=args.commercial_only
                )
            ),
            end="",
        )
    except Exception as exc:
        print(json.dumps({"status": "blocked", "error": str(exc)}), file=sys.stderr)
        raise SystemExit(1) from exc


def report_json(report: dict[str, Any]) -> str:
    return json.dumps(report, indent=2, sort_keys=True) + "\n"


if __name__ == "__main__":
    main()
