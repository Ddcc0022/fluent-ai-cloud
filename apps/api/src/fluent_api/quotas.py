from pathlib import Path

from fastapi import HTTPException


def require_cloud_quota(used_bytes: int, limit_bytes: int) -> None:
    """Fail closed before the cloud database floor; caller must read the current size."""
    if limit_bytes <= 0 or used_bytes >= limit_bytes:
        raise HTTPException(status_code=507, detail="Cloud quota reached")


def db_limit_from_settings(value: int) -> int:
    """The cloud-free guard cannot be raised above 450 MB by environment config."""
    return min(value, 450_000_000)
