"""Synthetic upload and object-policy tests; no upload, storage SDK or credentials."""

from datetime import UTC, datetime, timedelta
from uuid import NAMESPACE_URL, UUID, uuid5

import pytest

from rag_ingest.schemas import (
    MAX_UPLOAD_BYTES,
    AllowedMime,
    ErrorCode,
    ObjectPolicy,
    UploadContractRequest,
)
from rag_ingest.uploads import (
    PresignPort,
    R2LifecycleContract,
    StorageUnavailable,
    UploadRejected,
    validate_upload_bytes,
    validate_upload_filename,
    validate_upload_size,
)

USER = UUID("00000000-0000-0000-0000-000000000001")
TENANT = UUID("00000000-0000-0000-0000-000000000011")


class Signer:
    def __init__(self):
        self.calls = []

    async def sign_put(self, policy: ObjectPolicy, *, content_type: str) -> str:
        self.calls.append((policy, content_type))
        return "https://r2.invalid/signed-put-only"


class Quota:
    def __init__(self, error=None):
        self.reservations = []
        self._error = error

    def ensure_available(self, incoming_bytes: int) -> None:
        self.reservations.append(incoming_bytes)
        if self._error is not None:
            raise self._error


@pytest.mark.parametrize(
    ("filename", "mime"),
    [
        ("notes.pdf", "application/pdf"),
        ("lesson.docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
        ("deck.pptx", "application/vnd.openxmlformats-officedocument.presentationml.presentation"),
        ("grid.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
        ("lesson.html", "text/html"),
        ("evidence.TXT", "text/plain; charset=utf-8"),
        ("scan.png", "image/png"),
        ("photo.jpeg", "IMAGE/JPG"),
        ("scan.webp", "image/webp"),
        ("podcast.mp3", "audio/mpeg"),
        ("recording.wav", "audio/x-wav"),
    ],
)
def test_allowlist_and_exact_mime_extension_match(filename: str, mime: str):
    # audio/x-wav is deliberately NOT an alias: use the service-supported wav MIME exactly.
    if mime == "audio/x-wav":
        with pytest.raises(UploadRejected) as error:
            validate_upload_filename(filename, mime)
        assert error.value.code is ErrorCode.UNSAFE_OR_UNSUPPORTED_FILE
        return
    expected = AllowedMime(mime.split(";")[0].lower().replace("image/jpg", "image/jpeg"))
    assert validate_upload_filename(filename, mime) is expected


@pytest.mark.parametrize(
    ("filename", "mime", "code"),
    [
        ("../notes.pdf", "application/pdf", ErrorCode.UNSAFE_OR_UNSUPPORTED_FILE),
        ("notes\n.pdf", "application/pdf", ErrorCode.UNSAFE_OR_UNSUPPORTED_FILE),
        ("notes.pdf.exe", "application/pdf", ErrorCode.FILE_TYPE_MISMATCH),
        ("notes.pdf", "application/octet-stream", ErrorCode.UNSAFE_OR_UNSUPPORTED_FILE),
        ("notes.svg", "image/svg+xml", ErrorCode.UNSAFE_OR_UNSUPPORTED_FILE),
        ("marker.md", "text/plain", ErrorCode.FILE_TYPE_MISMATCH),
        ("passwords.txt", "text/plain", ErrorCode.SENSITIVE_DATA_REJECTED),
        ("SSN.pdf", "application/pdf", ErrorCode.SENSITIVE_DATA_REJECTED),
        ("tax.return.txt", "text/plain", ErrorCode.SENSITIVE_DATA_REJECTED),
    ],
)
def test_unsafe_file_names_and_mime_are_not_signed(filename: str, mime: str, code: ErrorCode):
    with pytest.raises(UploadRejected) as error:
        validate_upload_filename(filename, mime)
    assert error.value.code is code


def test_size_limits_are_inclusive_and_server_enforced():
    validate_upload_size(1)
    validate_upload_size(MAX_UPLOAD_BYTES)
    for invalid in (0, -1, True):
        with pytest.raises(UploadRejected) as error:
            validate_upload_size(invalid)
        assert error.value.code is ErrorCode.UNSAFE_OR_UNSUPPORTED_FILE
    with pytest.raises(UploadRejected) as error:
        validate_upload_size(MAX_UPLOAD_BYTES + 1)
    assert error.value.code is ErrorCode.FILE_TOO_LARGE


@pytest.mark.parametrize(
    ("header", "filename", "mime"),
    [
        (b"%PDF-1.7\n", "notes.pdf", "application/pdf"),
        (b"\x89PNG\r\n\x1a\n", "scan.png", "image/png"),
        (b"\xff\xd8\xff\xe0", "photo.jpeg", "image/jpeg"),
        (b"RIFF\x00\x00\x00\x00WEBP", "photo.webp", "image/webp"),
        (
            b"PK\x03\x04contents",
            "lesson.docx",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ),
        (
            b"PK\x03\x04contents",
            "deck.pptx",
            "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        ),
        (
            b"PK\x03\x04contents",
            "grid.xlsx",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        ),
        (b"ID3\x04", "podcast.mp3", "audio/mpeg"),
        (b"RIFF\x00\x00\x00\x00WAVE", "recording.wav", "audio/wav"),
        (b"# Synthetic lesson\n", "notes.txt", "text/plain"),
        (b"<h1>Synthetic lesson</h1>", "notes.html", "text/html"),
    ],
)
def test_known_good_signatures(header: bytes, filename: str, mime: str):
    validate_upload_bytes(header, size_bytes=len(header), filename=filename, mime_type=mime)


@pytest.mark.parametrize(
    ("header", "filename", "mime"),
    [
        (b"PK\x03\x04", "notes.pdf", "application/pdf"),
        (b"<script>alert(1)</script>", "notes.html", "text/html"),
        (b"<IFRAME src=synthetic>", "notes.html", "text/html"),
        (b"\xff\xfe", "notes.txt", "text/plain"),
        (b"hello\x00contents", "notes.txt", "text/plain"),
        (b"RIFF\x00\x00\x00\x00WEBP", "recording.wav", "audio/wav"),
    ],
)
def test_unknown_or_contradictory_signatures_fail_closed(header: bytes, filename: str, mime: str):
    with pytest.raises(UploadRejected):
        validate_upload_bytes(header, size_bytes=len(header), filename=filename, mime_type=mime)


@pytest.mark.asyncio
async def test_presign_returns_only_private_scoped_metadata():
    now = datetime(2026, 12, 31, 15, 0, tzinfo=UTC)
    signer, quota = Signer(), Quota()
    result = await PresignPort(signer, quota).authorize_upload(
        UploadContractRequest(
            filename="synthetic.pdf", mime_type="application/pdf", size_bytes=2048
        ),
        user_id=USER,
        tenant_id=TENANT,
        now=now,
        slot="safe-synthetic-slot",
    )
    assert result.upload_id == uuid5(
        NAMESPACE_URL, f"fluent-rag:safe-synthetic-slot:synthetic.pdf:{now.isoformat()}"
    )
    assert result.object_policy.key == (
        f"private/users/{USER}/tenants/{TENANT}/uploads/{result.upload_id}.pdf"
    )
    assert result.object_policy.required_headers == {"Content-Type": "application/pdf"}
    assert result.object_policy.max_object_bytes == MAX_UPLOAD_BYTES
    assert result.object_policy.ttl_seconds == 86_400
    assert result.expires_at == now + timedelta(minutes=15)
    assert quota.reservations == [2048]
    assert signer.calls == [(result.object_policy, "application/pdf")]
    assert "signed-put-only" not in result.model_dump_json()  # No URL returned to requester
    assert "get" not in result.model_dump_json().lower()
    assert R2LifecycleContract.no_public_access
    assert R2LifecycleContract.no_get_urls_distributed
    assert R2LifecycleContract.max_bucket_bytes < 9_500_000_000


@pytest.mark.asyncio
async def test_quota_or_signing_failure_never_returns_a_half_authorized_upload():
    request = UploadContractRequest(filename="synthetic.txt", mime_type="text/plain", size_bytes=20)
    authorizer = PresignPort(Signer(), Quota(RuntimeError("unavailable")))
    with pytest.raises(StorageUnavailable):
        await authorizer.authorize_upload(request, user_id=USER, tenant_id=TENANT)

    class RefusingSigner(Signer):
        async def sign_put(self, policy, *, content_type):
            await super().sign_put(policy, content_type=content_type)
            raise PermissionError("no signing permission")

    with pytest.raises(StorageUnavailable):
        await PresignPort(RefusingSigner(), Quota()).authorize_upload(
            request, user_id=USER, tenant_id=TENANT
        )
