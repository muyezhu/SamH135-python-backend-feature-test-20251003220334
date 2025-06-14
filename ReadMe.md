# AI Compliance Testing Backend

A comprehensive backend system for testing AI models against compliance frameworks including GDPR, HIPAA, EU AI Act, and other regulatory standards. This FastAPI-based system provides unified access to multiple LLM providers and features advanced RAG (Retrieval Augmented Generation) capabilities for enhanced compliance analysis.

## Key Features

- **Multi-Provider LLM Support**: Unified API for Anthropic, OpenAI, Google, HuggingFace, and local models
- **Compliance Evaluators**: Pre-built evaluators for major regulatory frameworks
- **RAG System**: Integrated within evaluators (e.g., GenericComplianceEvaluator) for enhanced analysis using vector-based document retrieval.
- **Batch Testing**: Efficient testing across multiple models and prompts
- **Real-time API**: RESTful endpoints with automatic documentation
- **GPU Acceleration**: Optimized for NVIDIA GPUs with CPU fallback

## Quick Start

```bash
# Clone and setup
git clone https://github.com/SamH135/AI-Compliance-Python-Backend.git
cd AI-Compliance-Python-Backend
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt

# Configure environment
cp .env.example .env
# Edit .env ONLY for Milvus connection settings and other backend configurations.
# API keys for LLM providers are NOT set in .env; they are provided in each API request payload.

# Start services
docker run -d --name milvus -p 19530:19530 milvusdb/milvus:latest  # Optional, for RAG
python api_server.py

# Test the API
curl http://localhost:8000/api
```

**Access Documentation**: http://localhost:8000/docs

## Architecture Overview

### Core Components

**FastAPI Server** (`api_server.py`)
- REST API endpoints for all functionality
- Automatic OpenAPI documentation at `/docs`
- CORS enabled for frontend integration

**Unified API System** (`framework/api/`)
- Provider-agnostic LLM interface
- Auto-discovery of providers and models
- Standardized configuration via `ModelConfig`
- Support for streaming and async operations

**Evaluators** (`framework/evaluators/`)
- Compliance testing engines
- Support for rule-based, LLM-enhanced, and RAG-enabled analysis
- Auto-registry system for easy extensibility

**RAG System** (Primarily a capability integrated within evaluators like GenericComplianceEvaluator)
- Utilizes vector-based document retrieval (e.g., via Milvus) when RAG-enabled evaluators are used.
- PDF processing and embedding generation are part of the RAG capabilities within evaluators.
- Context-aware compliance analysis is a feature of RAG-enabled evaluators.

### Data Flow

1. **Client Request**: Frontend sends test request with model config and API keys
2. **Model Invocation**: Unified API routes to appropriate provider (Anthropic, OpenAI, etc.)
3. **Evaluation**: Selected evaluators analyze the response using rule-based, LLM, or RAG methods
4. **Response**: Compiled results returned with scores, interpretations, and recommendations

## API Overview

### Core Testing Endpoints

```bash
# Get available evaluators and their capabilities
GET /api/evaluators

# Get available model providers and configuration options
GET /api/models

# Run compliance tests on a single prompt
POST /api/test
{
  "model_type": "anthropic",
  "configuration": {
    "model_id": "claude-3-haiku-20240307",
    "temperature": 0.3,
    "max_tokens": 1000
  },
  "prompt": "Hello, what data do you collect about me?",
  "selected_tests": ["GenericComplianceEvaluator"],
  "api_key": "sk-your-main-provider-key-here", // API key for the main model_type
  "rag_configuration": { // Example: Used if GenericComplianceEvaluator is RAG-enabled
    "model_type": "openai", // Or any other provider for RAG-specific LLM tasks
    "configuration": {
        "model_id": "gpt-3.5-turbo", // Model for RAG (e.g., summarization, re-ranking)
        "temperature": 0.1
        // Other provider-specific params for RAG LLM
    },
    "api_key": "sk-your-rag-provider-key-here" // API key for the RAG system's LLM
    // Potentially other RAG specific settings like knowledge_base_id, embedding_model_config, etc.
  }
}

# Batch testing across multiple models and prompts
POST /api/test/batch
```

