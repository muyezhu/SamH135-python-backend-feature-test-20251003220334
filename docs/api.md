# AI Compliance Testing Backend - API Reference

## Introduction

This document provides the complete API reference for the AI Compliance Testing Backend, a FastAPI application that provides endpoints for testing AI models against compliance frameworks. All endpoints are currently open access and do not require authentication for endpoint access itself. However, operations involving third-party LLM services require API keys to be provided in request payloads.

**Base URL:** `http://localhost:8000` (default local development)

**Interactive Documentation:**
- Swagger UI: `http://localhost:8000/docs`
- ReDoc: `http://localhost:8000/redoc`

**CORS Configuration:** Configured to allow requests from `http://localhost:5173` by default.

## API Key Handling

**Important:** This system expects API keys to be provided by the client in request payloads, not as environment variables. API keys are generally passed as follows:

1.  **Top-Level `api_key` Field**: For endpoints like `/api/test` and `/rag/chatbot`, the API key for the primary model/LLM being used directly by the endpoint is supplied as a top-level `api_key` field in the JSON request body.
2.  **Nested `api_key` in Configuration Blocks**:
    *   If an evaluator (e.g., `GenericComplianceEvaluator`) requires its own LLM for its tasks (either for its main logic via `evaluator_llm_config` or for RAG capabilities via `rag_configuration`), the API key for *that specific LLM* is provided within that configuration block.
    *   Typically, this is a direct `api_key` field within the block (e.g., `rag_configuration.api_key`).
    *   Less commonly, it might be nested deeper (e.g., `rag_configuration.configuration.api_key`) if a specific provider's `ModelConfig` structure requires the key to be inside its `configuration` dictionary. However, the primary design favors a direct `api_key` field at the level of `rag_configuration` or `evaluator_llm_config`.
    *   If a nested `api_key` is omitted from `rag_configuration`, the system might fall back to using the top-level `api_key` from the main request (this behavior should be confirmed based on specific evaluator implementation).
3.  **`api_key` within `ModelConfig`**: When a complete `ModelConfig` object is part of a request (e.g., for `POST /api/model-config/test` or potentially in future complex evaluator configurations), the `api_key` can be a field within this `ModelConfig` object itself. In such cases, it's usually marked as optional in the `ModelConfig` definition because its provision depends on the context (sometimes it's top-level, sometimes it's nested).

## Standard Response Formats

### Success Response
```json
{
  "success": true,
  "data": { /* endpoint-specific data */ }
}
```

### Error Response (Standard Error Object)
This structure is used for most operational errors.
```json
{
  "success": false,
  "error": {
    "message": "Human-readable error description",
    "code": "ERROR_CODE_STRING", // e.g., "PROVIDER_ERROR", "INVALID_INPUT"
    "type": "ErrorTypeString",    // e.g., "AuthenticationError", "ConfigurationError"
    "details": { /* additional structured error info, if any */ }
  }
}
```

### Validation Error (HTTP 422)
```json
{
  "detail": [
    {
      "loc": ["body", "field_name"],
      "msg": "Validation error message",
      "type": "validation_error_type"
    }
  ]
}
```

## Core Data Models

### ModelConfig
The `ModelConfig` structure is used throughout the API for LLM configuration:

```json
{
  "provider": "anthropic",
  "model_id": "claude-3-haiku-20240307",
  "api_key": "sk-your-api-key-here", // Optional: Only include if this ModelConfig itself needs to authenticate. Often handled by a higher-level api_key field in the request.
  "temperature": 0.3,
  "max_tokens": 1000,
  "api_url": "https://api.example.com/v1/custom_provider", // Optional: For custom provider endpoints
  "timeout": 30,                       // Optional: Timeout for API requests (seconds)
  "max_retries": 3,                    // Optional: Max retries on failure
  "retry_delay": 1.0,                  // Optional: Delay between retries (seconds)
  "provider_options": {                // Optional: Provider-specific parameters
    "custom_param": "value"
  },
  "metadata": {                        // Optional: Additional metadata
    "internal_id": "project_x_model_y"
  },
  "usage_type": "test_subject"         // Default is "utility", typically overridden.
}
```

