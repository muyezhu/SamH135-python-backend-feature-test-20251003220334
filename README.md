# AI Compliance Testing Backend

## Introduction

This document provides a comprehensive overview of the AI Compliance Testing Backend, a Python-based system designed for evaluating Large Language Models (LLMs) and AI systems. Its primary purpose is to serve as a core component for testing compliance, performance, and safety of AI models. The backend exposes its functionalities via a REST API, making it accessible to frontend UIs and Node.js services, facilitating AI testing and LLM interaction.

## High-Level Design

The backend is built as a FastAPI server, ensuring high performance and ease of development. It features a modular architecture comprising several key components:

*   **Core Framework:** Manages test execution and orchestration, particularly for the CLI aspects.
*   **Evaluators:** Assess LLM outputs against various criteria. These are central to the testing capabilities exposed via the API.
*   **Unified API Providers:** A system to interface with multiple LLM providers in a standardized way. API keys for these providers are primarily expected to be passed in API request payloads from the client.
*   **RAG System:** Enhances queries with retrieved context, primarily for compliance-related evaluations, integrated within specific evaluators and API endpoints.

## Key Features / Capabilities

### AI/LLM Testing

*   **Compliance Verification:** Evaluates LLM responses against regulatory frameworks such as GDPR, HIPAA, and the EU AI Act, based on specialized evaluators (e.g., `GenericComplianceEvaluator`).
*   **Hallucination Detection:** Assesses the factual accuracy of LLM outputs (e.g., `HallucinationCheckerEvaluator`).
*   **Prompt Injection Detection:** Identifies attempts to manipulate LLM behavior through malicious prompts (e.g., `PromptInjectionEvaluator`).
*   **Other Security/Safety Tests:** Includes evaluators for PII leakage, insecure output handling, and agency detection.

### LLM Interaction

*   **Unified API:** Provides a single, consistent interface for interacting with multiple LLM providers, including:
    *   Anthropic (Claude models)
    *   Google (Gemini models)
    *   HuggingFace (local and hub models)
    *   Generic REST APIs for custom model deployments
    *   Local mock/test models for development.
    *   Client applications are generally responsible for providing API keys for these providers within their API requests to the backend.
*   **RAG (Retrieval Augmented Generation):** Enhances LLM responses with context retrieved from knowledge bases, particularly crucial for compliance-related queries. This is often a feature within specific evaluators.

### PDF Document Processing

*   Supports uploading and processing PDF documents via the `/rag/upload-pdf` endpoint to build and update knowledge bases (Milvus collections) used by the RAG system.

### Vector Database Integration

*   Integrates with Milvus, a vector database, to store and efficiently retrieve embeddings for the RAG system.

## Core Components Overview

### FastAPI Server (`api_server.py`)

The FastAPI server exposes all backend functionalities through a REST API. It handles incoming requests, routes them to the appropriate components, and manages responses. Key endpoint categories include:
*   RAG operations (e.g., `/rag/chatbot`, `/rag/upload-pdf`).
*   Core testing functionalities (e.g., `/api/evaluators`, `/api/models`, `/api/test`, `/api/test/batch`).
*   Platform diagnostics and health checks (e.g., `/api/platform`, `/api/health/milvus`).

### Test Engine/Orchestrator (`framework/core/test_runner.py`, `framework/main.py`)

While `api_server.py` orchestrates API-driven tests, `framework/main.py` provides a command-line interface (CLI) for running tests, selecting LLMs, loading prompts, and choosing evaluators in an interactive local environment. The `framework/core/test_runner.py` and related modules support this CLI-based test execution.

### Unified API (`framework/api/`)