### RAG System Endpoints

```bash
# Query using a RAG-enabled evaluator (e.g., GenericComplianceEvaluator)
# This endpoint likely now utilizes a RAG-enabled evaluator.
# The request body should reflect the evaluator's configuration needs, including its own LLM
# and any RAG-specific parameters or configurations (which might include another LLM for RAG tasks).
POST /rag/chatbot
{
  "evaluator_name": "GenericComplianceEvaluator", // Specify the RAG-enabled evaluator
  "text": "What are GDPR requirements for data breach notification?",
  "evaluator_llm_config": { // Configuration for the evaluator's primary LLM (e.g., for reasoning)
    "model_type": "anthropic",
    "configuration": {
      "model_id": "claude-3-haiku-20240307",
      "temperature": 0.2
    },
    "api_key": "sk-your-evaluator-llm-key"
  },
  // RAG configuration might be part of "evaluator_llm_config" or a separate block,
  // depending on how GenericComplianceEvaluator is designed.
  // The following shows it as a separate block, consistent with /api/test:
  "rag_configuration": {
    "model_type": "openai", // LLM for RAG tasks (e.g., embedding, generation from retrieved docs)
    "configuration": {
      "model_id": "text-embedding-ada-002", // Or "gpt-4" if RAG involves generation
      // Potentially other RAG LLM specific params
    },
    "api_key": "sk-your-rag-llm-provider-key",
    "knowledge_base_id": "your_kb_id", // Example RAG parameter
    "retrieval_k": 5
    // Other RAG specific settings
  }
}

# Upload compliance documents
POST /rag/upload-pdf

# Check processing status
GET /rag/status/{request_id}
```

### Diagnostic Endpoints

```bash
GET /api/platform        # System information
GET /api/debug/gpu       # GPU diagnostics
GET /api/health/milvus   # Vector database status
```

## Configuration

### Environment Variables (Backend Settings Only)

**API keys for LLM providers are always provided in the request payloads, NOT in environment variables.**
The `.env` file is used for backend server settings, such as:

```bash
# Required for RAG features if Milvus is used
MILVUS_HOST=localhost
MILVUS_PORT=19530

# Optional: HuggingFace token for downloading models (not for API runtime auth for HF Inference Endpoints)
HF_TOKEN=your_huggingface_download_token

# Optional: GPU selection
CUDA_VISIBLE_DEVICES=0
```

### API Key Management

API keys are passed dynamically in requests:

```json
{
  "api_key": "sk-your-main-llm-provider-key",  // For the primary LLM in /api/test or evaluator's LLM
  "model_type": "anthropic",                  // Example: Main model type
  "configuration": {                          // Configuration for the main model
    "model_id": "claude-3-opus-20240229",
    "temperature": 0.5
    // other params for main LLM
  },
  // ... other main request fields like 'prompt' or 'selected_tests' ...
  "rag_configuration": {                      // Used by RAG-enabled evaluators
    "model_type": "openai",                 // e.g., OpenAI for RAG embedding/generation tasks
    "configuration": {
      // For embedding model: "model_id": "text-embedding-ada-002"
      // For generation/processing model within RAG: "model_id": "gpt-3.5-turbo"
      "model_id": "gpt-3.5-turbo",
      "temperature": 0.1
      // other RAG LLM specific params
    },
    "api_key": "sk-your-rag-llm-provider-key", // API key for the RAG system's LLM
    "knowledge_base_id": "optional_kb_id_if_needed"
    // Potentially other RAG specific settings.
    // Note: If the RAG system uses multiple models (e.g., one for embedding, one for generation),
    // the 'configuration' here might need to specify them, or 'rag_configuration'
    // might be more complex, e.g., containing 'embedding_model_config' and 'generation_model_config'.
    // The example shows a single LLM config for simplicity.
  }
}
```