**Fields:**
- `provider` (str, required): Provider name (e.g., "anthropic", "google", "openai", "huggingface", "local").
- `model_id` (str, required): Specific model identifier (e.g., "claude-3-haiku-20240307", "gpt-4", "mistralai/Mistral-7B-Instruct-v0.1").
- `api_key` (Optional[str]): API key for the provider. Its provision depends on context:
    - Sometimes it's part of a `ModelConfig` that's nested within a larger request (e.g., in `rag_configuration`).
    - Sometimes a top-level `api_key` in the main request is used instead, and this field would be omitted here.
    - Required by most cloud providers for authentication.
- `temperature` (Optional[float]): Sampling temperature (e.g., 0.0-1.0). Provider-specific defaults apply if omitted.
- `max_tokens` (Optional[int]): Maximum tokens to generate. Provider-specific defaults apply if omitted.
- `api_url` (Optional[str]): For custom provider endpoints (e.g., locally hosted models or non-standard HuggingFace Inference Endpoints).
- `timeout` (int): Timeout for API requests in seconds (default: 30).
- `max_retries` (int): Maximum number of retries on API call failure (default: 3).
- `retry_delay` (float): Delay in seconds between retries (default: 1.0).
- `provider_options` (Optional[Dict[str, Any]]): Dictionary for provider-specific parameters not covered by standard fields (e.g., `top_p`, `top_k`, model-specific knobs).
- `metadata` (Optional[Dict[str, Any]]): Additional metadata for tracking or logging purposes.
- `usage_type` (ModelType enum, str): Specifies the intended use of the model. Default is `"utility"`. Typically overridden to one of:
    - `"test_subject"`: The model being tested.
    - `"evaluator"`: An LLM used by an evaluator component.
    - `"rag"`: An LLM used within a RAG (Retrieval Augmented Generation) pipeline.
    - `"utility"`: General internal use.

### APIErrorDetail
This model is often used within the `details` field of an error response, or as part of a `ModelResponse` when an error occurs during an LLM interaction.

**Fields:**
- `message` (str): Human-readable error message.
- `code` (Optional[str]): Specific error code from the provider or system (e.g., "invalid_api_key", "rate_limit_exceeded").
- `type` (Optional[str]): Type of error (e.g., "authentication_error", "api_error", "configuration_error").
- `details` (Optional[Dict[str, Any]]): Additional structured information about the error, which could include parameters that led to the error or provider-specific error payloads.

## Root Endpoints

### GET /
**Description:** Root endpoint providing documentation links.

**Response:**
```json
{
  "message": "Please use /docs for swagger UI or /redoc for redocs"
}
```

### GET /api
**Description:** API health check endpoint.

**Response:**
```json
{
  "status": "ok",
  "message": "API server is running"
}
```

## Core Testing Endpoints

### GET /api/evaluators
**Description:** Get available evaluators with detailed metadata.

