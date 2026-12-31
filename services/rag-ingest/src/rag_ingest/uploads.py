"""Safe upload authorization metadata; this module never calls a cloud storage SDK."""

from __future__ import annotations

import io
import re
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Protocol
from uuid import NAMESPACE_URL, UUID, uuid5

from pydantic import ValidationError

from .schemas import (
    MAX_UPLOAD_BYTES,
    AllowedMime,
    ErrorCode,
    ObjectPolicy,
    UploadContractRequest,
    UploadContractResponse,
)

_OOXML_PREFIX = b"PK\x03\x04"
_OOXML_MAGICS = {
    AllowedMime.DOCX: "word/document.xml",
    AllowedMime.PPTX: "ppt/presentation.xml",
    AllowedMime.XLSX: "xl/workbook.xml",
}
_MIME_EXTENSIONS = {
    AllowedMime.PDF: {".pdf"},
    AllowedMime.DOCX: {".docx"},
    AllowedMime.PPTX: {".pptx"},
    AllowedMime.XLSX: {".xlsx"},
    AllowedMime.HTML: {".html", ".htm"},
    AllowedMime.TXT: {".txt"},
    AllowedMime.PNG: {".png"},
    AllowedMime.JPEG: {".jpg", ".jpeg"},
    AllowedMime.WEBP: {".webp"},
    AllowedMime.MP3: {".mp3"},
    AllowedMime.WAV: {".wav"},
}
_MIME_ALIASES = {"image/jpeg": "image/jpeg", "image/jpg": "image/jpeg"}
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")
_SAFE_FILENAME = re.compile(r"[^a-z0-9._-]+")
_SENSITIVE_NAME_TOKENS = frozenset(
    {
        "aadhaar",
        "cccd",
        "cmnd",
        "creditcard",
        "credential",
        "credentials",
        "e2ee",
        "licence",
        "license.key",
        "mfasecret",
        "nationalid",
        "passport",
        "password",
        "recovery.code",
        "recovery.codes",
        "secret",
        "seed.phrase",
        "sin",
        "snils",
        "ssn",
        "tax.return",
    }
)
# Short signatures avoid accepting arbitrary ZIPs or merely trusting a client MIME header.
_SIGNATURES = {
    AllowedMime.PDF: (b"%PDF-",),
    AllowedMime.PNG: (b"\x89PNG\r\n\x1a\n",),
    AllowedMime.JPEG: (b"\xff\xd8\xff",),
    AllowedMime.MP3: (b"ID3", b"\xff\xf3", b"\xff\xf2", b"\xff\xfb", b"\xff\xfa"),
    AllowedMime.WAV: (b"RIFF",),
}


