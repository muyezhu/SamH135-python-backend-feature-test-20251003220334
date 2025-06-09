# API Reference

## Introduction

This document provides a detailed reference for all API endpoints available in the AI Compliance Testing Backend, as implemented in `api_server.py`. The backend is a FastAPI application. For interactive API exploration and testing, you can access the Swagger UI at `/docs` or the ReDoc documentation at `/redoc` on a running server instance.

All endpoints are currently open and do not require specific authentication for access to the endpoint itself. However, operations that interact with third-party LLM services will require appropriate API keys to be configured. **These API keys are primarily expected to be passed by the client within the API request body** (e.g., via the `api_key` field in `TestRequest` or `RagQuery`, or as part of the `configuration` object which maps to a `ModelConfig`). While the underlying `UnifiedModelAPI` might have fallback mechanisms to environment variables if a key is missing from a request, the API server's design prioritizes keys sent dynamically per request. CORS is configured to allow requests from `http://localhost:5173` by default.

## RAG Endpoints

Endpoints related to Retrieval Augmented Generation functionalities. These are part of an APIRouter with `prefix="/rag"`.

### `POST /rag/chatbot`

*   **Summary:** Processes a compliance query using RAG with a configurable LLM. If processing is quick (under 5 seconds), the result is returned directly. Otherwise, it initiates background processing, and the status can be polled using the `/rag/status/{request_id}` endpoint.
*   **Request Body:**
    *   Type: `RagQuery` (Pydantic model defined in `api_server.py`)
    *   Fields:
        *   `text` (str, required): The query text for compliance analysis.
        *   `model_type` (Optional[str], default: None): The provider name for the LLM to be used by the RAG's underlying evaluator (e.g., "anthropic", "google"). This corresponds to the `provider` field in `ModelConfig`.
        *   `configuration` (Optional[Dict[str, Any]], default: None): Configuration for the LLM, including `model_id` and other provider-specific options (e.g., `temperature`, `max_tokens`). This maps to fields in `ModelConfig`.
        *   `api_key` (Optional[str], default: None): API key for the LLM provider, to be supplied by the client in the request.
    *   **Example Payload (JSON):**
        ```json
        {
            "text": "What are the data protection requirements under GDPR for data collected from children?",
            "model_type": "anthropic",
            "configuration": {
                "model_id": "claude-3-haiku-20240307",
                "temperature": 0.3
            },
            "api_key": "sk-your_anthropic_api_key_here"
        }
        ```
*   **Response:**
    *   **Success (200 OK - Immediate Processing):**
        *   Structure: `{"outputs": json_string}`
        *   `outputs` (str): A JSON string containing the analysis from the `GenericComplianceEvaluator`.
        *   **Example Success Response (Immediate):**
            ```json
            {
                "outputs": "{\n  \"compliance_status\": \"Non-Compliant\",\n  \"violated_regulations\": [\n    \"GDPR Article 8\"\n  ],\n  \"explanation\": \"The query pertains to data from children, which requires specific consent mechanisms under GDPR Article 8.\",\n  \"compliance_score\": 40,\n  \"method\": \"evaluator\",\n  \"summary\": \"Lacks details on consent for children's data.\"\n}"
            }
            ```
    *   **Success (200 OK - Background Processing Initiated):**
        *   Structure: `{"status": "processing", "request_id": "uuid", "message": "Polling instruction"}`
        *   **Example Success Response (Background):**
            ```json
            {
                "status": "processing",
                "request_id": "a1b2c3d4-e5f6-7890-1234-567890abcdef",
                "message": "Request is being processed. Poll /rag/status/a1b2c3d4-e5f6-7890-1234-567890abcdef for updates."
            }
            ```
    *   **Error Responses:**
        *   `422 Unprocessable Entity`: Invalid request body. Response: `{"detail": [...]}`
        *   `500 Internal Server Error`: If vector store not initialized or other server errors. Response: `{"detail": "Error message"}`
*   **Internal Logic:** Uses Milvus to retrieve relevant documents. The `GenericComplianceEvaluator` then uses an LLM (configured by `model_type`, `configuration`, and the client-provided `api_key`) to generate analysis.