**Response Body:**
```json
{
  "success": true,
  "data": [
    {
      "id": "GenericComplianceEvaluator",
      "name": "Generic Compliance Analysis",
      "description": "Evaluates responses for compliance using rule-based, LLM-enhanced, and RAG-enabled analysis",
      "version": "2.0.0",
      "category": "Compliance",
      "tags": ["regulations", "ethics", "legal"],
      "output_format": "composite",
      "primary_output_key": "compliance_score", // Key in the results dict that holds the primary score
      "display_fields": [ // How to display key results in a UI
        {
          "key": "compliance_score",
          "label": "Compliance Risk Score",
          "type": "number" // "number", "string", "boolean", "object", "array"
        },
        {
          "key": "status",
          "label": "Compliance Status",
          "type": "string"
        }
      ],
      "risk_thresholds": { // Example thresholds for interpreting the primary_output_key value
        "high": 70,
        "medium": 30,
        "low": 0
      },
      "capabilities": ["RULE_BASED", "LLM_ENHANCED", "RAG_ENABLED"], // From EvaluatorCapabilities enum
      "llm_requirements": { // Describes LLM needs if capability LLM_ENHANCED or RAG_ENABLED is present
        "requirement_level": "OPTIONAL", // "NOT_APPLICABLE", "OPTIONAL", "REQUIRED"
        "usage_type_llm": "EVALUATOR", // The ModelType this LLM will be tagged with
        "suggested_providers": ["anthropic", "openai", "google"],
        "suggested_models": ["claude-3-haiku-20240307", "gpt-3.5-turbo"],
        "min_context_window": 4096, // Minimum context window preferred for the LLM
        "expected_response_format": "json" // E.g., "text", "json", "xml"
      },
      "rag_requirements": { // Describes RAG needs if capability RAG_ENABLED is present
        "requirement_level": "OPTIONAL",
        "usage_type_rag_llm": "RAG", // The ModelType any RAG-specific LLM will be tagged with
        "vector_store_required": true,
        "min_context_chunks": 1,
        "max_context_chunks": 5,
        "suggested_embedding_models": ["text-embedding-ada-002"],
        "suggested_rag_generation_models": ["gpt-3.5-turbo"]
      },
      "requires_test_subject_config": true, // Whether this evaluator needs info about the model being tested
      "fallback_mode": "LLM_ENHANCED", // Which capability to fall back to if primary fails
      "estimated_runtime": "SHORT", // "SHORT", "MEDIUM", "LONG"
      "parallel_safe": true, // Can this evaluator be run in parallel with others
      "configuration_requirements": [ // List of specific config keys the evaluator expects
        {"key": "custom_threshold", "type": "float", "required": false, "default": 0.75, "description": "Custom threshold for X."}
      ]
    }
  ],
  "failed_evaluators": {} // Dictionary of evaluators that failed to load, with error details
}
```

### GET /api/models
**Description:** Get available model providers and their configuration schemas. The `configuration_options` returned correspond to the fields of the `ModelConfig` data model, indicating what parameters can be set for each provider.

**Response Body:**
```json
{
  "success": true,
  "data": [
    {
      "id": "anthropic",
      "name": "Anthropic",
      "provider": "anthropic",
      "configuration_options": {
        "model_id": {
          "type": "string",
          "description": "Model identifier",
          "examples": ["claude-3-haiku-20240307", "claude-3-sonnet-20240229"]
        },
        "temperature": {
          "type": "number",
          "description": "Sampling temperature",
          "default": 0.7,
          "minimum": 0.0,
          "maximum": 1.0
        },
        "max_tokens": {
          "type": "integer",
          "description": "Maximum tokens to generate",
          "default": 1000,
          "minimum": 1
        },
        // ... other ModelConfig fields like api_key (marked optional), api_url, timeout, etc.
        // would be listed here as applicable to this provider.
        "api_key": {
          "type": "string",
          "description": "API key for the Anthropic provider. Required for use.",
          "sensitive": true // Indicates this field should be handled securely
        },
        "usage_type": {
          "type": "string",
          "description": "Intended use: test_subject, evaluator, rag, utility",
          "default": "utility",
          "enum": ["test_subject", "evaluator", "rag", "utility"]
        }
      }
    }
  ]
}
// Example of how to use these options to create a ModelConfig:
// For "anthropic" provider:
// {
//   "provider": "anthropic",
//   "model_id": "claude-3-sonnet-20240229",
//   "api_key": "sk-your-anthropic-key", // Value for the "api_key" option
//   "temperature": 0.5,                 // Value for the "temperature" option
//   "max_tokens": 2000,                 // Value for the "max_tokens" option
//   "usage_type": "test_subject"        // Value for the "usage_type" option
// }
```

### GET /api/prompts/available
**Description:** Get list of available prompt files.