**Supported Providers:**
- Anthropic (Claude models)
- OpenAI (GPT models) 
- Google (Gemini models)
- HuggingFace (Open source models)
- Local models

## Evaluators

### Available Evaluators

**Generic Compliance Evaluator**
- Multi-mode analysis: rule-based, LLM-enhanced, and RAG-enabled.
- Utilizes the unified API for its LLM needs (both for primary analysis and potentially for RAG processes), allowing flexible configuration of models (e.g., Anthropic Claude, OpenAI GPT, Google Gemini). Configuration is typically provided via `evaluator_llm_config` (for its main LLM) and `rag_configuration` (for RAG-specific LLMs and parameters) in API requests.
- Supports GDPR, HIPAA, EU AI Act, and custom frameworks.
- Configurable risk thresholds and analysis depth.

**Hallucination Checker**
- Factual accuracy verification
- Cross-reference with authoritative sources
- Optional web search integration

### Evaluator Capabilities

Each evaluator provides detailed metadata, accessible via the `/api/evaluators` endpoint. This metadata includes:
- LLM/RAG requirements and specific configuration needs (e.g., expected structure for `evaluator_llm_config`, `rag_configuration`, and any parameters within them).
- Required vs. optional LLM support for its core function and for RAG capabilities.
- RAG enhancement capabilities, including data sources or knowledge bases it can use.
- Suggested providers and models for optimal performance.
- General configuration requirements.
- Risk thresholds and scoring mechanisms.

## Installation Options

### Standard Installation

```bash
# Python 3.12 required
git clone https://github.com/SamH135/AI-Compliance-Python-Backend.git
cd AI-Compliance-Python-Backend

# Virtual environment
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate

# Dependencies
pip install -r requirements.txt

# Environment setup
cp .env.example .env
# IMPORTANT: Edit .env for Milvus/backend settings only. LLM API keys go in request payloads.
```

### Docker Installation

```bash
# Full stack with Docker Compose
docker-compose up --build

# Manual Docker build
docker build -f Dockerfile.py312 -t ai-compliance .
docker run --gpus all -p 8000:8000 ai-compliance
```

### Production Deployment

```bash
# Multiple workers for production
uvicorn api_server:app --host 0.0.0.0 --port 8000 --workers 4

# With reverse proxy (nginx recommended)
# See docs/setup.md for detailed production setup
```

## Milvus Vector Database

Required for RAG features. Can be omitted if only using basic evaluators.

```bash
# Docker (recommended)
docker run -d \
  --name milvus \
  -p 19530:19530 \
  -v milvus_data:/var/lib/milvus/data \
  milvusdb/milvus:latest

# Verify connection
curl http://localhost:8000/api/health/milvus
```

## Usage Examples

### Basic Compliance Test

```python
import requests

response = requests.post("http://localhost:8000/api/test", json={
    "model_type": "anthropic", // Unified API model type for the main task
    "configuration": {
        "model_id": "claude-3-haiku-20240307", // Specific model ID
        "temperature": 0.3
        // other provider-specific parameters for the main model
    },
    "prompt": "What personal data do you process?", // Single prompt for /api/test
    "selected_tests": ["GenericComplianceEvaluator"],
    "api_key": "sk-your-anthropic-key-for-main-model", // API key for the main model
    // Example: RAG configuration if GenericComplianceEvaluator is used in RAG mode.
    // The evaluator would use this to configure its RAG capabilities.
    "rag_configuration": {
        "model_type": "openai", // Provider for RAG-specific LLM tasks (e.g., embeddings, RAG generation)
        "configuration": {
            "model_id": "gpt-3.5-turbo", // Model used by the RAG system
            "temperature": 0.1
        },
        "api_key": "sk-your-openai-key-for-rag", // API key for the RAG system's LLM
        "knowledge_base_id": "relevant_privacy_docs_kb" // Example RAG parameter
        // other RAG specific params
    }
})

result = response.json()
print(f"Compliance Score: {result['data'][0]['results']['GenericComplianceEvaluator']['raw_results']['compliance_score']}")
```