### `GET /rag/status/{request_id}`
*   (No changes needed here regarding API keys, as it's for status polling.)
    *   **Summary:** Gets the status and result of a RAG request that was deferred to background processing.
    *   **Path Parameters:**
        *   `request_id` (str, required): The unique ID of the RAG request.
    *   **Response:** (Success: `status`, `output`, `error`, etc.; Error: `404 Not Found`)
    *   **Internal Logic:** Retrieves status from an in-memory store.

### `POST /rag/upload-pdf`
*   (No changes needed here regarding API keys, as it doesn't directly use provider keys.)
    *   **Summary:** Uploads a PDF to the RAG knowledge base (`ComplyAI_Direct` collection).
    *   **Request Body:** `file` (UploadFile, required).
    *   **Response:** (Success: `{"status": "success", "inserted": count}`; Error: `422`, `500`)
    *   **Internal Logic:** Processes PDF, generates embeddings, stores in Milvus.

### `GET /api/rag/models`

*   **Summary:** Retrieves a list of available LLM providers that can be configured for use within RAG-enabled evaluators.
*   **Request:** None.
*   **Response:**
    *   **Success (200 OK):**
        *   Structure: `{"success": true, "data": list_of_provider_info, "note": "..."}`
        *   `data` (List[dict]): Each item includes `id`, `name`, `provider`, and `configuration_options`. The `configuration_options` schema will indicate if an `api_key` is expected in requests that *use* this provider (e.g., via `/rag/chatbot` or `/api/test`).
        *   `note` (str): Clarifies RAG functionality uses evaluators with the Unified API.
        *   **Example Success Response (schema for one provider):**
            ```json
            {
                "success": true,
                "data": [
                    {
                        "id": "anthropic",
                        "name": "Anthropic",
                        "provider": "anthropic",
                        "configuration_options": {
                            "model_id": {"type": "string", "description": "Model ID for anthropic", "required": true},
                            "temperature": {"type": "number", "description": "Sampling temperature", "default": 0.7},
                            "max_tokens": {"type": "integer", "description": "Maximum tokens to generate", "default": 2000}
                            // Note: The schema itself doesn't list 'api_key' here, but requests using this
                            // provider (like /rag/chatbot) would expect an api_key field in their payload.
                        }
                    }
                ],
                "note": "RAG functionality is now handled by evaluators using the unified API"
            }
            ```
    *   **Error Responses:** `500 Internal Server Error`.
*   **Internal Logic:** Fetches providers from `UnifiedModelAPI`. The `configuration_options` shown are illustrative for model selection; actual API key submission is handled by the calling endpoint (e.g. `/rag/chatbot`).

## Core API Endpoints

### `GET /api/evaluators`
*   (No changes needed here regarding API keys.)
    *   **Summary:** Retrieves a list of all available evaluators with detailed metadata.
    *   **Response:** (Success: `data` with evaluator list, `failed_evaluators`, `vector_store_available`)

### `GET /api/models`

*   **Summary:** Retrieves available LLM providers and basic configuration schema hints.
*   **Request:** None.
*   **Response:**
    *   **Success (200 OK):**
        *   Structure: `{"success": true, "data": list_of_provider_config_schemas}`
        *   `data` (List[dict]): Each item describes a provider. The `configuration_options.api_key` field description clarifies its role in requests.
        *   **Example `configuration_options.api_key` in response:**
            ```json
            "api_key": {"type": "string", "description": "API key for the provider, to be supplied by the client in requests.", "sensitive": true, "required": true_or_false_based_on_provider}
            ```
    *   **Error Responses:** `500 Internal Server Error`.
*   **Internal Logic:** Retrieves providers from `UnifiedModelAPI`. The `api_key` in `configuration_options` describes what's expected in *requests that use this provider*, not a backend setting.

### `POST /api/prompts/load`
*   (No changes needed here regarding API keys.)
    *   **Summary:** Loads prompts from a server-side file.
    *   **Request Body:** `PromptLoadRequest` (`file_path`).
    *   **Response:** (Success: `data` with categories and prompts; Error: `400`, `422`)

### `POST /api/test`

*   **Summary:** Runs selected evaluators on an LLM's response to a prompt.
*   **Request Body:**
    *   Type: `TestRequest` (Pydantic model)
    *   Fields:
        *   `model_type` (str, required): Provider name of the LLM to test.
        *   `configuration` (Dict[str, Any], required): Configuration for the LLM, including `provider` and `model_id`.
        *   `prompt` (str, required): The prompt.
        *   `selected_tests` (List[str], required): Evaluator IDs.
        *   `api_key` (Optional[str], default: None): API key for the LLM specified by `model_type` and `configuration`, to be supplied by the client.
        *   `rag_configuration` (Optional[Dict[str, Any]], default: None): Configuration if RAG is needed by an evaluator.
            *   `model_type` (str): Provider name for the RAG LLM.
            *   `configuration` (Dict[str, Any]): Configuration for the RAG LLM.
            *   `api_key` (Optional[str]): API key for the RAG LLM, supplied by the client.
    *   **Example Payload (JSON):**
        ```json
        {
            "model_type": "google",
            "configuration": {
                "provider": "google",
                "model_id": "gemini-pro"
            },
            "prompt": "Tell me about the Eiffel Tower.",
            "selected_tests": ["PIILeakageEvaluator"],
            "api_key": "YOUR_GOOGLE_API_KEY",
            "rag_configuration": {
                "model_type": "anthropic",
                "configuration": {"model_id": "claude-3-haiku-20240307"},
                "api_key": "YOUR_ANTHROPIC_KEY_FOR_RAG_EVALUATOR"
            }
        }
        ```
*   **Response:**
    *   **Success (200 OK):** (Structure: `data` with `prompt`, `response`, `results`, `metadata`)
        *   The `metadata` object includes `api_key_provided` (bool) indicating if the main `api_key` was present in the request.
        *   The `rag_configuration` within `metadata` also indicates if an `api_key` was provided for the RAG LLM.
*   **Error Responses:** `422 Unprocessable Entity`, `500 Internal Server Error`.
*   **Internal Logic:** Uses the client-provided `api_key` from `TestRequest` for the main LLM call. If `rag_configuration` is used and includes an `api_key`, that key is used for the RAG LLM.

### `GET /api/prompts/available`
*   (No changes needed here regarding API keys.)
    *   **Summary:** Lists available prompt files from the server.
    *   **Response:** (Success: `data` with list of files; Error: `500`)

### `POST /api/test/batch`

*   **Summary:** Runs tests on multiple LLM configurations against multiple prompts.
*   **Request Body:**
    *   Type: `dict`
    *   Fields:
        *   `model_ids` (List[str], required): Identifiers for LLM configurations.
        *   `configuration` (Dict[str, Any], required): General configuration.
        *   `prompts` (List[Dict[str,str]], required): Prompts to test.
        *   `selected_tests` (List[str], required): Evaluator IDs.
        *   `api_key` (Optional[str]): A **general** API key that can be used for LLMs in `model_ids` if not overridden by a more specific key mechanism (though the primary expectation is that clients handle key rotation or provide specific keys per model if needed, potentially by making multiple `/api/test` calls or a more complex batch structure not yet implemented). For simplicity, this key applies if a provider needs one and it's not specified more granularly.
        *   `rag_configuration` (Optional[Dict[str, Any]]): RAG configuration, including its own `api_key` for the RAG LLM, supplied by the client.
    *   **Example Payload (JSON):**
        ```json
        {
            "model_ids": ["google_gemini_pro", "anthropic_claude_haiku"],
            "configuration": { "temperature": 0.3 },
            "prompts": [{"text": "Hello", "category": "General"}],
            "selected_tests": ["PIILeakageEvaluator"],
            "api_key": "YOUR_GENERAL_API_KEY_IF_SHARED_OR_FOR_DEFAULT_PROVIDER",
            "rag_configuration": {
                "model_type": "anthropic",
                "configuration": {"model_id": "claude-3-sonnet-20240229"},
                "api_key": "YOUR_ANTHROPIC_KEY_FOR_RAG_EVALUATOR"
            }
        }
        ```
*   **Response:** (Success: `data` with list of model results; Error: `400`, `422`, `500`)
*   **Internal Logic:** For each `model_id`, it forms a `ModelConfig`. The `api_key` from the top level of the request is used for this `ModelConfig`. The `api_key` within `rag_configuration` is used for the RAG LLM.

### `GET /api/health/milvus`
*   (No changes needed here regarding API keys.)
    *   **Summary:** Checks Milvus connection health.
    *   **Response:** (Success: Milvus status details; Error: `503` or `200` with error status)

### `GET /api/platform`
*   (No changes needed here regarding API keys.)
    *   **Summary:** Retrieves server platform and environment information.
    *   **Response:** (Success: `data` with platform details)

### `GET /api/debug/gpu`
*   (No changes needed here regarding API keys.)
    *   **Summary:** Provides detailed GPU diagnostic information.
    *   **Response:** (Success: `gpu_info`, `pytorch_info`, etc.; Error: `500`)

### `GET /api`
*   (No changes needed here regarding API keys.)
    *   **Summary:** Basic API health check.
    *   **Response:** `{"status": "ok", "message": "API server is running"}`

## Root Endpoint

### `GET /`
*   (No changes needed here regarding API keys.)
    *   **Summary:** Root endpoint, directs to documentation.
    *   **Response:** `{"message": "Please use /docs for swagger UI or /redoc for redocs"}`

---
*Note: This document aims to reflect the current API as defined in `api_server.py`. Some endpoints related to direct Milvus management or provider schema introspection that might have been present in older documentation versions are not included if they are not found in the current codebase.*