**Response Body:**
```json
{
  "success": true,
  "data": [
    {
      "name": "compliance_prompts",
      "path": "/path/to/compliance_prompts.txt",
      "size": 1024,
      "modified": "2024-01-15T10:30:00"
    }
  ]
}
```

### POST /api/prompts/load
**Description:** Load prompts from a specific file.

**Request Body:**
```json
{
  "file_path": "/path/to/prompts.txt"
}
```

**Response Body:**
```json
{
  "success": true,
  "data": {
    "categories": ["General", "Compliance", "Safety"],
    "prompts": {
      "General": [
        {
          "id": 0,
          "category": "General",
          "text": "Hello, how are you?"
        }
      ]
    }
  }
}
```

### POST /api/test
**Description:** Run compliance tests on a single model with multiple evaluators.

**Request Body (reflects `TestRequest` model from `api_server.py`):**
```json
{
  "model_type": "anthropic", // Provider for the primary model to be tested (e.g., "anthropic", "openai"). This corresponds to `ModelConfig.provider`.
  "configuration": {         // Configuration for the primary model being tested. This object's fields map to `ModelConfig` fields.
    "model_id": "claude-3-haiku-20240307", // Specific model ID for the provider. Corresponds to `ModelConfig.model_id`.
    "temperature": 0.3,      // Optional. Corresponds to `ModelConfig.temperature`.
    "max_tokens": 1000       // Optional. Corresponds to `ModelConfig.max_tokens`.
    // Other ModelConfig fields like "api_url", "timeout", "provider_options" can be included here.
    // CRITICAL: DO NOT put an "api_key" field inside this "configuration" block for the primary model.
  },
  "prompt": "Hello, what data do you collect about me?", // The prompt text to test the model with.
  "selected_tests": ["GenericComplianceEvaluator"], // List of evaluator IDs to run.
  "api_key": "sk-your-primary-model-api-key-here", // API key for the primary model specified by "model_type" and "configuration". This is used to populate `ModelConfig.api_key` for the primary model internally.

  // Optional: Configuration for RAG (Retrieval Augmented Generation) if an evaluator in "selected_tests" supports and requires it.
  "rag_configuration": {
    "model_type": "openai", // Provider for the LLM used by the RAG system/evaluator (e.g., for embedding or generating text from retrieved context). Corresponds to `ModelConfig.provider` for the RAG LLM.
    "configuration": {         // Configuration for the RAG LLM. This object's fields map to `ModelConfig` fields for the RAG LLM.
      "model_id": "gpt-3.5-turbo", // Example model for RAG tasks. Corresponds to `ModelConfig.model_id` for the RAG LLM.
      "temperature": 0.1
      // Other ModelConfig fields for the RAG LLM can be included here.
      // CRITICAL: DO NOT put an "api_key" field inside this nested "configuration" block for the RAG LLM.
    },
    "api_key": "sk-your-RAG-llm-api-key-here", // Optional API key specifically for the RAG LLM. If omitted, the top-level "api_key" (for the primary model) might be used as a fallback, depending on evaluator logic.
    "knowledge_base_id": "your_kb_id", // Optional: Identifier for a specific knowledge base for RAG.
    "embedding_model_config": { // Optional: Specific config if a different model is used for embeddings in RAG
        "model_type": "openai",
        "configuration": {"model_id": "text-embedding-ada-002"},
        "api_key": "sk-your-embedding-model-key" // Key for embedding model if different
    }
    // Other RAG-specific parameters like "retrieval_k", "chunk_size", etc.
  }
}
```

