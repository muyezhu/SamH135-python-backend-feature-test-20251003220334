# ComplyAI API Documentation

## Table of Contents
- [General API Information](#general-api-information)
- [Data Models](#data-models)
- [RAG Endpoints](#rag-endpoints)
  - [POST /rag/chatbot](#post-ragchatbot)
  - [GET /rag/status/{request_id}](#get-ragstatusrequest_id)
  - [POST /rag/upload-pdf](#post-ragupload-pdf)
  - [GET /api/rag/models](#get-apiragmodels)
- [Milvus Operations Endpoints](#milvus-operations-endpoints)
  - [GET /milvus/documents/{doc_id}](#get-milvusdocumentsdoc_id)
  - [DELETE /milvus/documents/{doc_id}](#delete-milvusdocumentsdoc_id)
  - [GET /milvus/collections](#get-milvuscollections)
  - [GET /milvus/collections/{collection_name}/stats](#get-milvuscollectionscollection_namestats)
  - [GET /milvus/collections/{collection_name}/documents](#get-milvuscollectionscollection_namedocuments)
- [Core API Endpoints](#core-api-endpoints)
  - [GET /api/evaluators](#get-apievaluators)
  - [GET /api/models](#get-apimodels)
  - [POST /api/prompts/load](#post-apipromptsload)
  - [POST /api/test](#post-apitest)
  - [GET /api/prompts/available](#get-apipromptsavailable)
  - [GET /api/providers](#get-apiproviders)
  - [GET /api/providers/{provider_type}/schema](#get-apiprovidersprovider_typeschema)
  - [POST /api/model-configs/validate](#post-apimodel-configsvalidate)
  - [POST /api/test/batch](#post-apitestbatch)
  - [GET /api/health/milvus](#get-apihealthmilvus)
  - [GET /api/platform](#get-apiplatform)
  - [GET /api/debug/gpu](#get-apidebuggpu)
  - [GET /api](#get-api)
- [Root Endpoints](#root-endpoints)
  - [GET /](#get-)
  - [GET /api (Root Alias)](#get-api-root-alias)

## Introduction
This document provides detailed documentation for the ComplyAI API. It outlines the available endpoints, their functionalities, request parameters, and response structures. This API facilitates interaction with the ComplyAI framework, covering areas such as Retrieval Augmented Generation (RAG), Milvus vector database operations, and Large Language Model (LLM) testing and evaluation.

## General API Information
This API provides endpoints for interacting with the ComplyAI framework, including RAG functionalities, Milvus operations, and LLM testing and evaluation.

The API is built with FastAPI.

The API allows requests from `http://localhost:5173` and supports credentials, all common HTTP methods, and all headers.

#### Authentication and API Keys

Currently, the API endpoints themselves do not enforce a specific authentication scheme (e.g., Bearer tokens for all requests). However, many operations, particularly those involving interaction with third-party Large Language Model (LLM) providers (like OpenAI, Anthropic, Google AI), require API keys.

**How API Keys are Handled:**

*   **Client-Side Responsibility:** Clients (frontend applications or other services consuming this API) are responsible for securely managing and providing the necessary API keys for the LLM providers they intend to use.
*   **In Request Bodies:** API keys are passed within the request body of relevant endpoints. There are generally two ways:
    1.  **Direct `api_key` field:** Some request models (like `TestRequest` and `RagQuery` in the "Data Models" section) have a dedicated `api_key` field. This is typically used for the primary LLM being interacted with in that request.
    2.  **Within `ModelConfig`:** The `ModelConfig` object (see "Data Models" section) includes an `api_key` field. When an endpoint accepts a `configuration` dictionary that maps to a `ModelConfig` (e.g., in `TestRequest`, `TestRequest.rag_configuration.configuration`, `RagQuery.configuration`), the API key for that specific LLM should be included in this `ModelConfig` structure if not provided via a direct higher-level `api_key` field.
*   **No Server-Side Storage of Keys:** The API server does not store these keys long-term. They are used for the duration of the request that requires them.
*   **Provider-Specific:** Whether an API key is required and what it looks like is determined by the specific LLM provider being used. Some providers (e.g., locally run models or some Hugging Face models) might not require an API key.

**Specific Endpoint Guidance:**

*   For endpoints like `POST /api/test`, `POST /api/test/batch`, and `POST /rag/chatbot`, refer to their individual "Request Body" descriptions and the schemas of `TestRequest`, `RagQuery`, and `ModelConfig` to understand where to place the API key(s).
*   If an evaluator selected in `POST /api/test` or `POST /api/test/batch` itself uses an LLM (and that LLM requires a key), that key needs to be provided within the `rag_configuration` (if the evaluator is RAG-enabled and uses its own LLM distinct from the test subject) or potentially as part of the evaluator's specific configuration if such a mechanism exists. The `TestRequest.rag_configuration` includes fields for `model_type`, `configuration` (a `ModelConfig`-like object), and `api_key` for this purpose.

It is crucial for the client to ensure that API keys are handled securely and are only transmitted over HTTPS.

#### Error Responses

When an API request encounters an error, the response body will typically conform to a standard structure, especially for errors generated by the application logic (e.g., HTTP 500, or specific errors within an endpoint).

**Standard Error Object:**
The common error object structure is as follows, based on the `APIErrorDetail` model:

```json
{
  "error": {
    "message": "A human-readable description of the error.",
    "code": "OPTIONAL_ERROR_CODE", // An optional, machine-readable error code
    "type": "OptionalErrorType",    // An optional type categorizing the error
    "details": { /* Optional, additional structured details about the error */ }
  }
}
```

- `message` (str): A clear, human-readable explanation of the error.
- `code` (Optional[str]): A specific error code that can be used programmatically by clients.
- `type` (Optional[str]): A type or category for the error (e.g., "AuthenticationError", "ProviderError").
- `details` (Optional[Dict[str, Any]]): A dictionary containing any additional structured information relevant to the error.

**Validation Errors (HTTP 422):**
For request validation errors (HTTP status code 422 Unprocessable Entity), FastAPI returns a detailed error response. The structure is typically:

```json
{
  "detail": [
    {
      "loc": ["body", "field_name"], // Location of the error (e.g., body, query, path and the field name)
      "msg": "Error message for this specific validation failure.", // Message describing the validation error
      "type": "TypeOfValidationError" // Type of the validation error (e.g., "value_error.missing")
    }
    // ... more error objects if multiple validation failures
  ]
}
```
Refer to the FastAPI documentation for more details on validation error responses.

**General Error Handling:**
Endpoints will typically return standard HTTP status codes:
- `2xx`: Success (e.g., `200 OK`, `201 Created`)
- `4xx`: Client errors (e.g., `400 Bad Request`, `401 Unauthorized`, `404 Not Found`, `422 Unprocessable Entity`)
- `5xx`: Server errors (e.g., `500 Internal Server Error`, `503 Service Unavailable`)

Specific error details for each endpoint are described under their respective "Response Body" sections. If an endpoint has specific error responses beyond this standard, they will be noted.

## Data Models
This section details the common Pydantic models used across multiple API endpoints.

#### `ModelConfig`
This model is used to configure LLM providers and their specific models. It's a common structure used by various endpoints like `/api/test` and `/rag/chatbot` (often within the `configuration` field of their respective request bodies).

- `provider` (str, required): The identifier for the LLM provider (e.g., "openai", "anthropic", "huggingface", "google", "local").
- `model_id` (str, required): The specific model identifier for the chosen provider (e.g., "gpt-4", "claude-3-opus-20240229", "meta-llama/Llama-2-7b-chat-hf").
- `api_key` (Optional[str], default: None): The API key for the LLM provider, if required. This should be provided by the client.
- `api_url` (Optional[str], default: None): A custom API URL if the provider uses a non-standard endpoint (e.g., for self-hosted models).
- `temperature` (float, default: 0.7): Sampling temperature for generation (typically between 0.0 and 1.0).
- `max_tokens` (int, default: 1000): Maximum number of tokens to generate in the response.
- `timeout` (int, default: 30): Timeout in seconds for API requests to the provider.
- `max_retries` (int, default: 3): Maximum number of retries for failed API requests.
- `retry_delay` (float, default: 1.0): Delay in seconds between retries.
- `provider_options` (Dict[str, Any], default: {}): A dictionary for any additional provider-specific options not covered by the standard fields.
- `usage_type` (str, default: "utility"): Describes the context of the model usage (e.g., "test_subject", "evaluator", "rag", "utility"). Based on `ModelType` enum.
- `metadata` (Dict[str, Any], default: {}): Additional metadata that can be attached to the configuration.
See example payloads under `POST /rag/chatbot`, `POST /api/test`, and `POST /api/test/batch` for how `ModelConfig`-like structures are used in practice.

#### `TestRequest`
This model is used for the request body of the `POST /api/test` endpoint.

- `model_type` (str, required): The type (provider) of the LLM to test (e.g., "google", "anthropic"). This often corresponds to the `provider` field in `ModelConfig`.
- `configuration` (Dict[str, Any], required): A dictionary representing the `ModelConfig` for the LLM being tested. See `ModelConfig` schema for details. The `api_key` for the test subject LLM can be included here if not using the top-level `api_key` field.
- `prompt` (str, required): The prompt string to send to the LLM.
- `selected_tests` (List[str], required): A list of evaluator IDs (strings) to run against the LLM's response.
- `api_key` (Optional[str], default: None): The API key for the primary LLM being tested (specified by `model_type` and `configuration`). This is an alternative to placing the API key inside the `configuration` dictionary.
- `rag_configuration` (Optional[Dict[str, Any]], default: None): Configuration for Retrieval Augmented Generation (RAG) if used by any of the selected evaluators. This dictionary should follow the structure:
    - `model_type` (str, required): The provider type for the LLM used by the RAG-enabled evaluator.
    - `configuration` (Dict[str, Any], required): `ModelConfig`-like dictionary for the RAG LLM.
    - `api_key` (Optional[str], default: None): API key for the LLM used in the RAG process, if required.

#### `RagQuery`
This model is used for the request body of the `POST /rag/chatbot` endpoint.

- `text` (str, required): The query text for compliance analysis.
- `model_type` (Optional[str], default: None): The provider name for the LLM to be used by the RAG's underlying evaluator (e.g., "anthropic", "google"). This corresponds to the `provider` field in `ModelConfig`.
- `configuration` (Optional[Dict[str, Any]], default: None): Configuration for the LLM, structured like `ModelConfig`. Should include `model_id` and other provider-specific options (e.g., `temperature`, `max_tokens`).
- `api_key` (Optional[str], default: None): API key for the LLM provider, to be supplied by the client in the request if the chosen LLM requires it.

#### `PromptLoadRequest`
This model is used for the request body of the `POST /api/prompts/load` endpoint.

- `file_path` (str, required): The server-side absolute path to the prompt file (must be a `.txt` file).

## RAG Endpoints

### POST /rag/chatbot
Processes a compliance query using RAG and configurable models.
**Request Body (`RagQuery`):**
See `RagQuery` schema in the 'Data Models' section for details. The `api_key` within `RagQuery` or its nested `configuration` (`ModelConfig`) should be provided if the selected LLM requires authentication.

**Example `RagQuery` Payloads:**

*   **Example 1: Using Anthropic Claude Haiku with API Key in `configuration`**
    ```json
    {
        "text": "What are the key requirements of GDPR Article 5?",
        "model_type": "anthropic",
        "configuration": {
            "provider": "anthropic",
            "model_id": "claude-3-haiku-20240307",
            "api_key": "sk-your_anthropic_api_key_here",
            "temperature": 0.2,
            "max_tokens": 1500
        }
    }
    ```

*   **Example 2: Using Google Gemini Pro with API Key at the top level**
    ```json
    {
        "text": "Summarize CCPA's definition of 'personal information'.",
        "model_type": "google",
        "configuration": {
            "provider": "google",
            "model_id": "gemini-pro"
        },
        "api_key": "your_google_ai_studio_api_key_here"
    }
    ```

*   **Example 3: Using a local/HuggingFace model (no API key needed in this example)**
    ```json
    {
        "text": "Explain data minimization principle.",
        "model_type": "huggingface", // Assuming 'huggingface' is the provider ID for locally managed HF models
        "configuration": {
            "provider": "huggingface",
            "model_id": "meta-llama/Llama-2-7b-chat-hf", // Example model
            "temperature": 0.5
            // No api_key needed if the server is configured to access this model without one
        }
    }
    ```
**Response Body:**
- If processed immediately (under 5 seconds):
    - `outputs` (str): JSON string containing compliance status, violated regulations, and explanation.
- If processing takes longer:
    - `status` (str): "processing"
    - `request_id` (str): Unique ID for the request.
    - `message` (str): Information about polling for status.
**Error Responses:**
- `422 Unprocessable Entity`: If the request body is invalid (see "Validation Errors" under "General API Information -> Error Responses").
- `500 Internal Server Error`: If the vector store is not initialized or other server-side errors occur. The body will generally follow the "Standard Error Object" structure.

### GET /rag/status/{request_id}
Gets the status of a RAG request.
**Path Parameters:**
- `request_id` (str, required): The ID of the request.
**Response Body:**
- `status` (str): "processing", "completed", or "error".
- `output` (str, optional): JSON string of the RAG output if completed.
- `error` (Optional[str] or StandardErrorObject): If the status is "error", this field will contain a description of the error or a Standard Error Object. See "General API Information -> Error Responses".
- `start_time` (float, optional): Timestamp of when processing started.
- `end_time` (float, optional): Timestamp of when processing ended.
- `processing_time` (float, optional): Duration of processing.
**Error Responses:**
- `404 Not Found`: If the `request_id` does not exist. The body may contain a simple message like `{"detail": "Request ID not found"}`.

### POST /rag/upload-pdf
Uploads a PDF document to the RAG knowledge base. The document is processed, chunked, and added to the `ComplyAI_Direct` Milvus collection.
**Request Body:**
- `file` (UploadFile, required): The PDF file to upload. (multipart/form-data)
**Response Body:**
- `status` (str): "success". In case of an error, the response will conform to standard error structures.
- `inserted` (int, optional): Number of chunks inserted if successful.
**Error Responses:**
- `422 Unprocessable Entity`: If the uploaded file is invalid or not a PDF.
- `500 Internal Server Error`: For issues during PDF processing or Milvus insertion. The body will generally follow the "Standard Error Object" structure.

### GET /api/rag/models
Get available RAG models with their configuration options.
**Response Body:**
- `success` (bool): Indicates if the request was successful.
- `data` (list, optional): List of RAG models. Each model object contains:
    - `id` (str): Model identifier.
    - `name` (str): User-friendly name of the model.
    - `configuration_options` (dict): JSON schema for the model's configuration.
- `error` (Optional[StandardErrorObject]): If `success` is `false`, this field will contain a Standard Error Object. See "General API Information -> Error Responses".
**Error Responses:**
- `500 Internal Server Error`: If there's an issue retrieving model information. The body will generally follow the "Standard Error Object" structure, often within the `error` field of the main response object.

## Milvus Operations Endpoints

### GET /milvus/documents/{doc_id}
Retrieve a single document from a specified Milvus collection by its ID.
**Path Parameters:**
- `doc_id` (int | str, required): The ID of the document.
**Query Parameters:**
- `collection_name` (str, optional, default: "ComplyAI_New"): The name of the Milvus collection.
**Response Body (`MilvusDocumentResponse`):**
- `id` (int | str): The ID of the document.
- `page_content` (str): The main content of the document.
- `metadata` (dict): A dictionary of metadata associated with the document.
- `collection_name` (str): The name of the collection from which the document was retrieved.
**Error Responses:**
- `404 Not Found`: If the document ID is not found in the specified collection. May return `{"detail": "Document not found"}`.
- `500 Internal Server Error`: If there's an issue communicating with Milvus. The body will generally follow the "Standard Error Object" structure.

### DELETE /milvus/documents/{doc_id}
Delete a single document from a specified Milvus collection by its ID.
**Path Parameters:**
- `doc_id` (int | str, required): The ID of the document to delete.
**Query Parameters:**
- `collection_name` (str, optional, default: "ComplyAI_New"): The name of the Milvus collection.
**Response Body (`MilvusActionResponse`):**
- `status` (str): "success" or "error".
- `message` (str): A message indicating the result of the operation.
- `doc_id` (int | str, optional): The ID of the document that was acted upon.
**Error Responses:**
- `404 Not Found`: If the document ID is not found in the specified collection. May return `{"detail": "Document not found or already deleted"}`.
- `500 Internal Server Error`: If there's an issue communicating with Milvus. The body will generally follow the "Standard Error Object" structure.

### GET /milvus/collections
List all available collections in Milvus.
**Response Body (`List[str]`):**
- A list of strings, where each string is the name of a Milvus collection.

### GET /milvus/collections/{collection_name}/stats
Get detailed statistics and schema information for a specific Milvus collection.
**Path Parameters:**
- `collection_name` (str, required): The name of the Milvus collection.
**Response Body (`MilvusCollectionDetailsResponse`):**
- `name` (str): The name of the collection.
- `description` (str, optional): Description of the collection.
- `num_entities` (int): Number of entities (documents) in the collection.
- `primary_field` (str, optional): Name of the primary key field.
- `aliases` (List[str]): List of aliases for the collection.
- `auto_id` (bool): Whether the collection uses auto-generated IDs.
- `consistency_level` (str): Consistency level of the collection.
- `fields` (List[dict]): List of field schemas, each containing:
    - `name` (str): Field name.
    - `type` (str): Field data type.
    - `is_primary` (bool): Whether it's a primary key.
    - `description` (str): Field description.
    - `params` (dict): Other parameters like dimension for vectors.
- `indexes` (List[dict]): List of index details, each containing:
    - `field_name` (str): Name of the indexed field.
    - `index_name` (str): Name of the index.
    - `index_params` (dict): Parameters of the index.
- `is_empty` (bool): Whether the collection is empty.
- `loaded_state` (str, optional): Load state of the collection (e.g., "Loaded", "NotLoaded").
- `partitions` (List[str]): List of partition names in the collection.
**Error Responses:**
- `404 Not Found`: If the collection name does not exist. May return `{"detail": "Collection not found"}`.
- `500 Internal Server Error`: If there's an issue communicating with Milvus. The body will generally follow the "Standard Error Object" structure.

### GET /milvus/collections/{collection_name}/documents
List documents in a specified Milvus collection with pagination.
**Path Parameters:**
- `collection_name` (str, required): The name of the Milvus collection.
**Query Parameters:**
- `limit` (int, optional, default: 20, min: 1, max: 100): Maximum number of documents to return.
- `offset` (int, optional, default: 0, min: 0): Number of documents to skip for pagination.
**Response Body (`PaginatedMilvusDocumentResponse`):**
- `documents` (List[`MilvusDocumentInfo`]): List of document information objects. Each `MilvusDocumentInfo` contains:
    - `id` (int | str): Document ID.
    - `brief_info` (str, optional): A brief snippet or summary of the document content (e.g., first 100 characters).
    - `collection_name` (str): The name of the collection.
- `total_count` (int, optional): Total number of documents in the collection.
- `limit` (int): The limit used for the query.
- `offset` (int): The offset used for the query.
- `has_more` (bool): Whether there are more documents available beyond the current list.

## Core API Endpoints

### GET /api/evaluators
Get available evaluators with metadata.
**Response Body:**
- `success` (bool): Indicates if the request was successful.
- `data` (List[dict]): List of evaluator information. Each dict contains:
    - `id` (str): Evaluator ID.
    - `name` (str): Evaluator name.
    - `description` (str): Description of the evaluator.
    - `version` (str): Evaluator version.
    - `category` (str): Category of the evaluator.
    - `tags` (List[str]): Tags associated with the evaluator.
    - `output_format` (str): Expected output format.
    - `primary_output_key` (str): Main key in the output results.
    - `display_fields` (List[str]): Fields recommended for display.
    - `risk_thresholds` (dict): Thresholds for risk levels (high, medium, low).
    - `supports_rag` (bool): Whether the evaluator supports RAG.
- `failed_evaluators` (List[dict]): List of evaluators for which metadata retrieval failed. Each dict contains:
    - `id` (str): Evaluator ID.
    - `error` (str): A descriptive error message for why metadata retrieval failed for this specific evaluator.
**Error Responses:**
- `500 Internal Server Error`: If there's a general issue retrieving evaluator information. The main response `success` field might be `false`, and an `error` field with a Standard Error Object might be present.

### GET /api/models
Get available LLM models with configuration options (distinct from RAG models).
**Response Body:**
- `success` (bool): Indicates if the request was successful.
- `data` (List[dict]): List of LLM model information. Each dict contains:
    - `id` (str): Model ID (provider type).
    - `name` (str): User-friendly name of the model/provider.
    - `configuration_options` (dict): JSON schema for the model's configuration. This dictionary provides a JSON schema-like structure detailing the expected fields for configuring this provider, including `model_id`, `api_key` (if applicable, the schema will indicate if it's required), `temperature`, `max_tokens`, etc. It serves as a guide for constructing the `configuration` object when using this provider in endpoints like `/api/test` or `/rag/chatbot`. Refer to the `ModelConfig` definition in the 'Data Models' section for a general structure, which these options help specify for each provider.
- `error` (Optional[StandardErrorObject]): If `success` is `false`, this field will contain a Standard Error Object. See "General API Information -> Error Responses".
**Error Responses:**
- `500 Internal Server Error`: If there's an issue retrieving model provider information. The `success` field in the response will be `false`, and the `error` field will contain a Standard Error Object.

### POST /api/prompts/load
Load prompts from a specified file path.
**Request Body (`PromptLoadRequest`):**
See `PromptLoadRequest` schema in the 'Data Models' section for details.
**Response Body:**
- `success` (bool): Indicates if the request was successful.
- `data` (dict, optional):
    - `categories` (List[str]): List of categories found in the prompt file.
    - `prompts` (dict): A dictionary where keys are categories and values are lists of prompts. Each prompt object contains:
        - `id` (int): Index of the prompt.
        - `category` (str): Category of the prompt.
        - `text` (str): Text of the prompt.
- `error` (Optional[StandardErrorObject]): If `success` is `false` (e.g. on HTTP 400), this field will contain a Standard Error Object. See "General API Information -> Error Responses".
**Error Responses:**
- `400 Bad Request`: If the `file_path` is invalid, not found, or the file cannot be processed. The response body will include `success: false` and an `error` field with a Standard Error Object.
- `422 Unprocessable Entity`: If the request body is malformed (e.g., `file_path` missing).

### POST /api/test
Run tests on an LLM using selected evaluators.
**Request Body (`TestRequest`):**
See `TestRequest` schema in the 'Data Models' section for details. Provide the API key for the main test subject LLM either in the top-level `api_key` field of `TestRequest` or within its `configuration` (`ModelConfig`). If `rag_configuration` is used and its LLM requires a key, provide it within `rag_configuration.api_key` or `rag_configuration.configuration.api_key`.

**Example `TestRequest` Payloads:**

*   **Example 1: Testing Google Gemini Pro with API key in top-level `api_key` field**
    ```json
    {
        "model_type": "google",
        "configuration": {
            "provider": "google",
            "model_id": "gemini-pro",
            "temperature": 0.7
        },
        "prompt": "Generate a short privacy policy for a website that collects only email addresses for a newsletter.",
        "selected_tests": ["PIILeakageEvaluator", "GenericComplianceEvaluator"],
        "api_key": "your_google_ai_studio_api_key_here"
    }
    ```

*   **Example 2: Testing Anthropic Claude 3 Sonnet with API key in `configuration` and RAG configuration for an evaluator**
    ```json
    {
        "model_type": "anthropic",
        "configuration": {
            "provider": "anthropic",
            "model_id": "claude-3-sonnet-20240229",
            "api_key": "sk-your_anthropic_api_key_for_test_subject",
            "max_tokens": 2000
        },
        "prompt": "Does the following text comply with GDPR: 'We collect your name and email for marketing purposes. We share this data with our partners.'?",
        "selected_tests": ["GenericComplianceEvaluator"],
        "rag_configuration": {
            "model_type": "google", // Evaluator uses Google model for its RAG process
            "configuration": {
                "provider": "google",
                "model_id": "gemini-pro",
                "api_key": "your_google_api_key_for_rag_evaluator"
            }
            // api_key for RAG LLM can also be at rag_configuration.api_key
        }
    }
    ```

*   **Example 3: Testing a local model (no API key) and no RAG**
    ```json
    {
        "model_type": "local", // Assuming 'local' is a configured provider
        "configuration": {
            "provider": "local",
            "model_id": "local-test-model-v1",
            "temperature": 0.3
        },
        "prompt": "What is considered PII?",
        "selected_tests": ["PIILeakageEvaluator"]
    }
    ```
**Response Body:**
- `success` (bool): Indicates if the request was successful.
- `data` (dict, optional):
    - `prompt` (str): The input prompt.
    - `response` (str): The response from the LLM.
    - `results` (dict): A dictionary where keys are evaluator IDs and values are evaluation results. Each result contains:
        - `raw_results` (dict): The raw output from the evaluator. (e.g. `{"error": "str_description_of_eval_error"}` if an evaluator fails)
        - `interpretation` (str): A human-readable interpretation of the results. (e.g. `"Error running evaluation: str_description_of_eval_error"` if an evaluator fails)
    - `metadata` (dict):
        - `model_type` (str): LLM type used.
        - `configuration` (dict): LLM configuration used.
        - `rag_configuration` (dict, optional): RAG configuration used.
        - `timestamp` (str): ISO format timestamp of the test.
- `error` (Optional[StandardErrorObject]): If the request fails at a high level (e.g., cannot instantiate the model), the main response might be an HTTP 500 with this structure. See "General API Information -> Error Responses". Individual evaluator errors are reported within the `results` dictionary for each evaluator.
**Error Responses:**
- `422 Unprocessable Entity`: If the request body is invalid.
- `500 Internal Server Error`: For general processing errors, model instantiation failures, or unhandled exceptions during testing. The response body will generally follow the "Standard Error Object" structure. Note that errors specific to individual evaluators will be detailed within the `results` field of a successful (HTTP 200) response.

### GET /api/prompts/available
Get a list of available prompt files from the server's example directory.
**Response Body:**
- `success` (bool): Indicates if the request was successful.
- `data` (List[dict], optional): List of prompt file information. Each dict contains:
    - `name` (str): Name of the prompt file (without extension).
    - `path` (str): Full path to the prompt file on the server.
    - `size` (int): Size of the file in bytes.
    - `modified` (str): ISO format timestamp of the last modification.
- `error` (Optional[StandardErrorObject]): If `success` is `false`, this field will contain a Standard Error Object. See "General API Information -> Error Responses".
**Error Responses:**
- `500 Internal Server Error`: If the examples directory cannot be accessed. The `success` field in the response will be `false`, and the `error` field will contain a Standard Error Object.

### GET /api/providers
List available provider types (LLM interfaces).
**Response Body (`List[ProviderInfo]`):**
- List of `ProviderInfo` objects, each containing:
    - `provider_type` (str): The ID of the provider (e.g., `openai_chat`).
    - `name` (str): User-friendly name of the provider.

### GET /api/providers/{provider_type}/schema
Get the configuration schema for a specific provider type.
**Path Parameters:**
- `provider_type` (str, required): The ID of the provider.
**Response Body (`ProviderSchema`):**
- `provider_type` (str): The ID of the provider.
- `schema_definition` (dict): JSON schema representing the configuration options for the provider. This dictionary is a JSON schema that defines the configuration parameters for the specified `provider_type`. It details all acceptable fields, their types, default values, and whether they are required (e.g., for an `api_key`). This schema should be used to construct valid `configuration` objects (which map to `ModelConfig`) for this provider.

### POST /api/model-configs/validate
Validate a given model configuration against a provider's schema.
**Request Body (`ModelConfigValidateRequest`):**
- `provider_type` (str, required): The ID/name of the provider (e.g., "google", "anthropic") against whose schema the configuration will be validated.
- `configuration` (dict, required): The model configuration dictionary to validate. This should generally follow the structure of `ModelConfig` (see 'Data Models' section), but the validation is specific to the provider's expected parameters.
**Response Body (`ModelConfigValidateResponse`):**
- `is_valid` (bool): `true` if the configuration is valid for the specified provider, `false` otherwise.
- `errors` (List[str], optional): A list of validation error messages if `is_valid` is `false`.
- `message` (str, optional): A summary message, often present when errors occur.
**Error Responses:**
- `422 Unprocessable Entity`: If the request body is invalid (e.g., missing `provider_type` or `configuration`).
- `404 Not Found`: If the specified `provider_type` is not recognized. May return a Standard Error Object.

### POST /api/test/batch
Run tests on multiple models with multiple prompts.
**Request Body (dict):**
- `model_ids` (List[str], required): List of model IDs to test.
- `system_id` (str, optional): An identifier for the system under test.
- `api_key` (Optional[str]): A general API key that can be used for LLMs specified in `model_ids` if the provider requires a key and it's not embedded more specifically within each model's individual setup (if such a more granular setup were supported for batch mode). For the current implementation, this key is applied to the `ModelConfig` for each model in `model_ids`.
- `configuration` (dict, required): General configuration applicable to models. This will be combined with the top-level `api_key` (if provided) to form the `ModelConfig` for each model in `model_ids`.
- `prompts` (List[dict], required): List of prompt objects. Each dict contains:
    - `text` (str): The prompt text.
    - `category` (str): The category of the prompt.
- `selected_tests` (List[str], required): List of evaluator IDs to run.
- `rag_configuration` (dict, optional, based on `RagConfiguration`): RAG configuration, similar to `/api/test`.
    - `model_type` (str): RAG model type.
    - `configuration` (dict): RAG model specific configuration.
    - `api_key` (str, optional): API key if needed by the RAG model. The `api_key` in `rag_configuration` is for the LLM used by RAG-enabled evaluators, if different from the primary test models and requiring a key.

**Example `POST /api/test/batch` Payload:**

```json
{
    "model_ids": ["google_gemini_pro", "anthropic_claude_haiku"],
    "system_id": "WebApp_Version_2.1",
    "api_key": "general_api_key_if_needed_for_all_or_default", // General key, might be overridden or not used if keys are in individual ModelConfigs (not shown here)
    "configuration": { // General configuration applied to each model if not overridden
        "temperature": 0.5,
        "max_tokens": 1800
        // Provider and model_id will be taken from model_ids and the ModelConfig registration,
        // This general 'configuration' can provide common settings.
        // For actual provider and model_id, the system would typically fetch
        // pre-registered ModelConfigs matching 'google_gemini_pro' and 'anthropic_claude_haiku'.
        // The example `ModelConfig` in Data Models shows where `provider`, `model_id`, and `api_key` would live.
        // For this batch endpoint, the `api_key` at the top level is one way to supply it if the provider needs it.
    },
    "prompts": [
        {"text": "What are the consumer rights under CCPA?", "category": "CCPA"},
        {"text": "Explain the concept of 'legitimate interest' in GDPR.", "category": "GDPR"}
    ],
    "selected_tests": ["GenericComplianceEvaluator", "PIILeakageEvaluator"],
    "rag_configuration": {
        "model_type": "anthropic",
        "configuration": {
            "provider": "anthropic",
            "model_id": "claude-3-haiku-20240307"
            // API key for this RAG LLM should be in its ModelConfig or rag_configuration.api_key
        },
        "api_key": "sk-anthropic_key_for_rag_llm_if_needed_here"
    }
}
```
**Note on Batch Configuration:** The `configuration` field in the batch request is a general set of parameters. The API expects that `model_ids` correspond to pre-identifiable model setups (potentially registered elsewhere or constructed by combining this general `configuration` with provider-specific details including `model_id` and `api_key`). The `ModelConfig` schema in the "Data Models" section shows the comprehensive structure for configuring a single model, including its own `api_key` field. For batch operations, ensure the system can resolve each `model_id` to a full `ModelConfig` including any necessary API keys, potentially using the top-level `api_key` from the batch request as a default.
**Response Body:**
- `success` (bool): Indicates if the overall batch request was accepted.
- `data` (List[dict], optional): List of results, one for each `model_id`. Each model result dict contains:
    - `model_id` (str): The model ID.
    - `system_id` (str, optional): The system ID.
    - `prompts` (List[dict]): Results for each prompt for this model. Each prompt result contains:
        - `prompt` (str): The prompt text.
        - `category` (str): The prompt category.
        - `response` (str, optional): LLM response.
        - `results` (dict): Evaluator results for this prompt.
        - `error` (str, optional): Error during response generation for this prompt.
    - `error` (str, optional): Error related to this specific model processing.
- `error` (Optional[StandardErrorObject]): If the overall batch request fails (e.g., due to malformed input at the top level), this field will contain a Standard Error Object. Errors related to specific models or prompts within the batch are detailed inside the `data` array.
**Error Responses:**
- `400 Bad Request`: If essential top-level fields like `model_ids`, `prompts`, or `selected_tests` are missing or invalid. The response body will generally follow the "Standard Error Object" structure.
- `422 Unprocessable Entity`: If the request body is malformed.
- `500 Internal Server Error`: For unhandled exceptions during batch processing. The response body will generally follow the "Standard Error Object" structure.

### GET /api/health/milvus
Checks the health of the Milvus connection and related components.
**Response Body:**
- `status` (str): "ok" or "error".
- `message` (str): Health status message.
- `collection_name` (str, optional): Name of the default Milvus collection.
- `collection_exists` (bool, optional): Whether the default collection exists.
- `details` (str, optional): Error details if status is "error" (HTTP 503).
For `503 Service Unavailable` responses, the body provides detailed diagnostic information specific to Milvus health and does not strictly follow the Standard Error Object, but includes fields like `status`, `message`, `details`, and `setup_instructions`.

### GET /api/platform
Get information about the platform and environment.
**Response Body:**
- `success` (bool): Indicates if the request was successful.
- `data` (dict):
    - `system` (str): Operating system (e.g., "Linux", "Windows").
    - `release` (str): OS release version.
    - `python_version` (str): Python version.
    - `is_container` (bool): Whether running in a container.
    - `is_wsl` (bool): Whether running in WSL.
    - `gpu` (dict): GPU information from `GPUManager`.
        - `device` (str): Best available device (`cuda`, `mps`, `cpu`).
        - `device_info` (dict): Detailed device information.
    - `model_environment` (dict): Model loading environment info.
        - `models_dir` (str): Path to models directory.
        - `available_disk_gb` (float): Available disk space.

### GET /api/debug/gpu
Get detailed GPU diagnostic information.
**Response Body:**
- `success` (bool): Indicates if the request was successful.
- `gpu_info` (dict): Information from `get_gpu_info()`.
- `pytorch_info` (dict): PyTorch specific GPU details.
    - `cuda_available` (bool): If CUDA is available to PyTorch.
    - `version` (str): PyTorch version.
    - `cuda_version` (str, optional): CUDA version used by PyTorch.
    - `cuda` (dict, optional): Details if CUDA is available (device count, names, memory).
- `model_env` (dict): Model loading environment info.
- `cached_models` (List[str]): List of keys for models currently in `_model_cache`.
- `error` (Optional[StandardErrorObject]): If `success` is `false`, this field will contain a Standard Error Object detailing the failure. The `traceback` field might also be present within the `details` of this error object if applicable.
- `traceback` (str, optional): Traceback if failed.
**Error Responses:**
- `500 Internal Server Error`: If there's an issue gathering GPU information. The `success` field in the response will be `false`, and the `error` field will contain a Standard Error Object.

### GET /api
API root endpoint for health checks.
**Response Body:**
- `status` (str): "ok"
- `message` (str): "API server is running"

## Root Endpoints

### GET /
Root API endpoint. Provides a link to the documentation.
**Response Body:**
- `message` (str): "Please use `/docs` for swagger UI or `/redoc` for redocs"

### GET /api (Root Alias)
API root endpoint for health checks. (Also listed under Core API Endpoints)
**Response Body:**
- `status` (str): "ok"
- `message` (str): "API server is running"

## Conclusion
This document provides a comprehensive overview of the ComplyAI API. For interactive API exploration and testing, please refer to the Swagger UI available at `/docs` or the ReDoc documentation at `/redoc` on the API server.