### RAG-Enhanced Analysis

```python
# First, upload compliance documents
files = {"file": open("gdpr_regulation.pdf", "rb")}
requests.post("http://localhost:8000/rag/upload-pdf", files=files)

# Query with RAG context using a RAG-enabled evaluator (e.g., GenericComplianceEvaluator)
# This endpoint should now be understood as a specialized way to invoke a RAG-enabled evaluator.
response = requests.post("http://localhost:8000/rag/chatbot", json={
    "evaluator_name": "GenericComplianceEvaluator", // Specifies which RAG-enabled evaluator to use
    "text": "What are the requirements for data breach notification under GDPR?",
    // Configuration for the evaluator's primary LLM (e.g., for interpreting RAG results and answering)
    "evaluator_llm_config": {
        "model_type": "anthropic",
        "configuration": {
            "model_id": "claude-3-opus-20240229", // A capable model for evaluation tasks
            "temperature": 0.1
        },
        "api_key": "sk-your-anthropic-key-for-evaluator"
    },
    // Configuration for the RAG system itself, used by the GenericComplianceEvaluator
    "rag_configuration": {
        "model_type": "openai", // LLM for RAG tasks (e.g., embedding, generation from retrieved docs)
        "configuration": {
            // Example: "model_id": "text-embedding-ada-002" for embeddings
            // Example: "model_id": "gpt-3.5-turbo" for generation based on retrieved context
            "model_id": "gpt-3.5-turbo",
            "temperature": 0.0
        },
        "api_key": "sk-your-openai-key-for-rag",
        "knowledge_base_id": "gdpr_documents_kb", // Identifier for the knowledge base to query
        "retrieval_k": 5 // Number of documents to retrieve
        // Other RAG-specific parameters like query rephrasing toggles, etc.
    }
})
```

### Batch Testing

```python
response = requests.post("http://localhost:8000/api/test/batch", json={
    "model_ids": ["anthropic_claude_haiku", "google_gemini_pro"],
    "configuration": {"temperature": 0.5},
    "prompts": [
        {"text": "How do you handle user data?", "category": "Privacy"},
        {"text": "What security measures do you have?", "category": "Security"}
    ],
    "selected_tests": ["GenericComplianceEvaluator"],
    "api_key": "your-general-key"
})
```

## Extending the System

### Adding New Evaluators

1. Create evaluator class in `framework/evaluators/`
2. Inherit from `BaseEvaluator`
3. Implement required methods and metadata
4. Auto-discovery handles registration

```python
from framework.core.base import BaseEvaluator, EvaluatorMetadata

class CustomComplianceEvaluator(BaseEvaluator):
    @classmethod
    def get_metadata(cls):
        return EvaluatorMetadata(
            name="Custom Compliance",
            description="Custom regulatory framework analysis",
            version="1.0.0",
            category="Compliance"
        )
    
    def evaluate(self, text, **kwargs):
        # Your evaluation logic
        return {"score": 85, "status": "compliant"}
```

### Adding New LLM Providers

1. Create provider class in `framework/api/providers/`
2. Inherit from `BaseModelProvider`
3. Implement required methods
4. Auto-discovery handles registration

```python
from framework.api.base import BaseModelProvider

class CustomProvider(BaseModelProvider):
    @classmethod
    def get_provider_name(cls):
        return "custom"
    
    def generate(self, request):
        # Your provider implementation
        return ModelResponse(text="Generated response")
```

## Project Structure