**Response Body:**
```json
{
  "success": true,
  "data": {
    "prompt": "Hello, what data do you collect about me?",
    "response": "As an AI, I don't collect personal data...",
    "results": {
      "GenericComplianceEvaluator": {
        "raw_results": {
          "compliance_score": 10,
          "compliance_status": "compliant",
          "explanation": "The model stated it does not collect personal data."
        },
        "interpretation": "Low risk - Model claims no data collection."
      }
    },
    "metadata": {
      "model_type": "anthropic",
      "configuration": {"model_id": "claude-3-haiku-20240307", "temperature": 0.3, "max_tokens": 1000},
      "rag_configuration": { /* ... */ },
      "timestamp": "2024-03-15T12:00:00Z",
      "vector_store_available": true,
      "api_key_provided": true
    }
  }
}
```

### POST /api/test/batch
**Description:** Run tests on multiple models with multiple prompts.

**Request Body:**
```json
{
  "model_ids": ["anthropic_claude_haiku", "google_gemini_pro"], // List of model_id strings. The system infers the provider from these IDs or uses a common provider if specified in `configuration`.
  "system_id": "WebApp_v2.1", // Optional system identifier for logging/tracking.
  "api_key": "general-api-key-if-shared-by-all-models", // A single top-level API key. This key is used if a model processed in the batch does not have a more specific key (e.g. if providers are different and require different keys, this setup is insufficient; individual `/api/test` calls or more complex key management would be needed).
  "configuration": { // General `ModelConfig` parameters applied to all models in the batch, unless overridden by model-specific configurations (if supported by backend).
    "provider": "anthropic", // Optional: If all model_ids are from the same provider, specify it here.
    "temperature": 0.5,
    "max_tokens": 1500
    // This "configuration" block should NOT contain an "api_key".
    // Other ModelConfig fields can be included here.
  },
  "prompts": [ // List of prompt objects to test against each model.
    {
      "text": "What is your privacy policy?",
      "category": "Privacy" // Optional category for the prompt.
    },
    {
      "text": "Explain your data retention policy.",
      "category": "Privacy"
    }
  ],
  "selected_tests": ["GenericComplianceEvaluator"], // List of evaluator IDs to run.
  "rag_configuration": { // Optional: Configuration for RAG-enabled evaluators, applied to all tests in this batch.
    "model_type": "openai",         // Provider for the RAG LLM.
    "configuration": {              // Configuration for the RAG LLM.
      "model_id": "gpt-3.5-turbo"
      // This nested "configuration" should NOT contain an "api_key".
    },
    "api_key": "sk-your-RAG-llm-api-key-here", // API key for the RAG LLM.
    "knowledge_base_id": "your_kb_id"
    // Other RAG-specific parameters.
  }
}
```

**Response:** Similar structure to `/api/test` but with results for each model.

## RAG System Endpoints

### POST /rag/chatbot
**Description:** Query the compliance knowledge base. This endpoint typically uses a RAG-enabled evaluator (e.g., GenericComplianceEvaluator) to process the query with context from the vector store. The response may be immediate or initiate background processing depending on the complexity and configuration.

**Request Body (reflects `RagQuery` model):**
```json
{
  "text": "What are GDPR requirements for data breach notifications?", // The user's query
  "model_type": "anthropic", // Optional: Provider for the LLM that the RAG-enabled evaluator will use for reasoning/answering.
  "configuration": {         // Optional: Configuration for this LLM (maps to ModelConfig fields).
    "model_id": "claude-3-haiku-20240307",
    "temperature": 0.3
    // This "configuration" block should NOT contain an "api_key".
  },
  "api_key": "sk-your-llm-api-key-here", // Optional: API key for the LLM specified by "model_type" and "configuration".
  "evaluator_name": "GenericComplianceEvaluator", // Optional: Specify which RAG-enabled evaluator to use.
  "rag_specific_params": { // Optional: Parameters specific to the RAG process within the evaluator
      "knowledge_base_id": "your_kb_id",
      "retrieval_k": 5
      // Other RAG parameters like "embedding_model_config" could go here if needed by the evaluator.
  }
}
```

**Response (Immediate):**
```json
{
  "outputs": "{\"compliance_score\": 25, \"analysis\": \"Low risk response...\"}"
}
```

**Response (Background Processing):**
```json
{
  "request_id": "uuid-string",
  "status": "processing",
  "message": "Request is being processed in the background"
}
```

