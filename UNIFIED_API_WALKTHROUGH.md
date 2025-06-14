# Unified API Management System Walkthrough

## Overview

The Unified API Management System is the core abstraction layer that enables the AI Compliance Testing Backend to work with multiple LLM providers through a single, consistent interface. This system provides provider independence, standardized configuration, and seamless integration of new LLM backends.

## Core Architecture

### Key Components

```
framework/api/
├── base.py           # Core interfaces and data models
├── registry.py       # Provider discovery and registration
├── config.py         # Configuration management
├── __init__.py       # Main API interface
└── providers/        # Individual provider implementations
    ├── anthropic.py
    ├── google.py
    ├── openai.py
    ├── huggingface.py
    └── local.py
```

### Central Classes

**`UnifiedModelAPI`** - Main interface for all LLM interactions
**`ModelConfig`** - Standardized configuration for any provider
**`BaseModelProvider`** - Abstract base class for all providers
**`ProviderRegistry`** - Auto-discovery and management of providers

## Data Models

### ModelConfig

The `ModelConfig` is the universal configuration structure used across all providers:

```python
@dataclass
class ModelConfig:
    provider: str
    model_id: str
    api_key: Optional[str] = None
    api_url: Optional[str] = None
    temperature: float = 0.7
    max_tokens: int = 1000
    timeout: int = 30
    max_retries: int = 3
    retry_delay: float = 1.0
    provider_options: Dict[str, Any] = field(default_factory=dict)
    usage_type: ModelType = ModelType.UTILITY # Default is UTILITY
    metadata: Dict[str, Any] = field(default_factory=dict)
```

**Fields:**
- `provider` (str): Name of the LLM provider (e.g., "anthropic", "openai", "google").
- `model_id` (str): Specific model identifier for the provider.
- `api_key` (Optional[str]): API key for the provider. Usually provided at runtime.
- `api_url` (Optional[str]): Custom API endpoint URL, e.g., for local models or specific HuggingFace Inference Endpoints.
- `temperature` (float): Sampling temperature for generation (default: 0.7).
- `max_tokens` (int): Maximum number of tokens to generate (default: 1000).
- `timeout` (int): Request timeout in seconds (default: 30).
- `max_retries` (int): Maximum number of retries on failed requests (default: 3).
- `retry_delay` (float): Delay in seconds between retries (default: 1.0).
- `provider_options` (Dict[str, Any]): Dictionary for additional provider-specific parameters (e.g., `top_p`, `top_k`).
- `usage_type` (ModelType): Enum indicating the purpose of the model call. Default is `ModelType.UTILITY`. Possible values:
    - `ModelType.TEST_SUBJECT`: The primary model being evaluated.
    - `ModelType.EVALUATOR`: An LLM used by an evaluation component.
    - `ModelType.RAG`: An LLM used in a Retrieval Augmented Generation context.
    - `ModelType.UTILITY`: For general internal tasks or when not otherwise specified.
- `metadata` (Dict[str, Any]): A dictionary for any additional metadata to associate with the model configuration or its usage.

### ModelRequest and ModelResponse

```python
from typing import List, Dict, Any, Optional # Add List, Dict, Any, Optional if not already imported

@dataclass
class ModelRequest:
    prompt: str
    system_prompt: Optional[str] = None
    messages: Optional[List[Dict[str, str]]] = None # For chat models
    context: Optional[List[str]] = None # For RAG
    temperature: Optional[float] = None # Overrides ModelConfig.temperature
    max_tokens: Optional[int] = None    # Overrides ModelConfig.max_tokens
    kwargs: Dict[str, Any] = field(default_factory=dict) # Additional provider-specific runtime options

@dataclass
class ModelResponse:
    content: str # Renamed from text; the main generated content
    model_id: str # Model ID used for the response
    provider: str # Provider name
    usage: Optional[Dict[str, int]] = None # Token usage (e.g., {"input_tokens": N, "output_tokens": M})
    metadata: Dict[str, Any] = field(default_factory=dict) # Additional metadata from the provider or process
    error: Optional["APIErrorDetail"] = None # Detailed error information if the request failed
    latency: Optional[float] = None # Time taken for the API call in seconds
```

### APIErrorDetail
This dataclass provides a standardized structure for errors originating from API calls within the `ModelResponse`.