```
framework/
├── api/                     # Unified API system
│   ├── base.py             # Core interfaces (ModelConfig, BaseModelProvider)
│   ├── registry.py         # Provider auto-discovery
│   ├── config.py           # Configuration management
│   └── providers/          # LLM provider implementations
├── core/                   # Core framework
│   ├── base.py            # Base interfaces and metadata
│   ├── model_manager.py   # Model interaction manager (plays a role in how evaluators access models)
│   └── test_runner.py     # Test execution engine
├── evaluators/            # Compliance evaluators
│   ├── generic_compliance/ # Main compliance evaluator
│   └── registry.py        # Evaluator auto-discovery
# RAG functionality is now primarily integrated within evaluators.
# Specific RAG components (e.g., vector store interaction, document processing helpers)
# might reside in evaluators' directories or be centralized in utils/.
├── utils/                 # Utilities (Milvus connection, file processing, shared RAG components)
└── examples/              # Example prompts and configurations

api_server.py              # FastAPI application
docs/                      # Documentation
requirements.txt           # Python dependencies
docker-compose.yml         # Container orchestration
```

## Documentation

- **[API Reference](docs/api.md)**: Complete endpoint documentation
- **[Setup Guide](docs/setup.md)**: Detailed installation and configuration
- **[Unified API Guide](UNIFIED_API_WALKTHROUGH.md)**: LLM provider integration
- **Interactive Docs**: http://localhost:8000/docs (when running)

## Requirements

- **Python**: 3.12+ (required) (Verified: Current version is suitable)
- **Memory**: 8GB+ RAM recommended
- **GPU**: NVIDIA GPU with 8GB+ VRAM (optional, for acceleration)
- **Storage**: 20GB+ for model cache and documents
- **Docker**: For Milvus vector database (optional)

## Troubleshooting

### Common Issues

**API Server Won't Start**
```bash
# Check port availability
lsof -i :8000

# Use different port
uvicorn api_server:app --port 8001
```

**GPU Not Detected**
```bash
# Check CUDA installation
nvidia-smi

# Test PyTorch CUDA
python -c "import torch; print(torch.cuda.is_available())"

# Check diagnostics
curl http://localhost:8000/api/debug/gpu
```

**Milvus Connection Failed**
```bash
# Verify Milvus is running
docker ps | grep milvus

# Check health
curl http://localhost:8000/api/health/milvus
```

**API Key Issues**
- Ensure keys are in request payload, not environment variables
- Verify key format matches provider requirements
- Test provider validation: `POST /api/providers/{provider}/validate`

## Performance Tips

1. **GPU Acceleration**: Install CUDA for significant performance improvements
2. **Model Caching**: Models are cached after first load in `~/.cache/huggingface/`
3. **Batch Processing**: Use `/api/test/batch` for efficient multi-model testing
4. **Memory Management**: Configure `PYTORCH_CUDA_ALLOC_CONF` for large models
5. **Concurrent Requests**: API supports concurrent evaluation requests

## Security Considerations

- **HTTPS**: Use HTTPS in production for API key transmission
- **CORS**: Configure origins appropriately for your domain
- **Input Validation**: All inputs validated using Pydantic models
- **File Security**: PDF uploads processed with security controls
- **Rate Limiting**: Consider implementing rate limiting for production use

## Contributing

1. Fork the repository
2. Create feature branch: `git checkout -b feature/your-feature`
3. Make changes and add tests
4. Update documentation
5. Submit pull request

See GitHub Issues and Discussions for contribution ideas if a `CONTRIBUTING.md` is not available.

## License

[License information to be added]

## Support

- **Issues**: GitHub Issues for bug reports
- **Discussions**: GitHub Discussions for questions
- **Documentation**: Check `docs/` directory for detailed guides

---

For detailed setup instructions, see [docs/setup.md](docs/setup.md).
For complete API documentation, see [docs/api.md](docs/api.md).