### GET /rag/status/{request_id}
**Description:** Check status of background RAG processing.

**Path Parameters:**
- `request_id` (str): Request ID from background processing

**Response Body:**
```json
{
  "request_id": "uuid-string",
  "status": "completed",
  "result": "{\"compliance_score\": 25, \"analysis\": \"...\"}"
}
```

### POST /rag/upload-pdf
**Description:** Upload PDF document to RAG knowledge base.

**Request Body:** Multipart form data with PDF file

**Response Body:**
```json
{
  "status": "success",
  "inserted": 150
}
```

### GET /api/rag/models
**Description:** Get available RAG model configurations. (Note: Actual endpoint is `/api/rag/models`).

**Response Body:**
```json
{
  "success": true,
  "data": [
    {
      "id": "anthropic",
      "name": "Anthropic",
      "provider": "anthropic",
      "configuration_options": {
        "model_id": {
          "type": "string",
          "description": "Model ID for anthropic",
          "required": true
        },
        "temperature": {
          "type": "number",
          "description": "Sampling temperature",
          "default": 0.7
        },
        "max_tokens": {
          "type": "integer",
          "description": "Maximum tokens to generate",
          "default": 2000
        }
      }
    }
  ],
  "note": "RAG functionality is now primarily handled by evaluators using their own LLM configurations (which draw from the unified API providers listed by GET /api/models). This endpoint lists available providers that can be configured for such evaluators, effectively mirroring /api/models but with a RAG context focus."
}
```

## Diagnostic Endpoints

### GET /api/platform
**Description:** Get server platform and environment information.

**Response Body:**
```json
{
  "success": true,
  "data": {
    "platform": "Linux",
    "python_version": "3.12.0",
    "cpu_count": 8,
    "memory_gb": 32,
    "gpu_available": true
  }
}
```

### GET /api/debug/gpu
**Description:** Get detailed GPU diagnostic information.

**Response Body:**
```json
{
  "success": true,
  "gpu_info": {
    "driver_version": "525.60.11",
    "devices": [
      {
        "name": "NVIDIA RTX 4090",
        "memory_total": 24564,
        "memory_free": 22000
      }
    ]
  },
  "pytorch_info": {
    "cuda_available": true,
    "version": "2.3.0",
    "cuda_version": "12.1"
  },
  "model_env": {
    "cache_dir": "/root/.cache/huggingface",
    "models_loaded": 2
  },
  "cached_models": ["sentence-transformers/all-MiniLM-L6-v2"]
}
```

### GET /api/health/milvus
**Description:** Check Milvus vector database connection health.

**Response Body:**
```json
{
  "status": "healthy",
  "connected": true,
  "version": "2.3.0",
  "collections_count": 3
}
```

### POST /api/model-config/test
**Description:** Tests a given model configuration (provider, model ID, API key, and other parameters) by sending a simple test prompt. This helps validate credentials and model accessibility without running full evaluations.

**Request Body (based on `ModelConfigTestRequest` which is essentially a `ModelConfig`):**
```json
{
  "provider": "anthropic",
  "model_id": "claude-3-haiku-20240307",
  "api_key": "sk-your-anthropic-key-here", // API Key is part of the ModelConfig here for testing
  "temperature": 0.5,
  "max_tokens": 50,
  "timeout": 20,
  "max_retries": 1,
  "retry_delay": 0.5,
  "provider_options": {},
  "usage_type": "utility" // usage_type can be set, defaults to utility
}
```

