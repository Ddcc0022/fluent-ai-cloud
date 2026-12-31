"""Pure browser branch selection with Cloud-Only as the default."""

from types import MappingProxyType

from fluent_voice.capabilities import ProviderCapabilityRegistry, Stage
from fluent_voice.models import Branch, CapabilitySnapshot, ClientRouteRequest, RouteDecision

# Static metadata; this does not initiate download. The opt-in page owns consent and cache purge.
MODEL_DOWNLOAD_BYTES = MappingProxyType({"asr_and_llm": 1_800_000_000})


class CallRouter:
    @staticmethod
    def route(
        request: ClientRouteRequest,
        capabilities: CapabilitySnapshot | None = None,
    ) -> RouteDecision:
        local_capable = not (
            request.platform == "ios"
            or request.available_memory_mb is not None and request.available_memory_mb < 4_096
            or request.local_local_memory_gb is not None and request.local_local_memory_gb < 4.0
        )
        local_eligible = (
            request.local_requested
            and request.local_opt_in
            and request.network_online
            and local_capable
        )
        if local_eligible:
            return RouteDecision(
                branch=Branch.OPT_IN_LOCAL,
                transport=None,
                model_download_bytes=MODEL_DOWNLOAD_BYTES["asr_and_llm"],
                explicit_user_choice=True,
                fallback_chain=(Branch.CLOUD_WEB_SPEECH,),
                reason="explicit ephemeral WebGPU opt-in; caller must purge caches on exit",
            )
        if request.network_online and CallRouter._cloud_available(capabilities):
            return RouteDecision(
                branch=Branch.CLOUD_WEBRTC,
                transport="webrtc",
                explicit_user_choice=request.local_requested and request.local_opt_in,
                fallback_chain=(Branch.CLOUD_WEB_SPEECH,),
                reason="cloud-only default; no browser model download",
            )
        return RouteDecision(
            branch=Branch.CLOUD_WEB_SPEECH,
            transport="browser_speech",
            explicit_user_choice=request.local_requested and request.local_opt_in,
            reason=(
                "no online free GPU path"
                if request.network_online
                else "network unavailable; local models remain opt-in only"
            ),
        )

    @staticmethod
    def _cloud_available(capabilities: CapabilitySnapshot | None) -> bool:
        if capabilities is None or not capabilities.providers:
            return True
        registry = ProviderCapabilityRegistry(records=capabilities.providers)
        required = (Stage.TURN, Stage.STT, Stage.LLM, Stage.TTS)
        return all(not registry.unavailable(stage) for stage in required)
