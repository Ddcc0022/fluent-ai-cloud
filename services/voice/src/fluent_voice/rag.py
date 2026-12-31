"""A top-three RAG adaptor with strict scope checks and no cross-user fallback."""

from typing import Protocol

from fluent_voice.models import RagSearchRequest, RagSearchResponse, RagSearchResult


class AuthorizedRagSource(Protocol):
    """Server-side source must already enforce tenant and public-license filtering."""

    async def search(self, request: RagSearchRequest) -> RagSearchResult:
        """Return authorized records only. ``user_id`` is identity, never authorization."""

    async def user_document(self, owner_user_id: str, document_id: str) -> bool:
        """Return whether the authenticated caller owns the requested document."""


class RagServiceUnavailable(RuntimeError):
    """Safe error boundary for a missing or failed provider."""


class VoiceRag:
    def __init__(self, source: AuthorizedRagSource) -> None:
        self._source = source

    async def search(self, request: RagSearchRequest) -> RagSearchResponse:
        await self._authorize(request)
        result = await self._source.search(request)
        if result.scope != request.scope:
            raise RagServiceUnavailable("RAG provider returned a mismatched scope")
        top = tuple(
            sorted(result.matches, key=lambda item: (-item.score, item.chunk_id))[:3]
        )
        # An empty list is a legitimate empty retrieval, not evidence that a model answered.
        return RagSearchResponse(scope=request.scope, matches=top)

    async def _authorize(self, request: RagSearchRequest) -> None:
        scope = request.scope
        if scope.mode.value == "user_docs":
            for document_id in scope.document_ids:
                if not await self._source.user_document(scope.user_id, document_id):
                    raise RagServiceUnavailable("requested document is not owned by caller")