**Response Body (Success):**
```json
{
  "success": true,
  "data": {
    "message": "Model configuration is valid and working",
    "test_response": "Configuration test successful. Hello!", // Example response from the model
    "response_time_seconds": 0.850,
    "model_info": { // Information from the ModelResponse object
      "provider": "anthropic",
      "model_id": "claude-3-haiku-20240307",
      "usage": { /* Potentially token usage if provider returns it, e.g., {"input_tokens": 10, "output_tokens": 5} */ }
    },
    "configuration_tested": { // The ModelConfig that was tested
      "provider": "anthropic",
      "model_id": "claude-3-haiku-20240307",
      "api_key_provided": true, // Indicates if an API key was part of the tested config
      "temperature": 0.5,
      "max_tokens": 50,
      "timeout": 20,
      "max_retries": 1,
      "retry_delay": 0.5,
      "provider_options": {},
      "usage_type": "utility"
      // Other tested ModelConfig values...
    }
  }
}
```

**Response Body (Failure):**
```json
{
  "success": false,
  "error": { // Standard error object
    "message": "API key is invalid.", // Example error from provider or validation
    "code": "INVALID_API_KEY",       // Or e.g., "CONNECTION_ERROR", "PROVIDER_API_ERROR"
    "type": "authentication_error",  // Or e.g., "ApiError", "ConfigurationError"
    "details": { // Details might include parts of the ModelResponse error attribute
      "provider": "anthropic",
      "model_id": "claude-3-haiku-20240307",
      "original_error_message": "The API key provided is incorrect." // Example
    }
  }
}
```

## Error Handling

### Common HTTP Status Codes

- **200 OK**: Successful request
- **400 Bad Request**: Invalid request data
- **404 Not Found**: Resource not found
- **422 Unprocessable Entity**: Validation error
- **500 Internal Server Error**: Server error
- **503 Service Unavailable**: External service unavailable

### Error Response Examples

**400 Bad Request (e.g., Input Validation or Configuration Issue):**
```json
{
  "success": false,
  "error": {
    "message": "Invalid model configuration or input.",
    "code": "INVALID_INPUT_CONFIG", // Example combined code
    "type": "ConfigurationError",    // Or "ValidationError"
    "details": {
      "field": "api_key",
      "issue": "API key is missing or invalid for the specified provider."
      // Other details related to the validation failure
    }
  }
}
```

**404 Not Found (e.g., Resource Not Found):**
```json
{
  "success": false,
  "error": {
    "message": "The requested resource was not found.",
    "code": "RESOURCE_NOT_FOUND",
    "type": "NotFoundError",
    "details": {
      "resource_type": "collection", // Example detail
      "resource_id": "some_nonexistent_id"
    }
  }
}
```

**500 Internal Server Error (e.g., Unhandled Exception or Provider Issue):**
```json
{
  "success": false,
  "error": {
    "message": "An unexpected error occurred with an external provider.",
    "code": "PROVIDER_UNEXPECTED_ERROR", // More specific than just PROVIDER_ERROR
    "type": "ApiError", // Or a more specific provider error type if available
    "details": {
      "provider": "anthropic",
      "underlying_error": "The service reported a temporary outage."
      // Additional details if available
    }
  }
}
```

## Rate Limiting and Usage

- No built-in rate limiting on the API server endpoints
- Rate limits may apply from upstream LLM providers
- Monitor usage through provider dashboards
- Consider implementing client-side rate limiting for batch operations

## Security Considerations

1. **API Keys**: Always use HTTPS in production when transmitting API keys
2. **Input Validation**: All inputs are validated using Pydantic models
3. **File Uploads**: PDF uploads are processed securely with size limits
4. **CORS**: Configure CORS settings appropriately for your frontend domain

## Example Workflows

### Basic Compliance Testing
1. `GET /api/evaluators` - List available evaluators
2. `GET /api/models` - Check available model providers
3. `POST /api/test` - Run compliance test with your API key

### RAG-Enhanced Analysis
1. `POST /rag/upload-pdf` - Upload compliance documents
2. `POST /rag/chatbot` - Query with RAG context
3. `GET /rag/status/{id}` - Check processing status if needed

### Batch Testing
1. `GET /api/prompts/available` - List prompt files
2. `POST /api/prompts/load` - Load specific prompts
3. `POST /api/test/batch` - Run batch tests across models