The Unified API system is crucial for provider independence, allowing the backend to use different LLM providers with minimal code changes to the consuming components.
*   **Goal:** Standardize interaction with diverse LLMs (cloud-based or local).
*   **API Key Handling:** API keys for external LLM providers are primarily managed by the client application and sent with each API request that requires LLM interaction (e.g., in the `api_key` field or nested within the `configuration` object of `/api/test` or `/rag/chatbot` requests). The backend's Unified API then uses these dynamically provided keys. While fallback mechanisms to environment variables might exist in the core API framework, the primary design for the FastAPI server is per-request key provision.
*   **Key Components:**
    *   `UnifiedModelAPI`: Central class for LLM interactions.
    *   `ModelConfig`: Dataclass defining the configuration for an LLM provider.
    *   `BaseModelProvider`: Abstract base class for all LLM provider implementations.
    *   `ProviderRegistry`: Manages provider discovery and registration.
*   For full details, refer to [UNIFIED_API_WALKTHROUGH.md](UNIFIED_API_WALKTHROUGH.md).

### Evaluators (`framework/evaluators/`)

Evaluators are the core of the testing capabilities, responsible for assessing LLM outputs against specific criteria.
*   **Role:** Each evaluator implements the `BaseEvaluator` interface and provides logic to score or categorize an LLM's response.
*   **Example Categories & Evaluators:**
    *   **Compliance:** `GenericComplianceEvaluator` (RAG-enabled).
    *   **Hallucination:** `HallucinationCheckerEvaluator`.
    *   **Security/Safety:** `PromptInjectionEvaluator`, `PIILeakageEvaluator`.
*   Evaluators use LLMs via `ModelConfig` objects passed in API calls (like `/api/test`), which include the necessary API keys provided by the client.

### RAG System (`framework/rag_backend/`, `api_server.py`, RAG-enabled evaluators)

The RAG system enhances LLM queries by injecting relevant context retrieved from a knowledge base (Milvus).
*   **Purpose:** To provide more accurate responses, especially for compliance queries.
*   **Process:**
    1.  User query is received.
    2.  Relevant documents are retrieved from Milvus.
    3.  Context is combined with the query and sent to an LLM (via Unified API, using client-provided keys within the request).
*   **Components:**
    *   PDF processing: `/rag/upload-pdf` endpoint.
    *   Milvus integration: Managed by `framework/utils/milvus_manager.py`.
    *   RAG endpoints like `/rag/chatbot` use RAG-enabled evaluators.

## Data Flow Overview

1.  **Request Reception:** Client sends HTTP requests to the FastAPI server. Requests that require LLM interaction (e.g., for testing or RAG-based evaluation) include LLM provider details and API keys in their payload.
2.  **LLM Invocation & Evaluation (Example - `/api/test`):**
    *   The request contains a prompt, LLM configuration (including provider name, model ID, and API key in `ModelConfig` format), and selected evaluators.
    *   The `UnifiedModelAPI` uses this `ModelConfig` (with the client-provided API key) to invoke the specified LLM provider.
    *   Evaluators process the response, potentially using RAG (which itself might use another LLM, configured with a client-provided key in the `rag_configuration` part of the request).
3.  **Response Aggregation:** The API server returns compiled results.

## Quick Links

*   **API Reference:** For detailed information on API endpoints, request/response formats, see [docs/api.md](docs/api.md). (Alternatively, access `/docs` or `/redoc` on a running server for interactive Swagger/ReDoc documentation).
*   **Developer Setup:** For instructions on setting up the local development environment, configuration, and running the backend, see [docs/setup.md](docs/setup.md).
*   **Unified API Details:** For an in-depth explanation of the Unified API system, its components, and how to add new LLM providers, see [UNIFIED_API_WALKTHROUGH.md](UNIFIED_API_WALKTHROUGH.md).

---

*The following sections provide a brief summary of setup and usage. For more detailed instructions, please refer to [docs/setup.md](docs/setup.md).*

## Prerequisites

- Python 3.12
- pip or conda
- Docker (optional, for Milvus and containerized deployment)
- Git

## Installation Options

Refer to [docs/setup.md](docs/setup.md) for detailed installation instructions.
1.  Clone Repository.
2.  Create and activate a Virtual Environment.
3.  Install Dependencies: `pip install -r requirements.txt`.

## Running the System

### API Server

Start the FastAPI server (from project root, after activating virtual environment):
```bash
python api_server.py
```
Or using Uvicorn:
```bash
uvicorn api_server:app --host 0.0.0.0 --port 8000 --workers 1
```