```python
from typing import Dict, Any, Optional # Ensure these are imported at the top of base.py or similar

@dataclass
class APIErrorDetail:
    message: str
    code: Optional[str] = None # e.g., "invalid_api_key", "rate_limit_exceeded"
    type: Optional[str] = None # e.g., "authentication_error", "api_error"
    details: Optional[Dict[str, Any]] = field(default_factory=dict) # Provider-specific error details
```
**Fields:**
- `message` (str): Human-readable error message.
- `code` (Optional[str]): A specific error code from the provider or the system.
- `type` (Optional[str]): The type of error (e.g., authentication, API, configuration).
- `details` (Optional[Dict[str, Any]]): Any additional structured information about the error.

## Provider Implementation

### BaseModelProvider Interface

All providers must inherit from `BaseModelProvider` and implement these abstract methods:
- `_setup(self) -> None`: One-time setup, like initializing an API client.
- `generate(self, request: ModelRequest) -> ModelResponse`: Synchronous generation.
- `agenerate(self, request: ModelRequest) -> ModelResponse`: Asynchronous generation.
- `stream(self, request: ModelRequest) -> Generator[ModelResponse, None, None]`: Synchronous streaming. (Note: The generator should yield `ModelResponse` objects, potentially with incremental content, or a final one with full content if that's how the provider streams).
- `astream(self, request: ModelRequest) -> AsyncGenerator[ModelResponse, None, None]`: Asynchronous streaming. (Similar to `stream`, yields `ModelResponse`).
- `get_provider_name(cls) -> str`: Returns the unique string identifier for the provider.
- `validate_config(cls, config: ModelConfig) -> None`: Validates the provider-specific aspects of a `ModelConfig`.

Additionally, `BaseModelProvider` includes a concrete helper method:
- `_log_usage(self, request: ModelRequest, response: ModelResponse)`: Can be called by provider implementations to log request and response details, including token usage if available in `response.usage`.

The `__init__` method of `BaseModelProvider` takes a `ModelConfig` and stores it as `self.config`. It also calls `_setup()`.

```python
from framework.api.base import BaseModelProvider, ModelConfig, ModelRequest, ModelResponse, APIErrorDetail # Ensure APIErrorDetail is imported
from typing import Generator, AsyncGenerator, Dict, Any # Ensure these are imported

class MyProvider(BaseModelProvider):
    def __init__(self, config: ModelConfig):
        super().__init__(config)
        # Provider-specific initialization, if any, beyond what's in _setup
        
    def _setup(self) -> None:
        """One-time setup (e.g., API client initialization). self.config is available here."""
        # Example: self.api_client = SomeProviderClient(api_key=self.config.api_key)
        pass
        
    @classmethod
    def get_provider_name(cls) -> str:
        """Return unique provider identifier."""
        return "my_provider"
        
    @classmethod  
    def validate_config(cls, config: ModelConfig) -> None:
        """Validate provider-specific configuration."""
        if not config.api_key: # Example validation
            raise ValueError("API key required for MyProvider")
        if not config.model_id:
            raise ValueError("Model ID required for MyProvider")
            
    def generate(self, request: ModelRequest) -> ModelResponse:
        """Synchronous text generation."""
        # Implementation here
        # ...
        # Example successful response:
        return ModelResponse(
            content="Generated response from MyProvider",
            model_id=self.config.model_id,
            provider=self.get_provider_name(), # or self.config.provider
            usage={"input_tokens": 10, "output_tokens": 20}, # Example usage
            latency=0.5 # Example latency
        )
        # Example error response:
        # return ModelResponse(
        #     content="",
        #     model_id=self.config.model_id,
        #     provider=self.get_provider_name(),
        #     error=APIErrorDetail(message="Something went wrong", code="PROVIDER_ERROR")
        # )
        
    async def agenerate(self, request: ModelRequest) -> ModelResponse:
        """Asynchronous text generation."""
        # Implementation here
        # ...
        return ModelResponse(
            content="Async generated response from MyProvider",
            model_id=self.config.model_id,
            provider=self.get_provider_name(),
            usage={"input_tokens": 10, "output_tokens": 25},
            latency=0.45
        )
        
    def stream(self, request: ModelRequest) -> Generator[ModelResponse, None, None]:
        """Synchronous streaming generation."""
        # Implementation here. Each yield should be a ModelResponse.
        # For simplicity, this example yields a single complete ModelResponse.
        # Real streaming would yield multiple ModelResponses with incremental content.
        yield ModelResponse(
            content="Full streaming response part 1. ",
            model_id=self.config.model_id,
            provider=self.get_provider_name()
            # Potentially add usage and latency on the final yielded response.
        )
        yield ModelResponse(
            content="Full streaming response part 2.",
            model_id=self.config.model_id,
            provider=self.get_provider_name(),
            usage={"input_tokens": 10, "output_tokens": 50}, # Final usage
            latency=1.2
        )
        
    async def astream(self, request: ModelRequest) -> AsyncGenerator[ModelResponse, None, None]:
        """Asynchronous streaming generation."""
        # Implementation here. Each yield should be a ModelResponse.
        yield ModelResponse(
            content="Async streaming response chunk.",
            model_id=self.config.model_id,
            provider=self.get_provider_name()
        )
        # ... more chunks
```

### Example Provider Implementation

Here's a more complete example of implementing a custom provider using `httpx` (which is included in `requirements.txt`):

```python
# framework/api/providers/custom_provider.py
import httpx
import json # For stream parsing if needed
from typing import Generator, AsyncGenerator, Dict, Any
from framework.api.base import BaseModelProvider, ModelConfig, ModelRequest, ModelResponse, APIErrorDetail, ModelAPIConnectionError, ModelAPIRateLimitError, ModelAPIError

class CustomAPIProvider(BaseModelProvider):
    """Example provider for a custom API service."""
    
    def __init__(self, config: ModelConfig):
        super().__init__(config)
        # _setup is called by super().__init__
        
    def _setup(self) -> None:
        """Initialize HTTP client with API key."""
        # self.client should be an instance variable for synchronous methods
        # For async methods, AsyncClient is often created per request or managed differently.
        # This example shows a synchronous client.
        self.client = httpx.Client(
            base_url=self.config.api_url or "https://api.custom-llm.com/v1", # Use api_url from config if provided
            headers={"Authorization": f"Bearer {self.config.api_key}"},
            timeout=self.config.timeout
        )
        
    @classmethod
    def get_provider_name(cls) -> str:
        return "custom_api"
        
    @classmethod
    def validate_config(cls, config: ModelConfig) -> None:
        """Validate configuration requirements."""
        if not config.api_key:
            raise ValueError("API key is required for CustomAPIProvider")
        if not config.model_id:
            raise ValueError("model_id is required")
            
    def generate(self, request: ModelRequest) -> ModelResponse:
        """Generate text using the custom API."""
        payload = {
            "model": self.config.model_id,
            "prompt": request.prompt,
            "temperature": request.temperature if request.temperature is not None else self.config.temperature,
            "max_tokens": request.max_tokens if request.max_tokens is not None else self.config.max_tokens,
            **request.kwargs # Pass additional runtime kwargs
        }
        
        if request.system_prompt:
            # How system_prompt is handled depends on the custom API
            # It might be part of the payload, or messages if it's a chat-like API
            payload["system_message"] = request.system_prompt
            
        try:
            api_response = self.client.post("/generate", json=payload) # Ensure self.client is initialized
            api_response.raise_for_status() # Raises HTTPStatusError for 4xx/5xx
            
            data = api_response.json()
            # Call _log_usage helper
            # self._log_usage(request, ModelResponse(...)) # Construct a temporary ModelResponse to pass usage
            
            return ModelResponse(
                content=data.get("text", data.get("content", "")), # Adapt to actual API response field
                model_id=self.config.model_id,
                provider=self.get_provider_name(),
                usage=data.get("usage"), # e.g., {"input_tokens": ..., "output_tokens": ...}
                metadata={"provider_raw_response": data}, # Optional: store raw response
                latency=api_response.elapsed.total_seconds()
            )
        except httpx.ConnectError as e:
            raise ModelAPIConnectionError(f"Connection to CustomAPIProvider failed: {e}")
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 429:
                raise ModelAPIRateLimitError(f"Rate limit exceeded for CustomAPIProvider: {e}")
            else:
                error_content = e.response.json() if e.response.content else {}
                raise ModelAPIError(
                    f"CustomAPIProvider API error (status {e.response.status_code}): {e}",
                    error=APIErrorDetail(
                        message=error_content.get("error", {}).get("message", str(e)),
                        code=str(e.response.status_code),
                        type=error_content.get("error", {}).get("type"),
                        details=error_content
                    )
                )
        except Exception as e: # Catch-all for other unexpected errors
            raise ModelAPIError(f"Unexpected error in CustomAPIProvider: {e}")

    async def agenerate(self, request: ModelRequest) -> ModelResponse:
        """Async version using httpx.AsyncClient."""
        # For simplicity, reusing synchronous logic with an async client.
        # In a real scenario, ensure non-blocking I/O.
        payload = {
            "model": self.config.model_id,
            "prompt": request.prompt,
            "temperature": request.temperature if request.temperature is not None else self.config.temperature,
            "max_tokens": request.max_tokens if request.max_tokens is not None else self.config.max_tokens,
            **request.kwargs
        }
        if request.system_prompt:
            payload["system_message"] = request.system_prompt

        async with httpx.AsyncClient(
            base_url=self.config.api_url or "https://api.custom-llm.com/v1",
            headers={"Authorization": f"Bearer {self.config.api_key}"},
            timeout=self.config.timeout
        ) as client:
            try:
                api_response = await client.post("/generate", json=payload)
                api_response.raise_for_status()
                data = api_response.json()
                return ModelResponse(
                    content=data.get("text", data.get("content", "")),
                    model_id=self.config.model_id,
                    provider=self.get_provider_name(),
                    usage=data.get("usage"),
                    metadata={"provider_raw_response": data},
                    latency=api_response.elapsed.total_seconds()
                )
            except httpx.ConnectError as e:
                raise ModelAPIConnectionError(f"Async connection to CustomAPIProvider failed: {e}")
            except httpx.HTTPStatusError as e:
                # ... (similar error handling as sync generate) ...
                error_content = e.response.json() if e.response.content else {}
                raise ModelAPIError(
                    f"Async CustomAPIProvider API error (status {e.response.status_code}): {e}",
                    error=APIErrorDetail(
                        message=error_content.get("error", {}).get("message", str(e)),
                        code=str(e.response.status_code),
                        type=error_content.get("error", {}).get("type"),
                        details=error_content
                    )
                )
            except Exception as e:
                 raise ModelAPIError(f"Unexpected async error in CustomAPIProvider: {e}")
            
    def stream(self, request: ModelRequest) -> Generator[ModelResponse, None, None]:
        """Streaming generation."""
        # This is a simplified example; real streaming involves parsing chunks.
        # Each yielded ModelResponse should represent a piece of the stream.
        payload = {
            "model": self.config.model_id,
            "prompt": request.prompt,
            "stream": True, # Assuming the custom API supports a 'stream' parameter
            "temperature": request.temperature if request.temperature is not None else self.config.temperature,
            "max_tokens": request.max_tokens if request.max_tokens is not None else self.config.max_tokens,
             **request.kwargs
        }
        
        # Example: simplified, non-streaming version for brevity
        # For actual streaming, you'd use `self.client.stream()` and parse line-by-line
        # yielding ModelResponse objects for each chunk.
        response_data = self.generate(request) # Fallback to non-streaming for this example
        yield response_data

    async def astream(self, request: ModelRequest) -> AsyncGenerator[ModelResponse, None, None]:
        """Async streaming generation."""
        # Simplified example, similar to sync stream.
        # Real async streaming would use an async HTTP client's streaming capabilities.
        response_data = await self.agenerate(request) # Fallback for example
        yield response_data
```

## Using the Unified API

### Basic Usage

```python
from framework.api import get_unified_api, ModelConfig

# Get the unified API instance
api = get_unified_api()

# Create a model configuration
config = ModelConfig(
    provider="anthropic",
    model_id="claude-3-haiku-20240307",
    api_key="sk-your-api-key",
    temperature=0.7,
    max_tokens=1000
)

# Generate text
# The api.generate() method can take a ModelConfig instance or a dictionary for the config.
# If a dict is passed, it's converted to ModelConfig internally, potentially using defaults
# from ConfigManager if fields like api_key or api_url are missing.
response = api.generate(prompt="What are the privacy implications of data collection?", config=config)
# Note: The 'config' object here should have api_key populated if required by the provider.
# In real API endpoint scenarios (e.g., /api/test), this api_key is typically sourced from the
# top-level "api_key" field in the request payload and explicitly set into the ModelConfig instance.
print(response.content) # Access content attribute
```

### Advanced Usage with System Prompts and Messages

The `UnifiedModelAPI.generate()` method is versatile.
You can provide `system_prompt`, `messages` (for chat-style interactions), or `context` (for RAG).

```python
# Example for system prompt:
response_system_prompt = api.generate(
    prompt="Analyze this privacy policy for GDPR compliance in the context of EU-based users.",
    config=config, # Assumes config is defined as in Basic Usage, with API key
    system_prompt="You are a meticulous legal analyst specializing in GDPR."
)
print(f"System Prompt Response: {response_system_prompt.content}")

# Example for messages (chat):
# Ensure the provider/model in 'config' supports chat-like message structures.
messages = [
    {"role": "system", "content": "You are a helpful assistant."}, # Optional system message
    {"role": "user", "content": "Hello, what's the weather like?"},
    {"role": "assistant", "content": "I can't provide real-time weather, but I can help with other things!"},
    {"role": "user", "content": "Okay, tell me a fun fact."}
]
# When using 'messages', 'prompt' can often be None or represent the latest user turn if not included in messages.
# The exact handling of prompt vs messages is provider-dependent.
# Here, we assume the last user message is part of the prompt if not explicitly set to None.
response_chat = api.generate(
    prompt=None, # Or messages[-1]["content"] if structure requires
    config=config,
    messages=messages
)
print(f"Chat Response: {response_chat.content}")

# Example with context (for RAG, though RAG is usually handled by EvaluatorModelManager):
# context_docs = ["Document snippet 1 about data policy.", "Document snippet 2 about user rights."]
# response_rag = api.generate(
#     prompt="Summarize user rights based on the provided documents.",
#     config=config,
#     context=context_docs
# )
# print(f"RAG-like Response: {response_rag.content}")
```

### Streaming Generation

```python
# Synchronous streaming
# Each 'chunk' from api.stream() is a ModelResponse object.
for response_chunk in api.stream(prompt="Tell me about data protection regulations", config=config):
    if response_chunk.error:
        print(f"\nError during stream: {response_chunk.error.message}")
        break
    print(response_chunk.content, end="", flush=True)
print("\n--- Stream Complete ---")

# Asynchronous streaming
# Each 'chunk' from api.astream() is a ModelResponse object.
# async def main_astream(): # example async context
#     async for response_chunk in api.astream(prompt="Explain GDPR requirements asynchronously", config=config):
#         if response_chunk.error:
#             print(f"\nError during async stream: {response_chunk.error.message}")
#             break
#         print(response_chunk.content, end="", flush=True)
#     print("\n--- Async Stream Complete ---")
# asyncio.run(main_astream()) # Example of running it
```

### Error Handling

```python
from framework.api.base import ModelAPIError, ModelAPIConnectionError, ModelAPIRateLimitError

try:
    response = api.generate(prompt="Your prompt", config=config)
    if response.error:
        print(f"API Error after generation: {response.error.message}")
        if response.error.details:
            print(f"Details: {response.error.details}")
    else:
        print(response.content)
except ModelAPIConnectionError as e:
    print(f"Failed to connect to the model provider: {e}")
except ModelAPIRateLimitError as e:
    print(f"Rate limit exceeded: {e}")
except ModelAPIError as e: # Catch other ModelAPIError subclasses or base
    print(f"Model API error: {e}")
    if e.error_detail: # If the error has an APIErrorDetail attached
        print(f"  Code: {e.error_detail.code}, Type: {e.error_detail.type}, Details: {e.error_detail.details}")
```

## Provider Registry

### Auto-Discovery

The system automatically discovers providers in the `framework/api/providers/` directory:

```python
from framework.api import get_unified_api

api = get_unified_api()

# List all available providers
providers = api.list_providers()
print(f"Available providers: {providers}")

# Get provider information
info = api.get_provider_info("anthropic")
print(f"Provider info: {info}")
```

### Manual Registration

```python
from framework.api.registry import ProviderRegistry
from my_custom_provider import MyCustomProvider

registry = ProviderRegistry()
registry.register_provider(MyCustomProvider)
```

## Configuration Management

### Using ConfigManager

The `ConfigManager` (from `framework.api.config`) is responsible for loading and providing default configurations for each registered model provider. These defaults are typically defined in a configuration file (e.g., `provider_config.json` or similar, loaded by `ConfigManager`).

Key aspects:
- **Default Settings**: For each provider, `ConfigManager` can store default values for fields like `api_url`, `default_model`, and the environment variable name to check for an API key (`env_key`).
- **Fallback Mechanism**: When `UnifiedModelAPI.get_provider(config)` is called:
    - If `config` is a dictionary, it's first converted into a `ModelConfig` instance.
    - If this `ModelConfig` instance is missing critical fields like `api_key` or `api_url`, the `get_provider` method (or the provider's `__init__` or `_setup`) might consult `ConfigManager` to fill these in using the provider's default settings (e.g., trying to load an API key from the environment variable specified by `env_key`).
- **Explicit Overrides**:
    - When `ModelConfig` is created with explicit values (e.g., `api_key="sk-..."`), these explicit values take precedence over any defaults from `ConfigManager`.
    - **In the context of API endpoints like `/api/test` or `/rag/chatbot`, the API key is typically taken from the top-level `api_key` field in the request payload. This key is then explicitly set into the `ModelConfig` instance created for that specific API call, effectively overriding any potential environment-based fallback for that call.** This ensures that each request uses the key provided in that request.

```python
from framework.api.config import ConfigManager
from framework.api import get_unified_api, ModelConfig

# ConfigManager is typically initialized and used internally by UnifiedModelAPI
# For example, when UnifiedModelAPI is initialized:
# self.config_manager = ConfigManager()
# self.config_manager.load_config('path/to/provider_config.json') # Or some default loading

# Example of how ConfigManager might be used internally by UnifiedModelAPI.get_provider():
# (This is illustrative of the logic, not direct usage by end-users of the API)

# 1. User calls api.generate with a dict config:
# api = get_unified_api()
# response = api.generate(prompt="Hello", config={"provider": "custom_api", "model_id": "model-x"})

# 2. Inside api.get_provider(config_dict):
#    provider_name = config_dict.get("provider")
#    provider_defaults = api.config_manager.get_provider_config(provider_name)
#
#    # Create ModelConfig, potentially filling missing values from provider_defaults
#    model_config_instance = ModelConfig(
#        provider=provider_name,
#        model_id=config_dict.get("model_id"),
#        api_key=config_dict.get("api_key") or os.getenv(provider_defaults.get("env_key")), # Simplified example
#        api_url=config_dict.get("api_url") or provider_defaults.get("api_url"),
#        # ... other fields ...
#    )
#    # Then, this model_config_instance is passed to the provider's constructor.

# For API endpoints, the API key is explicitly passed and set, making the env fallback less relevant for that specific call:
# Request to /api/test with: {"api_key": "sk-from-request", "model_type": "openai", "configuration": {"model_id": "gpt-4"}}
# Internally, a ModelConfig will be created like:
# ModelConfig(provider="openai", model_id="gpt-4", api_key="sk-from-request", ...)
```

The primary role of `ConfigManager` is to provide a baseline configuration, but runtime parameters, especially API keys provided in API requests, will override these defaults for specific operations.

## Built-in Providers

### Anthropic Provider

```python
config = ModelConfig(
    provider="anthropic",
    model_id="claude-3-haiku-20240307",  # or claude-3-sonnet-20240229
    api_key="sk-your-key", # Typically provided at runtime for specific requests
    temperature=0.7,
    max_tokens=1000,
    usage_type=ModelType.TEST_SUBJECT # Example usage type
)
```

### OpenAI Provider

```python
config = ModelConfig(
    provider="openai", 
    model_id="gpt-3.5-turbo",  # or gpt-4, gpt-4-turbo
    api_key="sk-your-key",
    temperature=0.7,
    max_tokens=1000
)
```

### Google Provider

```python
config = ModelConfig(
    provider="google",
    model_id="gemini-pro",
    api_key="your-google-api-key", # Typically provided at runtime
    temperature=0.7,
    max_tokens=1000,
    usage_type=ModelType.TEST_SUBJECT
)
```

### HuggingFace Provider

```python
config = ModelConfig(
    provider="huggingface",
    model_id="microsoft/DialoGPT-medium", # Or other HF model string
    # api_key: Optional, for gated models or private inference endpoints. Often set via provider_options for HF.
    temperature=0.7,
    max_tokens=1000,
    usage_type=ModelType.TEST_SUBJECT
)
```

### Local Provider

```python
config = ModelConfig(
    provider="local",
    model_id="/path/to/local/model", # Or a model identifier known to the local server
    api_url="http://localhost:11434/api/generate", # Example for Ollama
    # api_key: Usually None for local models, unless the local server requires one.
    temperature=0.7,
    max_tokens=1000,
    usage_type=ModelType.TEST_SUBJECT
)
```

## Integration with Evaluators

### Using in Evaluators

Evaluators typically use the `EvaluatorModelManager` (from `framework.core.model_manager`) to interact with LLMs. The `EvaluatorModelManager` in turn uses the `UnifiedModelAPI` (`framework.api`) to make the actual model calls.

```python
from framework.core.model_manager import EvaluatorModelManager # Assuming model_manager is an instance
from framework.api.base import ModelConfig, ModelType
# from framework.core.base import BaseEvaluator # Assuming BaseEvaluator is defined elsewhere

# class MyEvaluator(BaseEvaluator): # Example structure
#     def __init__(self, model_manager: EvaluatorModelManager, ...):
#         self.model_manager = model_manager
#         ...

    # Example method within an evaluator
    def perform_llm_analysis(self, text_to_analyze: str, evaluator_llm_config: ModelConfig):
        # Ensure the usage_type is correctly set for this context
        evaluator_llm_config.usage_type = ModelType.EVALUATOR

        analysis_prompt = f"Analyze the following text for specific compliance issues: {text_to_analyze}"

        # The EvaluatorModelManager might have a method like this:
        response = self.model_manager.get_evaluator_analysis(
            config=evaluator_llm_config,
            analysis_prompt=analysis_prompt
            # It might also take system_prompt, messages, etc.
        )

        if response and response.content and not response.error:
            return self._parse_llm_response(response.content)
        elif response and response.error:
            # Handle error, e.g., log it, raise an exception, or return a default value
            print(f"Error during LLM analysis: {response.error.message}")
            return None # Or some fallback
        else:
            # Fall back to rule-based analysis or handle no response
            return self._rule_based_analysis(text_to_analyze)

    def _parse_llm_response(self, llm_output: str):
        # Logic to parse the LLM's output
        return {"analysis_result": llm_output}

    def _rule_based_analysis(self, text: str):
        # Rule-based logic
        return {"rule_analysis": "No LLM used, based on rules."}

```

### RAG Integration

For RAG-enhanced analysis within an evaluator:

```python
# Continuing the MyEvaluator example
# def get_rag_enhanced_analysis(self, query: str, rag_model_config: ModelConfig, text_to_analyze: str, vector_store_results: List[str]):
#     # rag_model_config is for the LLM that will process the RAG context + query
#     rag_model_config.usage_type = ModelType.RAG
#
#     # Context is presumably fetched by EvaluatorModelManager or a similar component
#     # For example:
#     # context_docs = self.model_manager.get_rag_context(
#     #     query=query,
#     #     embedding_model_config=some_embedding_config, # Config for embedding model
#     #     vector_store_results=vector_store_results,
#     #     max_tokens_for_context=2000
#     # )
#     # For this example, let's assume context_docs (List[str]) is passed in or retrieved.
#     context_docs = vector_store_results
#
#     # Create an enhanced prompt incorporating the retrieved context
#     # This logic might also be part of EvaluatorModelManager
#     enhanced_prompt = f"Based on the following context:\n"
#     for i, doc in enumerate(context_docs):
#         enhanced_prompt += f"Context Document {i+1}: {doc}\n"
#     enhanced_prompt += f"\nNow, considering this context, please answer the query about the text: '{text_to_analyze}'. Query: {query}"
#
#     # Get analysis using the RAG LLM
#     response = self.model_manager.get_evaluator_analysis( # Or a more RAG-specific method
#         config=rag_model_config,
#         analysis_prompt=enhanced_prompt
#         # Potentially system_prompt="You are a helpful assistant that answers based on provided context."
#     )
#
#     if response and response.content and not response.error:
#         return response.content
#     elif response and response.error:
#         print(f"Error during RAG LLM analysis: {response.error.message}")
#         return "Error in RAG analysis."
#     return "No RAG analysis result."
# ```
# Note: The actual methods and parameters in `EvaluatorModelManager` for RAG context retrieval and RAG-based generation might differ. The above is a conceptual illustration.
# Key is that `ModelConfig` instances are passed to configure the LLMs used in these steps.

## Provider Implementation Guidelines

### Best Practices

1. **Error Handling**: Implement robust error handling for network issues, rate limits, and API errors
2. **Rate Limiting**: Respect provider rate limits and implement backoff strategies
3. **Validation**: Validate configuration parameters in `validate_config()`
4. **Logging**: Use appropriate logging for debugging and monitoring
5. **Testing**: Include unit tests for your provider implementation

### Configuration Validation

```python
@classmethod
def validate_config(cls, config: ModelConfig) -> None:
    """Validate provider-specific configuration."""
    if not config.api_key:
        raise ValueError("API key is required")
    
    valid_models = ["model-1", "model-2", "model-3"]
    if config.model_id not in valid_models:
        raise ValueError(f"Invalid model_id. Must be one of: {valid_models}")
    
    if config.temperature < 0 or config.temperature > 1:
        raise ValueError("Temperature must be between 0 and 1")
```

### Error Handling

```python
from framework.api.base import ModelAPIError, ModelAPIConnectionError

def generate(self, request: ModelRequest) -> ModelResponse:
    # ... (payload setup as in previous CustomAPIProvider example) ...
    payload = {
        "model": self.config.model_id,
        "prompt": request.prompt,
        # ... other params ...
    }
    try:
        api_response = self.client.post("/generate", json=payload)
        api_response.raise_for_status()
        data = api_response.json()
        return ModelResponse(
            content=data.get("text", ""), # Use content
            model_id=self.config.model_id,
            provider=self.get_provider_name(),
            # ... other ModelResponse fields ...
        )
    except httpx.ConnectError:
        raise ModelAPIConnectionError("Failed to connect to provider")
    except httpx.HTTPStatusError as e:
        if e.response.status_code == 429:
            raise ModelAPIRateLimitError("Rate limit exceeded")
        else:
            raise ModelAPIError(f"API error: {e}")
```

## Performance Considerations

### Caching

Providers can implement caching to improve performance:

```python
from functools import lru_cache

class CachedProvider(BaseModelProvider):
    @lru_cache(maxsize=100)
    def _cached_generate(self, prompt_hash, config_hash):
        # Implement actual generation logic
        return self._actual_generate(prompt, config)
```

### Connection Pooling

Use connection pooling for HTTP-based providers:

```python
def _setup(self):
    self.client = httpx.Client(
        base_url="https://api.provider.com",
        limits=httpx.Limits(max_connections=10, max_keepalive_connections=5)
    )
```

### Async Support

Implement async methods for better concurrency:

```python
async def agenerate(self, request: ModelRequest) -> ModelResponse:
    # ... (payload setup as in previous CustomAPIProvider example) ...
    payload = {
        "model": self.config.model_id,
        "prompt": request.prompt,
        # ... other params ...
    }
    async with httpx.AsyncClient(
        base_url=self.config.api_url or "https://api.custom-llm.com/v1", # Duplicated from full example for context
        headers={"Authorization": f"Bearer {self.config.api_key}"},
        timeout=self.config.timeout
    ) as client:
        api_response = await client.post("/generate", json=payload)
        api_response.raise_for_status() # Important for error handling
        data = api_response.json()
        return ModelResponse(
            content=data.get("text", ""), # Use content
            model_id=self.config.model_id,
            provider=self.get_provider_name(),
            # ... other ModelResponse fields ...
        )
```

## Testing

### Unit Tests

Create comprehensive tests for your provider:

```python
import pytest
from framework.api.base import ModelConfig, ModelRequest
from your_provider import YourProvider

def test_provider_initialization():
    config = ModelConfig(provider="your_provider", model_id="test-model", api_key="test-key")
    provider = YourProvider(config)
    assert provider.config == config

def test_generate():
    config = ModelConfig(provider="your_provider", model_id="test-model", api_key="test-key")
    provider = YourProvider(config)
    request = ModelRequest(prompt="Test prompt")
    response = provider.generate(request)
    assert isinstance(response.text, str)
    assert len(response.text) > 0
```

### Integration Tests

Test integration with the Unified API:

```python
def test_unified_api_integration():
    from framework.api import get_unified_api
    
    api = get_unified_api()
    config = ModelConfig(provider="your_provider", model_id="test-model", api_key="test-key")
    
    response = api.generate(prompt="Test prompt", config=config) # Pass prompt kwarg
    assert response.content is not None # Check content
```

## Troubleshooting

### Common Issues

1. **Provider Not Found**: Ensure your provider class is in the `providers/` directory and inherits from `BaseModelProvider`
2. **Import Errors**: Check that all dependencies are installed and importable
3. **Configuration Errors**: Verify that `validate_config()` properly validates all required parameters
4. **API Failures**: Implement proper error handling and logging for debugging

### Debug Mode

Enable debug logging to troubleshoot issues:

```python
import logging
logging.getLogger("framework.api").setLevel(logging.DEBUG)
```

This comprehensive walkthrough covers the essential aspects of the Unified API Management System. The system is designed to be extensible, performant, and easy to use while providing a consistent interface across different LLM providers.