class UploadRejected(ValueError):
    def __init__(self, code: ErrorCode, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


class StorageUnavailable(RuntimeError):
    pass


class QuotaGuard(Protocol):
    def ensure_available(self, incoming_bytes: int) -> None:
        """Atomically reserve bytes; raise before signing if capacity is not confirmed."""


class UploadSigner(Protocol):
    async def sign_put(self, policy: ObjectPolicy, *, content_type: str) -> str:
        """Return a short-lived pre-signed PUT URL; never return a get/read URL."""


class PresignPort:
    """Reserve a scoped private object, then delegate signing and return only policy metadata."""

    def __init__(self, signer: UploadSigner, quota: QuotaGuard):
        self._signer = signer
        self._quota = quota

    async def authorize_upload(
        self,
        request: UploadContractRequest,
        *,
        user_id: UUID,
        tenant_id: UUID,
        now: datetime | None = None,
        slot: str | None = None,
    ) -> UploadContractResponse:
        mime = validate_upload_filename(request.filename, request.mime_type)
        validate_upload_size(request.size_bytes)
        issued_at = now or datetime.now(UTC)
        if issued_at.tzinfo is None:
            raise ValueError("now must be timezone-aware")
        issued_at = issued_at.astimezone(UTC)
        upload_id = uuid5(
            NAMESPACE_URL,
            f"fluent-rag:{slot or user_id}:{request.filename}:{issued_at.isoformat()}",
        )
        key = (
            f"private/users/{user_id}/tenants/{tenant_id}/uploads/{upload_id}{mime_extension(mime)}"
        )
        policy = ObjectPolicy(
            bucket="private-user-documents",
            key=key,
            required_headers={"Content-Type": mime},
            max_expires_in_seconds=900,
            ttl_seconds=24 * 60 * 60,
            max_object_bytes=MAX_UPLOAD_BYTES,
        )
        try:
            self._quota.ensure_available(request.size_bytes)
        except Exception as error:
            if isinstance(error, UploadRejected):
                raise
            raise StorageUnavailable("R2 capacity could not be confirmed") from error
        try:
            # Deliberately discard the URL: this service does not distribute download credentials.
            await self._signer.sign_put(policy, content_type=mime)
        except Exception as error:
            raise StorageUnavailable("R2 signing could not be confirmed") from error
        return UploadContractResponse(
            upload_id=upload_id,
            object_policy=policy,
            expires_at=issued_at + timedelta(minutes=15),
            expires_in_seconds=900,
        )


def validate_upload_filename(filename: str, mime_type: str) -> AllowedMime:
    if (
        not filename
        or len(filename) > 255
        or filename.endswith((" ", "."))
        or _CONTROL.search(filename)
        or "/" in filename
        or "\\" in filename
    ):
        raise UploadRejected(ErrorCode.UNSAFE_OR_UNSUPPORTED_FILE, "Unsafe filename")
    pieces = filename.split(".")
    filename_tokens = re.split(r"[._\-\s]+", filename)
    normalized_tokens = {piece.lower() for piece in filename_tokens if piece}
    normalized_combined = {
        "".join(filename_tokens).lower(),
        "".join(filename_tokens[1:]).lower(),
    }
    normalized_pairs = {
        ".".join(pieces[index : index + 2]).lower() for index in range(len(pieces) - 1)
    }
    if (
        normalized_tokens & _SENSITIVE_NAME_TOKENS
        or normalized_pairs & _SENSITIVE_NAME_TOKENS
        or normalized_combined & {"mfasecret", "recoverycodes", "taxreturn", "passwordstxt"}
    ):
        raise UploadRejected(
            ErrorCode.SENSITIVE_DATA_REJECTED,
            "Credentials, identity and secret documents are not accepted",
        )
    mime_text = _MIME_ALIASES.get(
        mime_type.strip().lower(), mime_type.strip().lower().split(";", 1)[0]
    )
    try:
        mime = AllowedMime(mime_text)
    except ValueError as error:
        raise UploadRejected(
            ErrorCode.UNSAFE_OR_UNSUPPORTED_FILE, "Unsupported MIME type"
        ) from error
    extension = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else None
    if extension not in _MIME_EXTENSIONS[mime]:
        raise UploadRejected(
            ErrorCode.FILE_TYPE_MISMATCH, "Filename extension does not match MIME type"
        )
    return mime


def validate_upload_size(size_bytes: int) -> None:
    if isinstance(size_bytes, bool) or not isinstance(size_bytes, int):
        raise UploadRejected(ErrorCode.UNSAFE_OR_UNSUPPORTED_FILE, "Invalid upload size")
    if size_bytes <= 0:
        raise UploadRejected(ErrorCode.UNSAFE_OR_UNSUPPORTED_FILE, "Invalid upload size")
    if size_bytes > MAX_UPLOAD_BYTES:
        raise UploadRejected(ErrorCode.FILE_TOO_LARGE, "Upload exceeds the 25 MiB limit")


def validate_upload_bytes(header: bytes, *, size_bytes: int, filename: str, mime_type: str) -> None:
    """Fail-closed signature gate for a stream header; a fresh client MIME is never sufficient."""
    mime = validate_upload_filename(filename, mime_type)
    validate_upload_size(size_bytes)
    if len(header) > 4096:
        raise UploadRejected(
            ErrorCode.UNSAFE_OR_UNSUPPORTED_FILE, "Header is too large for detection"
        )
    if mime in _SIGNATURES:
        if not any(header.startswith(signature) for signature in _SIGNATURES[mime]):
            raise UploadRejected(
                ErrorCode.FILE_TYPE_MISMATCH, "File signature does not match MIME type"
            )
        if mime is AllowedMime.WAV and (len(header) < 12 or header[8:12] != b"WAVE"):
            raise UploadRejected(ErrorCode.FILE_TYPE_MISMATCH, "Invalid WAV header")
    elif mime in _OOXML_MAGICS:
        if not header.startswith(_OOXML_PREFIX):
            raise UploadRejected(ErrorCode.FILE_TYPE_MISMATCH, "Invalid Office Open XML signature")
        # The ingestion worker must check the member name against _OOXML_MAGICS after ZipFile
        # validation before passing the XML to Docling; an OOXML header alone is insufficient.
    elif mime is AllowedMime.WEBP:
        if header[:4] != b"RIFF" or header[8:12] != b"WEBP":
            raise UploadRejected(ErrorCode.FILE_TYPE_MISMATCH, "Invalid WebP header")
    else:
        try:
            # Text inputs are bounded before parsing; reject binary and invalid UTF-8 early.
            header.decode("utf-8")
        except UnicodeDecodeError as error:
            raise UploadRejected(
                ErrorCode.FILE_TYPE_MISMATCH, "Text input must be UTF-8"
            ) from error
        if b"\x00" in header:
            raise UploadRejected(ErrorCode.FILE_TYPE_MISMATCH, "Binary payload is not text")
        if mime is AllowedMime.HTML:
            # The parser must produce Markdown, never render or return untrusted HTML.
            lowered = header.lower()
            if any(tag in lowered for tag in (b"<script", b"<iframe", b"<object", b"<embed")):
                raise UploadRejected(
                    ErrorCode.UNSAFE_OR_UNSUPPORTED_FILE, "Active HTML is not accepted"
                )


def validate_request(request: dict[str, object]) -> UploadContractRequest:
    # HTTP handlers must validate before entering the service boundary.
    try:
        return UploadContractRequest.model_validate(request)
    except ValidationError as error:
        raise UploadRejected(
            ErrorCode.INVALID_REQUEST, "Upload metadata failed validation"
        ) from error


class CheckedUploadBuffer(io.BytesIO):
    """Bounded in-memory adapter, used only for Cloud-to-Cloud prefetch, never as a local cache."""


class R2LifecycleContract:
    """Required R2 bucket rule: delete every upload prefix after TTL, with fallback cleanup."""

    prefix = "private/users/"
    expire_after_seconds = 24 * 60 * 60
    no_public_access = True
    max_bucket_bytes = 9_000_000_000
    create_multipart_when_bytes_exceeds = 25 * 1024 * 1024
    no_get_urls_distributed = True


class DeletionPort(Protocol):
    async def delete_prefix(self, *, user_id: UUID, tenant_id: UUID) -> None:
        """Delete uploaded objects, extracted assets and active ingestion state for this tenant."""


class StagingFileName(StrEnum):
    ORIGINAL = "original"
    NORMALIZED = "normalized.md"
    AUDIO = "audio-pcm.wav"


def object_path_matches_owner(key: str, *, user_id: UUID, tenant_id: UUID) -> bool:
    return key.startswith(f"private/users/{user_id}/tenants/{tenant_id}/uploads/")


def mime_extension(mime: AllowedMime) -> str:
    return {
        AllowedMime.PDF: ".pdf",
        AllowedMime.DOCX: ".docx",
        AllowedMime.PPTX: ".pptx",
        AllowedMime.XLSX: ".xlsx",
        AllowedMime.HTML: ".html",
        AllowedMime.TXT: ".txt",
        AllowedMime.PNG: ".png",
        AllowedMime.JPEG: ".jpg",
        AllowedMime.WEBP: ".webp",
        AllowedMime.MP3: ".mp3",
        AllowedMime.WAV: ".wav",
    }[mime]


def safe_storage_slug(filename: str) -> str:
    """Sanitize labels only; upload_id controls the unique object key."""
    return _SAFE_FILENAME.sub("-", filename.lower()).strip(".-") or "upload"
