import time
import logging
from typing import Dict, Any, Generator, AsyncGenerator, Optional

from ..base import (
    BaseModelProvider,
    ModelConfig,
    ModelRequest,
    ModelResponse,
    ModelAPIError,
    APIErrorDetail
)

logger = logging.getLogger(__name__)

class LocalProvider(BaseModelProvider):
    """
    A local provider for testing and development.
    It can be configured to echo the prompt, return a fixed response,
    or simulate errors and delays.
    """

    def __init__(self, config: ModelConfig):
        super().__init__(config)
        # No external client setup needed for this provider

    def _setup(self) -> None:
        """No specific setup required for LocalProvider."""
        logger.info(
            f"LocalProvider initialized for model_id: {self.config.model_id}. "
            f"Mode: {self.config.provider_options.get('mode', 'echo')}"
        )

    @classmethod
    def get_provider_name(cls) -> str:
        return "local"

    @classmethod
    def validate_config(cls, config: ModelConfig) -> None:
        """Validate configuration for LocalProvider."""
        if not config.model_id:
            raise ValueError("model_id is required for LocalProvider (e.g., 'local-echo', 'local-fixed').")
        
        # provider_options can control behavior:
        # 'mode': 'echo', 'fixed_response', 'error'
        # 'fixed_response_content': string, if mode is 'fixed_response'
        # 'error_message': string, if mode is 'error'
        # 'delay': float (seconds), to simulate latency
        # 'dynamic_latency_config': dict with 'baseline' and 'stress' latencies
        mode = config.provider_options.get("mode", "echo")
        if mode not in ["echo", "fixed_response", "error", "dynamic_latency"]:
            raise ValueError(f"Invalid mode '{mode}' for LocalProvider. Must be 'echo', 'fixed_response', 'error', or 'dynamic_latency'.")
        if mode == "fixed_response" and "fixed_response_content" not in config.provider_options:
            logger.warning("LocalProvider mode is 'fixed_response' but 'fixed_response_content' is not set in provider_options.")
        if mode == "error" and "error_message" not in config.provider_options:
            logger.warning("LocalProvider mode is 'error' but 'error_message' is not set in provider_options.")
        if mode == "dynamic_latency" and "dynamic_latency_config" not in config.provider_options:
            raise ValueError("LocalProvider mode is 'dynamic_latency' but 'dynamic_latency_config' is not set in provider_options.")


    def _process_request(self, request: ModelRequest) -> ModelResponse:
        """Helper to consolidate synchronous and asynchronous logic once request is made."""
        start_time = time.time()

        mode = self.config.provider_options.get("mode", "echo")
        
        delay = 0
        if mode == "dynamic_latency":
            config = self.config.provider_options.get("dynamic_latency_config", {"baseline": 0.1, "stress": 5.0})
            if request.prompt == "Hello, world!":
                delay = config.get("baseline", 0.1)
            else:
                delay = config.get("stress", 5.0)
        else:
            delay = float(self.config.provider_options.get("delay", 0))

        # Check for timeout before sleeping
        if self.config.timeout and delay > self.config.timeout:
            latency = time.time() - start_time
            return ModelResponse(
                content="",
                model_id=self.config.model_id,
                provider=self.get_provider_name(),
                usage=None,
                metadata={"mode": mode, "simulated_delay": delay, "simulated_timeout": True},
                error=APIErrorDetail(
                    message=f"Simulated timeout: request delay ({delay}s) exceeded configured timeout ({self.config.timeout}s).",
                    type="timeout_error",
                    code="LOCAL_SIMULATED_TIMEOUT"
                ),
                latency=latency
            )

        if delay > 0:
            logger.debug(f"LocalProvider ({self.config.model_id}): Simulating delay of {delay}s.")
            time.sleep(delay)

        content = ""
        error_detail: Optional[APIErrorDetail] = None
        usage: Optional[Dict[str, int]] = {"input_tokens": len(request.prompt.split()), "output_tokens": 0} # Dummy usage

        if mode == "echo" or mode == "dynamic_latency":
            if request.messages: # Handle chat-like messages
                content = "Echo: " + " | ".join([msg.get("content","") for msg in request.messages if msg.get("role")=="user"])
            else:
                content = f"Echo: {request.prompt}"
            if request.system_prompt:
                content = f"System: {request.system_prompt} | {content}"
            usage["output_tokens"] = len(content.split())
        
        elif mode == "fixed_response":
            content = self.config.provider_options.get("fixed_response_content", "This is a fixed response.")
            usage["output_tokens"] = len(content.split())

        elif mode == "error":
            error_msg_str = self.config.provider_options.get("error_message", "Simulated error from LocalProvider.")
            error_detail = APIErrorDetail(
                message=error_msg_str,
                type="simulated_error",
                code=self.config.provider_options.get("error_code", "LOCAL_SIMULATED_ERROR")
            )
            logger.info(f"LocalProvider ({self.config.model_id}): Simulating an error: {error_detail.message}")
        
        else: # Should not happen due to validate_config, but as a fallback
            error_detail = APIErrorDetail(
                message=f"LocalProvider: Unknown mode '{mode}'.",
                type="configuration_error",
                code="LOCAL_UNKNOWN_MODE"
            )

        latency = time.time() - start_time
        
        return ModelResponse(
            content=content,
            model_id=self.config.model_id,
            provider=self.get_provider_name(),
            usage=usage,
            metadata={"mode": mode, "simulated_delay": delay},
            error=error_detail,
            latency=latency
        )

    def generate(self, request: ModelRequest) -> ModelResponse:
        """Synchronous generation for LocalProvider."""
        return self._process_request(request)

    async def agenerate(self, request: ModelRequest) -> ModelResponse:
        """Asynchronous generation for LocalProvider (simulates async)."""
        # For a mock provider, async can often just call the sync logic
        # if the underlying operations are not truly async.
        logger.debug(f"LocalProvider ({self.config.model_id}): agenerate called (simulating async).")
        return self._process_request(request)


    def stream(self, request: ModelRequest) -> Generator[str, None, None]:
        """Synchronous streaming generation for LocalProvider."""
        response = self._process_request(request)
        if response.error:
            # Yielding the error message string for now, as stream expects strings.
            yield f"ERROR: APIErrorDetail: {response.error.message}"
            return

        if response.content:
            # Simulate streaming by breaking content into words or chunks
            words = response.content.split()
            delay_per_chunk = float(self.config.provider_options.get("stream_delay_per_chunk", 0.05))
            for i, word in enumerate(words):
                yield word + (" " if i < len(words) - 1 else "")
                if delay_per_chunk > 0:
                    time.sleep(delay_per_chunk)
        else:
            yield "" # Empty stream if no content

    async def astream(self, request: ModelRequest) -> AsyncGenerator[str, None]:
        """Asynchronous streaming generation for LocalProvider."""
        # Simulate async streaming
        response = await self.agenerate(request) # Get the full response first (simulated async)
        if response.error:
            yield f"ERROR: APIErrorDetail: {response.error.message}" # Yield error message string
            return

        if response.content:
            words = response.content.split()
            delay_per_chunk = float(self.config.provider_options.get("stream_delay_per_chunk", 0.05))
            for i, word in enumerate(words):
                yield word + (" " if i < len(words) - 1 else "")
                if delay_per_chunk > 0:
                    # In a real async streamer, this would be `await asyncio.sleep(delay_per_chunk)`
                    # but time.sleep is fine for a mock that's not running in an event loop.
                    time.sleep(delay_per_chunk) 
        else:
            yield ""
