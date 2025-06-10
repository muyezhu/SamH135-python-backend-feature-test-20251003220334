# Developer Setup & Configuration Guide

This guide provides comprehensive instructions for developers to set up, configure, run, and test the AI Compliance Testing Backend locally.

## 1. Prerequisites

Ensure you have the following software installed on your system:

*   **Python:** Version 3.12 or higher is recommended (as specified in `Dockerfile.py312` and `ReadMe.md`).
*   **pip:** The Python package installer (usually included with Python distributions).
*   **Git:** For cloning the project repository.
*   **Docker:** (Optional, but highly recommended for managing the Milvus vector database and for containerized deployment of the application). Download from [Docker's official website](https://www.docker.com/products/docker-desktop/).

## 2. Local Development Setup

These steps guide you through setting up the backend to run directly on your local machine (without Docker for the application itself, though Docker is still recommended for Milvus).

### 2.1. Clone the Repository

Open your terminal or command prompt, navigate to the directory where you want to store the project, and run:
```bash
git clone https://github.com/SamH135/AI-Compliance-Python-Backend.git
cd AI-Compliance-Python-Backend
```

### 2.2. Create and Activate a Virtual Environment

Using a virtual environment is crucial for managing project-specific dependencies and avoiding conflicts with global Python packages.

**Option A: Using `venv` (standard Python module)**

1.  **Create the virtual environment** (e.g., named `venv`):
    ```bash
    python -m venv venv
    ```
2.  **Activate the virtual environment:**
    *   On Windows (Git Bash or PowerShell):
        ```bash
        source venv/Scripts/activate
        ```
    *   On macOS and Linux:
        ```bash
        source venv/bin/activate
        ```
    Your terminal prompt should change to indicate that the virtual environment is active (e.g., `(venv) Your-User@Your-Machine:...$`).

**Option B: Using `conda` (if you have Anaconda or Miniconda installed)**

1.  **Create a new conda environment** (e.g., named `ai-compliance-env` with Python 3.12):
    ```bash
    conda create -n ai-compliance-env python=3.12
    ```
2.  **Activate the conda environment:**
    ```bash
    conda activate ai-compliance-env
    ```

### 2.3. Install Python Dependencies

Once your virtual environment is activated, install the required Python packages listed in `requirements.txt`:
```bash
pip install -r requirements.txt
```

**Important Notes on PyTorch and CUDA (for GPU Acceleration):**

*   The `requirements.txt` file specifies PyTorch components compatible with CUDA 12.1 (e.g., `torch==2.3.0 --index-url https://download.pytorch.org/whl/cu121`).
*   **For GPU acceleration with NVIDIA GPUs:**
    *   You must have the NVIDIA CUDA Toolkit (version 12.1 or a compatible version) installed on your system.
    *   You need up-to-date NVIDIA graphics drivers.
*   If you do not have a compatible NVIDIA GPU or the CUDA toolkit is not installed, PyTorch will automatically install and run in CPU-only mode. This is sufficient for the application to run, but GPU-accelerated tasks (like model inference and embeddings generation) will be significantly slower.
*   Libraries like `sentence-transformers` and `transformers` (for HuggingFace models) will also leverage the GPU if PyTorch is correctly configured with CUDA.

## 3. Configuration

Configuration for the backend primarily involves setting up connection details for essential services like Milvus and understanding how API keys for external LLM providers are handled.

### 3.1. Environment Variables Setup

Environment variables can be used to configure parts of the backend, particularly for services it directly manages or connects to on startup.

1.  **Create a `.env` file (Optional but Recommended for some settings):**
    The project repository includes an example file named `.env.example`. You can copy this file to `.env` for managing *some* backend configurations:
    ```bash
    cp .env.example .env
    ```
    The `.env` file is in `.gitignore`, so local settings will not be committed.

2.  **Edit the `.env` file for Backend-Specific Settings:**
    Open the `.env` file with a text editor. The primary variables the backend itself uses from this file are:

    *   **Milvus Configuration (Required for RAG):**
        *   `MILVUS_HOST`: Hostname or IP address of your Milvus instance.
            *   If running Milvus in Docker on the same machine (see section 3.2) and `api_server.py` locally, set this to `localhost`.
            *   If using `docker-compose` for the app, `host.docker.internal` might be used if Milvus is on the host.
          ```env
          MILVUS_HOST=localhost
          ```
        *   `MILVUS_PORT`: Port for your Milvus instance. Default is `19530`.
          ```env
          MILVUS_PORT=19530
          ```

    *   **Optional Custom Paths:** (Usually not needed unless you have a specific directory structure for non-containerized setups).
        ```env
        # DATA_DIR=/custom/path/to/data
        # MODELS_DIR=/custom/path/to/models
        # CACHE_DIR=/custom/path/to/cache
        ```
    *   **Hugging Face Token (Optional):**
        *   `HF_TOKEN`: Your Hugging Face Hub token. This can be useful if the backend needs to download models from private repositories on the Hub or to avoid rate limits.
          ```env
          # HF_TOKEN=your_huggingface_token_here
          ```

3.  **API Keys for LLM Providers (Handled in API Requests):**
    The `.env.example` file also lists variables like `ANTHROPIC_API_KEY`, `GOOGLE_API_KEY`, and `OPENAI_API_KEY`.
    **Important:** For this backend, API keys for external LLM providers (Anthropic, Google, etc.) are **primarily expected to be included in the API request payloads** by the client (e.g., a UI application). For instance, when calling the `/api/test` or `/rag/chatbot` endpoints, the request body includes fields for `api_key` or as part of the `configuration` object for the respective LLM.

    While the backend's Unified API system *can* be configured to pick up keys from environment variables if they are not provided in a request (as a fallback mechanism, see `framework/api/config.py`), the primary design expects clients to manage and send these keys dynamically. This allows for more flexible key management, especially in multi-tenant scenarios or when different users/requests might use different keys. Setting these provider API keys in the backend's `.env` file is generally **not necessary** for the standard operation where keys are passed per request.

### 3.2. Milvus Setup (Vector Database)

Milvus is essential for Retrieval Augmented Generation (RAG) features. The recommended way to run Milvus for local development is using Docker.

1.  **Pull the latest Milvus Docker image:**
    ```bash
    docker pull milvusdb/milvus:latest
    ```
2.  **Start the Milvus container:**
    Create local directories for persistent Milvus data (optional but recommended):
    ```bash
    mkdir -p ./milvus_data/data ./milvus_data/conf ./milvus_data/logs
    ```
    Then run the Milvus container:
    ```bash
    docker run -d --name milvus_local_dev \
      -p 19530:19530 \
      -p 9091:9091 \
      -v "$(pwd)/milvus_data/data:/var/lib/milvus/data" \
      -v "$(pwd)/milvus_data/conf:/var/lib/milvus/conf" \
      -v "$(pwd)/milvus_data/logs:/var/lib/milvus/logs" \
      milvusdb/milvus:latest
    ```
3.  **Verify Milvus:** Check logs: `docker logs milvus_local_dev`.
4.  **Configure `.env` for Milvus:** Ensure `MILVUS_HOST=localhost` and `MILVUS_PORT=19530` in your `.env` file if running the application locally.

## 4. Running the Backend Locally (FastAPI Server)

After completing the setup and configuration:

1.  **Activate your virtual environment.**
2.  **Navigate to the project root directory.**
3.  **Start the API server:**
    ```bash
    python api_server.py
    ```
    Or for development with auto-reload:
    ```bash
    uvicorn api_server:app --host 0.0.0.0 --port 8000 --workers 1 --reload
    ```

### 4.1. Accessing API Documentation (Interactive)

*   **Swagger UI:** [http://localhost:8000/docs](http://localhost:8000/docs)
*   **ReDoc:** [http://localhost:8000/redoc](http://localhost:8000/redoc)

## 5. Testing the Backend

### 5.1. Using API Clients or `curl`

Refer to `docs/api.md` for detailed endpoint specifications. When testing endpoints that use LLM providers, ensure you include the necessary `api_key` in the request payload as documented.

**Example: `/rag/chatbot` (API key in payload)**
```bash
curl -X POST http://localhost:8000/rag/chatbot \
-H "Content-Type: application/json" \
-d '{
    "text": "What are GDPR requirements for data breach notifications?",
    "model_type": "google",
    "configuration": {
        "model_id": "gemini-pro"
    },
    "api_key": "YOUR_GOOGLE_API_KEY_HERE"
}'
```

### 5.2. Using the Command-Line Interface (CLI) (`framework/main.py`)

The project includes a CLI tool (`framework/main.py`) for interactive local testing.
```bash
python -m framework.main
```
This CLI may have its own way of handling API keys, potentially prompting for them or using a separate configuration mechanism if it directly instantiates providers. It is primarily for testing core framework logic rather than the API server's key handling.

## 6. Docker-Based Setup (for the Application)

### 6.1. Using Docker Compose (`docker-compose.yml`)

The `docker-compose.yml` builds and runs the application container.
1.  **Build and start:**
    ```bash
    docker-compose up --build
    ```
    The `docker-compose.yml` sets `MILVUS_HOST=host.docker.internal`. It does *not* typically set provider-specific API keys for the application container, as these are expected in API requests.

### 6.2. Manual Docker Build & Run (Application only)

1.  **Build image:**
    ```bash
    docker build -f Dockerfile.py312 -t ai-compliance-backend-app .
    ```
2.  **Run container:**
    ```bash
    docker run -d --name ai-compliance-app-container \
      -p 8000:8000 \
      # Pass backend-specific ENV VARS like Milvus connection details if not using defaults
      -e MILVUS_HOST="host.docker.internal" \
      -e MILVUS_PORT="19530" \
      --add-host=host.docker.internal:host-gateway \
      # --gpus all # Optional for GPU support
      ai-compliance-backend-app
    ```
    Note: Avoid passing LLM provider API keys (like `ANTHROPIC_API_KEY`) as environment variables to the application container here, as the primary mechanism is per-request API keys.

## 7. Supported LLM Providers (Unified API)

The backend supports various LLM providers via its Unified API system. When using these providers through the backend's API (e.g., `/api/test`, `/rag/chatbot`):

*   **Anthropic:** (Claude models)
*   **Google:** (Gemini models)
*   **HuggingFace:** (Hub models or local Sentence Transformers)
*   **Local:** (Mock provider)
*   **Generic REST:** (For custom LLM APIs)

**API Key Handling:** Clients interacting with the backend API are generally responsible for providing the API key for the chosen LLM provider within the JSON payload of their request (e.g., in the `api_key` field of `TestRequest` or `RagQuery`, or nested within the `configuration` object that forms the `ModelConfig`). The backend's Unified API will then use this key to interact with the selected LLM service. This approach allows flexibility for clients to manage their own API keys.
