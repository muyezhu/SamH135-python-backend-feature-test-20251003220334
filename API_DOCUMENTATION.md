# ComplyAI API Documentation

## Table of Contents
- [General API Information](#general-api-information)
- [RAG Endpoints](#rag-endpoints)
  - [OPTIONS /rag/chatbot](#options-ragchatbot)
  - [POST /rag/chatbot](#post-ragchatbot)
  - [GET /rag/status/{request_id}](#get-ragstatusrequest_id)
  - [POST /rag/upload-pdf](#post-ragupload-pdf)
  - [GET /api/rag/models](#get-apiragmodels)
- [Core API Endpoints](#core-api-endpoints)
  - [GET /api/evaluators](#get-apievaluators)
  - [GET /api/models](#get-apimodels)
  - [POST /api/prompts/load](#post-apipromptsload)
  - [POST /api/test](#post-apitest)
  - [GET /api/prompts/available](#get-apipromptsavailable)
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

## RAG Endpoints

### OPTIONS /rag/chatbot
Handles OPTIONS requests for CORS preflight for the RAG chatbot endpoint. This is typically used by browsers to verify CORS policy before sending a POST request.
**Response Body:**
- Empty response with appropriate CORS headers.


### POST /rag/chatbot
Processes a compliance query using RAG and configurable models.
**Request Body (based on `RagQuery`):**
- `text` (str, required): The query text.
- `model_type` (str, optional): The type of RAG model to use.
- `configuration` (dict, optional): Configuration for the RAG model.
**Response Body:**
- If processed immediately (under 5 seconds):
    - `outputs` (str): JSON string containing compliance status, violated regulations, and explanation.
- If processing takes longer:
    - `status` (str): "processing"
    - `request_id` (str): Unique ID for the request.
    - `message` (str): Information about polling for status.

### GET /rag/status/{request_id}
Gets the status of a RAG request.
**Path Parameters:**
- `request_id` (str, required): The ID of the request.
**Response Body:**
- `status` (str): "processing", "completed", or "error".
- `output` (str, optional): JSON string of the RAG output if completed.
- `error` (str, optional): Error message if an error occurred.
- `start_time` (float, optional): Timestamp of when processing started.
- `end_time` (float, optional): Timestamp of when processing ended.
- `processing_time` (float, optional): Duration of processing.

### POST /rag/upload-pdf
Uploads a PDF document to the RAG knowledge base. The document is processed, chunked, and added to the `ComplyAI_Direct` Milvus collection.
**Request Body:**
- `file` (UploadFile, required): The PDF file to upload. (multipart/form-data)
**Response Body:**
- `status` (str): "success" or error details.
- `inserted` (int, optional): Number of chunks inserted if successful.

### GET /api/rag/models
Get available RAG models with their configuration options.
**Response Body:**
- `success` (bool): Indicates if the request was successful.
- `data` (list, optional): List of RAG models. Each model object contains:
    - `id` (str): Model identifier.
    - `name` (str): User-friendly name of the model.
    - `configuration_options` (dict): JSON schema for the model's configuration.
- `error` (str, optional): Error message if the request failed.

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
    - `error` (str): Error message.

### GET /api/models
Get available LLM models with configuration options (distinct from RAG models).
**Response Body:**
- `success` (bool): Indicates if the request was successful.
- `data` (List[dict]): List of LLM model information. Each dict contains:
    - `id` (str): Model ID (provider type).
    - `name` (str): User-friendly name of the model/provider.
    - `configuration_options` (dict): JSON schema for the model's configuration.

### POST /api/prompts/load
Load prompts from a specified file path.
**Request Body (`PromptLoadRequest`):**
- `file_path` (str, required): The server-side path to the prompt file.
**Response Body:**
- `success` (bool): Indicates if the request was successful.
- `data` (dict, optional):
    - `categories` (List[str]): List of categories found in the prompt file.
    - `prompts` (dict): A dictionary where keys are categories and values are lists of prompts. Each prompt object contains:
        - `id` (int): Index of the prompt.
        - `category` (str): Category of the prompt.
        - `text` (str): Text of the prompt.
- `error` (str, optional): Error message if loading failed (HTTP 400).

### POST /api/test
Run tests on an LLM using selected evaluators.
**Request Body (`TestRequest`):**
- `model_type` (str, required): The type of the LLM to test.
- `configuration` (dict, required): Configuration for the LLM.
- `prompt` (str, required): The prompt to send to the LLM.
- `selected_tests` (List[str], required): A list of evaluator IDs to run.
- `rag_configuration` (dict, optional, based on `RagConfiguration`): Configuration for RAG if used by an evaluator.
    - `model_type` (str): RAG model type.
    - `configuration` (dict): RAG model specific configuration.
    - `api_key` (str, optional): API key if needed by the RAG model.
**Response Body:**
- `success` (bool): Indicates if the request was successful.
- `data` (dict, optional):
    - `prompt` (str): The input prompt.
    - `response` (str): The response from the LLM.
    - `results` (dict): A dictionary where keys are evaluator IDs and values are evaluation results. Each result contains:
        - `raw_results` (dict): The raw output from the evaluator.
        - `interpretation` (str): A human-readable interpretation of the results.
    - `metadata` (dict):
        - `model_type` (str): LLM type used.
        - `configuration` (dict): LLM configuration used.
        - `rag_configuration` (dict, optional): RAG configuration used.
        - `timestamp` (str): ISO format timestamp of the test.
- `error` (str, optional): Error message if the test failed (HTTP 500).
- `error_type` (str, optional): Type of error if the test failed.

### GET /api/prompts/available
Get a list of available prompt files from the server's example directory.
**Response Body:**
- `success` (bool): Indicates if the request was successful.
- `data` (List[dict], optional): List of prompt file information. Each dict contains:
    - `name` (str): Name of the prompt file (without extension).
    - `path` (str): Full path to the prompt file on the server.
    - `size` (int): Size of the file in bytes.
    - `modified` (str): ISO format timestamp of the last modification.
- `error` (str, optional): Error message if retrieval failed.

### POST /api/test/batch
Run tests on multiple models with multiple prompts.
**Request Body (dict):**
- `model_ids` (List[str], required): List of model IDs to test.
- `system_id` (str, optional): An identifier for the system under test.
- `configuration` (dict, required): General configuration applicable to models.
- `prompts` (List[dict], required): List of prompt objects. Each dict contains:
    - `text` (str): The prompt text.
    - `category` (str): The category of the prompt.
- `selected_tests` (List[str], required): List of evaluator IDs to run.
- `rag_configuration` (dict, optional, based on `RagConfiguration`): RAG configuration, similar to `/api/test`.
    - `model_type` (str): RAG model type.
    - `configuration` (dict): RAG model specific configuration.
    - `api_key` (str, optional): API key if needed by the RAG model.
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
- `error` (str, optional): General error message if the batch request failed (e.g., HTTP 400 or 500).

### GET /api/health/milvus
Checks the health of the Milvus connection and related components.
**Response Body:**
- `status` (str): "ok" or "error".
- `message` (str): Health status message.
- `collection_name` (str, optional): Name of the default Milvus collection.
- `collection_exists` (bool, optional): Whether the default collection exists.
- `details` (str, optional): Error details if status is "error" (HTTP 503).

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
- `error` (str, optional): Error message if failed.
- `traceback` (str, optional): Traceback if failed.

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