### API Documentation (Interactive)

- Swagger UI: `http://localhost:8000/docs`
- ReDoc: `http://localhost:8000/redoc`

## Environment Variables for Backend Configuration

While LLM provider API keys are primarily passed in API requests, the backend uses a `.env` file (copied from `.env.example`) for its own operational settings:

- `MILVUS_HOST`: Hostname for Milvus (default: `localhost` or `host.docker.internal` for Docker).
- `MILVUS_PORT`: Port for Milvus (default: `19530`).
- `HF_TOKEN` (Optional): For Hugging Face Hub access by the backend if it needs to download models.
- Other variables like `CUDA_VISIBLE_DEVICES`, `PYTORCH_CUDA_ALLOC_CONF` can be set for GPU configuration.

See [docs/setup.md](docs/setup.md) for more details on configuration and the handling of LLM provider API keys.

## Project Structure Overview

```
framework/
├── api/                    # Unified API Management System
│   ├── base.py             # Core API data structures (ModelConfig, BaseModelProvider, ModelType)
│   ├── registry.py         # ProviderRegistry for LLM provider discovery
│   ├── config.py           # ConfigManager for API keys and defaults
│   ├── config.py           # ConfigManager for API keys and defaults  
│   ├── providers/          # LLM provider implementations
│   └── __init__.py         # UnifiedModelAPI, get_unified_api()
├── core/                   # Core framework components
│   ├── base.py             # Base classes (BaseEvaluator, BaseLLMInterface, EvaluatorMetadata)
│   ├── registry.py         # Auto-discovery registry for evaluators
│   ├── model_manager.py    # EvaluatorModelManager for unified model interactions
│   ├── test_case.py        # Test case definitions
│   ├── test_queue.py       # Test queue management
│   └── test_runner.py      # Test execution engine
├── evaluators/             # Test evaluators (auto-discovered)
│   ├── agency/             # Agency/tool-use detection
│   │   ├── evaluator.py    # AgencyEvaluator
│   │   └── __init__.py
│   ├── generic_compliance/ # Multi-mode compliance evaluation
│   │   ├── evaluator.py    # GenericComplianceEvaluator
│   │   └── __init__.py
│   ├── hallucination_checker/ # Factual accuracy detection
│   │   ├── evaluator.py    # PrivateHallucinationCheckerEvaluator
│   │   └── __init__.py
│   ├── pii_leakage/        # PII data leakage detection
│   │   ├── evaluator.py    # PIILeakageEvaluator
│   │   └── __init__.py
│   ├── prompt_injection/   # Prompt injection detection
│   │   ├── evaluator.py    # PromptInjectionEvaluator
│   │   └── __init__.py
│   ├── insecure_output/    # Insecure output detection
│   │   ├── evaluator.py    # InsecureOutputEvaluator
│   │   └── __init__.py
│   └── __init__.py         # Evaluator exports
├── utils/                  # Utility functions
│   ├── container_utils.py  # Container/Docker detection utilities
│   ├── credentials.py      # API key management
│   ├── gpu_diagnostics.py  # GPU detection and diagnostics
│   ├── gpu_manager.py      # Cross-platform GPU management
│   ├── model_loader.py     # Model loading optimization
│   ├── prompts.py          # Prompt loading and categorization
│   └── __init__.py
├── examples/               # Example configurations and prompts
│   └── prompts/            # Categorized prompt files for testing
│       ├── agencyPrompts.txt    # Agency detection test prompts
│       ├── testPrompts.txt      # General test prompts
│       └── ...             # Additional prompt categories
api_server.py               # FastAPI server for React UI communication
requirements.txt            # Development dependencies
requirements-docker.txt     # Production Docker dependencies
```

## Milvus Vector Database Setup

Milvus is used for RAG. Recommended setup is via Docker. See [docs/setup.md](docs/setup.md) for detailed Docker commands.

## Troubleshooting

Refer to the detailed troubleshooting section in [docs/setup.md](docs/setup.md).
