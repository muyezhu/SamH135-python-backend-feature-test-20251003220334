# api_server.py
import asyncio
import os
import time
import traceback
import uuid
import importlib
import inspect
import pkgutil
import json
import platform
import signal
import sys
import gc
import threading
import atexit
from typing import List, Dict, Any, Optional, Union
import concurrent.futures
from contextlib import asynccontextmanager
from pathlib import Path
import re
from datetime import datetime
import logging
import aiohttp
import yaml # Added for prompt validation
from jinja2 import Template, TemplateSyntaxError # Added for prompt validation/preview

# Set up proper signal handling and memory management
def setup_signal_handlers():
    """Set up signal handlers for graceful shutdown."""

    def signal_handler(signum, frame):
        logging.info(f"Received signal {signum}, initiating graceful shutdown...")
        # Clean up resources
        cleanup_resources()
        sys.exit(0)

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)


def cleanup_resources():
    """Clean up resources to prevent memory leaks."""
    try:
        # Force garbage collection
        gc.collect()

        # Clean up CUDA memory if available
        try:
            import torch
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
                torch.cuda.synchronize()
        except:
            pass

        # Clean up thread pools
        global _thread_pool
        if _thread_pool:
            _thread_pool.shutdown(wait=False)

        logging.info("Resources cleaned up")
    except Exception as e:
        logging.error(f"Error during cleanup: {e}")


# Register cleanup function
atexit.register(cleanup_resources)

# Import platform-aware utilities
from framework.utils.container_utils import (
    is_in_container,
    set_environment_variables,
    get_platform_info,
    is_windows_subsystem_for_linux
)
from framework.utils.gpu_manager import GPUManager
from framework.utils.gpu_diagnostics import get_gpu_info, print_gpu_summary

from fastapi import FastAPI, HTTPException, UploadFile, File, Depends, APIRouter, BackgroundTasks, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from urllib3.util.retry import Retry
from requests.adapters import HTTPAdapter

# Updated LangChain imports for community components and Milvus
from langchain_community.document_loaders import PyMuPDFLoader
from langchain.text_splitter import RecursiveCharacterTextSplitter
from langchain_huggingface import HuggingFaceEmbeddings

# Import enhanced model loading utilities
from framework.utils.model_loader import preload_model_in_background, get_model_loading_info, load_model

# Configure logging with thread safety
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler('/app/logs/api_server.log', mode='a') if os.path.exists(
            '/app/logs') else logging.NullHandler()
    ]
)
logger = logging.getLogger(__name__)

# Initialize platform-specific environment
platform_info = get_platform_info()
system_name = platform_info["system"]
is_container = is_in_container()
is_wsl = is_windows_subsystem_for_linux()

# Set appropriate environment variables for the detected platform
set_environment_variables()

# Log detailed platform information
logger.info(f"Platform: {system_name} ({platform_info['release']})")
logger.info(f"Python version: {platform_info['python_version']}")
logger.info(f"Container environment: {is_container}")
logger.info(f"WSL environment: {is_wsl}")

# Run diagnostics and print summary at server startup
if logger.level <= logging.INFO:
    try:
        gpu_info = get_gpu_info()
        recommendations = gpu_info.get("recommendations", [])
        if recommendations:
            logger.info("GPU setup recommendations:")
            for rec in recommendations:
                logger.info(f"  - {rec}")
    except Exception as e:
        logger.error(f"Error running GPU diagnostics: {e}")
        logger.error(traceback.format_exc())

# working import path for the MilvusVectorStore
try:
    from langchain_milvus import Milvus as MilvusVectorStore
except ImportError as e:
    logger.error(f"Failed to import MilvusVectorStore: {str(e)}")
    raise

# Load environment variables
from dotenv import load_dotenv

load_dotenv()

# Set up Python path
project_root = Path(__file__).parent
sys.path.append(str(project_root))

# Import framework components
from framework.core.registry import Registry
from framework.utils.prompts import load_prompts, PromptCollection # Old prompt system
from framework.utils.prompt_manager import prompt_manager # New prompt manager

# Create a thread pool executor with limited workers to prevent memory issues
_thread_pool = concurrent.futures.ThreadPoolExecutor(max_workers=2, thread_name_prefix="api-worker")

# Initialize embeddings model with LangChain
embeddings_model = None
vector_store = None
COLLECTION_NAME = "ComplyAI_New"


def get_embeddings_model():
    """Initialize and return embeddings model with platform-specific optimizations."""
    global embeddings_model
    if embeddings_model is None:
        try:
            gpu_manager = GPUManager()
            device = gpu_manager.get_best_device()
            device_info = gpu_manager.get_device_info()

            if device == "cuda":
                logger.info(f"CUDA is available. Found {device_info.get('device_count', 0)} CUDA device(s).")
                logger.info(f"Using CUDA device(s): {', '.join(device_info.get('device_names', ['Unknown']))}")
            elif device == "mps":
                logger.info("Using MPS (Metal Performance Shaders) for Apple Silicon")
            else:
                logger.warning("No GPU detected. Using CPU for embeddings (this will be slower)")

            cache_dir = "/app/cache/embeddings"
            model_kwargs = {"device": device}

            # Initialize with error handling
            embeddings_model = HuggingFaceEmbeddings(
                model_name="all-mpnet-base-v2",
                model_kwargs=model_kwargs,
                encode_kwargs={"normalize_embeddings": True},
                cache_folder=cache_dir
            )

            logger.info(f"Initialized embeddings model on {device}")
            logger.info(f"Using cache directory: {cache_dir}")

        except Exception as e:
            logger.error(f"Failed to initialize embeddings model: {e}")
            logger.error(traceback.format_exc())
            raise
    return embeddings_model


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup logic
    global vector_store

    # Set up signal handlers
    setup_signal_handlers()

    # Initialize Milvus connection
    try:
        from pymilvus import connections
        from framework.utils.container_utils import get_service_host

        host = get_service_host("milvus", "localhost")
        port = os.environ.get("MILVUS_PORT", "19530")

        logger.info(f"Attempting to connect to Milvus at {host}:{port}")
        connections.connect("default", host=host, port=port)
        logger.info(f"Successfully connected to Milvus at {host}:{port}.")
    except Exception as e:
        logger.error(f"CRITICAL: Failed to connect to Milvus during application startup: {e}")
        logger.error(traceback.format_exc())

    # Initialize GPU manager
    try:
        gpu_manager = GPUManager()
        device = gpu_manager.get_best_device()
        logger.info(f"GPU Manager initialized - Best device: {device}")

        gpu_diagnostics = gpu_manager.run_diagnostics()
        gpu_hardware = gpu_diagnostics.get("gpu_hardware", [])
        if gpu_hardware:
            logger.info(f"Detected {len(gpu_hardware)} GPU(s):")
            for i, gpu in enumerate(gpu_hardware):
                gpu_name = gpu.get('name', 'Unknown')
                logger.info(f"  GPU {i + 1}: {gpu_name}")

        if device == "cuda":
            gpu_manager.log_memory_usage()
    except Exception as e:
        logger.error(f"Error running GPU diagnostics: {e}")

    # Get model loading environment information
    try:
        model_env = get_model_loading_info()
        logger.info(f"Models directory: {model_env.get('models_dir')}")
        logger.info(f"Available disk space: {model_env.get('available_disk_gb')} GB")
    except Exception as e:
        logger.error(f"Error getting model loading info: {e}")

    # Initialize Milvus collection
    try:
        vector_store = init_milvus_collection()
        if vector_store:
            logger.info(f"Successfully initialized Milvus vector store for collection '{COLLECTION_NAME}'.")
        else:
            logger.warning(f"Failed to initialize Milvus vector store for collection '{COLLECTION_NAME}'.")
    except Exception as e:
        logger.error(f"Error initializing Milvus vector store: {e}")
        logger.error(traceback.format_exc())

    # Initialize HuggingFace model preloading with conservative settings
    if preload_model_in_background is not None:
        try:
            from framework.utils.model_loader import get_gpu_memory_info, get_system_memory_info

            gpu_memory = get_gpu_memory_info()
            system_memory = get_system_memory_info()

            # Choose a small, safe model to prevent memory issues
            if device == "cuda":
                gpu_memory_gb = 0
                if gpu_memory and "devices" in gpu_memory and 0 in gpu_memory["devices"]:
                    gpu_memory_gb = gpu_memory["devices"][0].get("free_gb", 0)

                logger.info(f"Detected {gpu_memory_gb}GB of available GPU memory")

                # Use very conservative model selection
                if gpu_memory_gb > 8:
                    default_model = "microsoft/phi-1_5"  # Small, safe model
                else:
                    default_model = "microsoft/phi-1_5"  # Even for larger GPUs, start conservative
            else:
                default_model = "microsoft/phi-1_5"  # Safe CPU model

            # Only preload if we have sufficient memory
            if device == "cuda" and gpu_memory_gb > 4:
                preload_model_in_background(default_model)
                logger.info(f"Started preloading model {default_model}")
            else:
                logger.info("Skipping model preloading to conserve memory")
        except Exception as e:
            logger.warning(f"Failed to preload HuggingFace model: {e}")

    logger.info(f"API server startup complete on {system_name}")
    if is_container:
        logger.info("Running in container mode")
    if is_wsl:
        logger.info("Running in Windows Subsystem for Linux")

    yield  # Application runs here

    # Cleanup logic
    logger.info("Shutting down API server...")
    cleanup_resources()


# Create the FastAPI app with the lifespan
app = FastAPI(lifespan=lifespan)

# CORS configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["*"],
    expose_headers=["*"],
    max_age=600,
)

# Initialize framework
Registry.discover_evaluators()
Registry.discover_llm_interfaces()

# Milvus Document Management Models
MilvusDocumentID = Union[int, str]

class MilvusDocumentResponse(BaseModel):
    id: MilvusDocumentID
    page_content: str
    metadata: Dict[str, Any]
    collection_name: str

class MilvusActionResponse(BaseModel):
    status: str  # e.g., "success", "error"
    message: str
    doc_id: Optional[MilvusDocumentID] = None


class MilvusCollectionDetailsResponse(BaseModel):
    name: str
    description: Optional[str] = None # Schema description might be None
    num_entities: int
    primary_field: Optional[str] = None
    aliases: List[str]
    auto_id: bool
    consistency_level: str
    fields: List[Dict[str, Any]]
    indexes: List[Dict[str, Any]]
    is_empty: bool
    loaded_state: Optional[str] = None # For Milvus 2.3+
    partitions: List[str]
    # Potentially add more fields like num_partitions, created_utc_timestamp if available directly


class MilvusDocumentInfo(BaseModel):
    id: MilvusDocumentID
    brief_info: Optional[str] = None
    collection_name: str

class PaginatedMilvusDocumentResponse(BaseModel):
    documents: List[MilvusDocumentInfo]
    total_count: Optional[int] = None
    limit: int
    offset: int
    has_more: bool


# Pydantic models for Prompt Templates endpoint
class PromptTemplateInfo(BaseModel):
    name: str
    description: Optional[str] = None
    category: Optional[str] = None
    version: Optional[str] = None
    variables: Optional[List[str]] = None # Add variables list


class PromptTemplateListResponse(BaseModel):
    success: bool
    templates: List[PromptTemplateInfo]


# Pydantic models for Prompt Template CRUD operations
class PromptTemplateCreateRequest(BaseModel):
    name: str
    description: Optional[str] = None
    version: Optional[str] = "1.0.0"
    category: Optional[str] = "custom"
    variables: Optional[List[Dict[str, Any]]] = [] # e.g., [{"name": "var1", "description": "desc", "required": True, "default": "val"}]
    system_prompt: Optional[str] = None
    prompt_template: str # The main template string
    response_config: Optional[Dict[str, Any]] = {}

class PromptTemplateUpdateRequest(BaseModel):
    name: Optional[str] = None # Usually not changed, but included if name itself is updatable via this
    description: Optional[str] = None
    version: Optional[str] = None
    category: Optional[str] = None
    variables: Optional[List[Dict[str, Any]]] = None
    system_prompt: Optional[str] = None
    prompt_template: Optional[str] = None
    response_config: Optional[Dict[str, Any]] = None

class PromptTemplateResponse(BaseModel): # For single template responses (create/update)
    success: bool
    template: Optional[PromptTemplateInfo] = None # Re-use PromptTemplateInfo
    error: Optional[str] = None

class PromptTemplateDeleteResponse(BaseModel):
    success: bool
    message: Optional[str] = None
    error: Optional[str] = None


# Pydantic models for Prompt Template Validation
class PromptTemplateValidateRequest(BaseModel):
    template_content: str # YAML content as a string

class PromptValidationDetail(BaseModel):
    message: str
    type: str # e.g., "YAML_ERROR", "JINJA_SYNTAX_ERROR", "MISSING_FIELD"
    field: Optional[str] = None
    line: Optional[int] = None # If possible to determine

class PromptTemplateValidateResponse(BaseModel):
    is_valid: bool
    errors: List[PromptValidationDetail] = []
    data: Optional[Dict[str, Any]] = None # Parsed template data if valid

# Pydantic models for Prompt Preview
class PromptPreviewRequest(BaseModel):
    variables: Dict[str, Any] = {}

class PromptPreviewResponse(BaseModel):
    success: bool
    rendered_prompt: Optional[str] = None
    error: Optional[str] = None


# Process PDF with LangChain
async def process_pdf_with_langchain(content: bytes) -> List[Dict[str, Any]]:
    """Process PDF content with LangChain for better chunking."""
    try:
        # Create a temporary file
        import tempfile
        with tempfile.NamedTemporaryFile(suffix='.pdf', delete=False) as temp_file:
            temp_path = temp_file.name
            temp_file.write(content)

        # Use LangChain's document loader with thread pool
        def load_docs():
            loader = PyMuPDFLoader(temp_path)
            return loader.load()

        documents = await asyncio.get_event_loop().run_in_executor(_thread_pool, load_docs)

        # Use advanced text splitter with thread pool
        def split_docs():
            splitter = RecursiveCharacterTextSplitter(
                chunk_size=500,
                chunk_overlap=50,
                separators=["\n\n", "\n", ". ", " ", ""],
                keep_separator=True
            )
            return splitter.split_documents(documents)

        chunks = await asyncio.get_event_loop().run_in_executor(_thread_pool, split_docs)

        # Clean up temp file
        os.unlink(temp_path)

        # Convert to simple format for consistency
        result = [
            {
                "page_content": doc.page_content,
                "metadata": doc.metadata
            }
            for doc in chunks
        ]

        logger.info(f"Processed PDF into {len(result)} chunks")
        return result

    except Exception as e:
        logger.error(f"Error processing PDF: {e}")
        logger.error(traceback.format_exc())
        raise


@rag_router.post("/upload-pdf")
async def upload_pdf(file: UploadFile = File(...)):
    """Upload a PDF document to the RAG knowledge base."""
    try:
        collection_name = "ComplyAI_Direct"
        pdf_content = await file.read()

        # Open PDF with PyMuPDF
        import fitz  # PyMuPDF
        pdf = fitz.open(stream=pdf_content, filetype="pdf")

        # Extract text from PDF
        extracted_text = ""
        for page in pdf:
            extracted_text += page.get_text()

        # Create text chunks
        text_splitter = RecursiveCharacterTextSplitter(
            chunk_size=500,
            chunk_overlap=20,
            length_function=len,
        )
        docs = text_splitter.create_documents([extracted_text])
        logger.info(f"Split document into {len(docs)} chunks")

        # Generate embeddings
        embeddings = [get_embeddings_model().embed_query(doc.page_content) for doc in docs]
        ids = [i for i in range(len(docs))]
        texts = [doc.page_content for doc in docs]

        # Milvus collection setup for PDF upload
        from pymilvus import FieldSchema, CollectionSchema, DataType, connections, Collection, utility
        from framework.utils.container_utils import get_service_host

        milvus_host_lc = os.getenv("MILVUS_HOST", "localhost")
        milvus_port_lc = os.getenv("MILVUS_PORT", "19530")

        logger.info(f"Managing collection '{collection_name}' using the global 'default' Milvus connection.")

        # Verify the global 'default' connection is available
        if "default" not in connections.list_connections():
            logger.error("Milvus 'default' connection is not available for PDF upload.")
            milvus_host_global = get_service_host("milvus", "localhost")
            milvus_port_global = os.environ.get("MILVUS_PORT", "19530")
            logger.warning(
                f"Attempting to re-establish Milvus 'default' connection to {milvus_host_global}:{milvus_port_global}")
            try:
                connections.connect("default", host=milvus_host_global, port=milvus_port_global)
                logger.info(f"Successfully re-established Milvus 'default' connection.")
            except Exception as recon_e:
                logger.error(f"Failed to re-establish Milvus 'default' connection: {recon_e}")
                raise HTTPException(status_code=500, detail=f"Milvus connection failed: {recon_e}")
        else:
            logger.info(f"Confirmed global 'default' Milvus connection is active for collection '{collection_name}'.")

        # Check if collection exists and create if not
        if utility.has_collection(collection_name, using="default"):
            logger.info(f"Collection '{collection_name}' already exists. Dropping it for a fresh upload.")
            utility.drop_collection(collection_name, using="default")
        else:
            logger.info(f"Collection '{collection_name}' does not exist. It will be created.")

        # Define schema
        fields = [
            FieldSchema(name="id", dtype=DataType.INT64, is_primary=True),
            FieldSchema(name="metadata", dtype=DataType.VARCHAR, max_length=600),
            FieldSchema(name="vector", dtype=DataType.FLOAT_VECTOR, dim=768)
        ]

        # Create schema
        schema = CollectionSchema(fields=fields, description="PDF content collection")

        # Create collection
        milvus_collection = Collection(
            name=collection_name,
            schema=schema,
            using="default",
            shards_num=2
        )
        logger.info(f"Created new collection: '{collection_name}'.")

        # Insert data
        entities = [ids, texts, embeddings]
        insert_result = milvus_collection.insert(entities)
        logger.info(f"Insertion result for '{collection_name}': {insert_result}")

        # Create index
        milvus_collection.create_index(
            field_name="vector",
            index_params={
                "index_type": "IVF_FLAT",
                "metric_type": "L2",
                "params": {"nlist": 128}
            },
            using="default"
        )
        logger.info(f"Created index on vector field for collection '{collection_name}'.")

        # Load collection to memory for searching
        milvus_collection.load(using="default")
        logger.info(f"Collection '{collection_name}' loaded into memory.")

        # Update the global vector_store
        global vector_store
        embeddings_model_instance = get_embeddings_model()
        vector_store = MilvusVectorStore(
            embedding_function=embeddings_model_instance,
            collection_name=collection_name,
            connection_args={"host": milvus_host_lc, "port": milvus_port_lc, "alias": "default"},
            text_field="metadata"
        )
        logger.info(f"Global vector_store updated to use collection '{collection_name}'.")

        return {"status": "success", "inserted": len(ids)}

    except Exception as e:
        logger.error(f"Error uploading PDF: {e}")
        logger.error(traceback.format_exc())
        raise HTTPException(status_code=500, detail=str(e))


# Placeholder for Milvus router (to be fully initialized later)
milvus_router = APIRouter(prefix="/milvus", tags=["milvus_ops"])

# Import Collection, utility, and DataType from pymilvus for the new endpoints
from pymilvus import Collection, utility, DataType

@milvus_router.get("/documents/{doc_id}", response_model=MilvusDocumentResponse)
async def view_document(doc_id: MilvusDocumentID, collection_name: Optional[str] = Query(COLLECTION_NAME)):
    """
    Retrieve a single document from a specified Milvus collection by its ID.
    """
    try:
        logger.info(f"Attempting to view document with id '{doc_id}' from collection '{collection_name}'")

        # Check if the collection exists
        if not utility.has_collection(collection_name, using="default"):
            logger.warning(f"Collection '{collection_name}' not found.")
            raise HTTPException(status_code=404, detail=f"Collection '{collection_name}' not found")

        milvus_collection = Collection(collection_name, using="default")

        # Determine primary key field name
        # A more robust method would be to inspect milvus_collection.schema.primary_field.name
        # For now, using the provided logic.
        if collection_name == "ComplyAI_Direct":
            pk_field = "id"
        elif collection_name == COLLECTION_NAME: # ComplyAI_New (default)
            # Langchain Milvus integration typically uses "pk" as the primary key field name
            # when it auto-creates it. If the collection was created differently, this might need adjustment.
            # Let's try to inspect schema, otherwise fallback to "pk"
            try:
                pk_field = milvus_collection.schema.primary_field.name
                logger.info(f"Determined PK field for '{collection_name}' from schema: '{pk_field}'")
            except Exception as e:
                logger.warning(f"Could not determine PK field from schema for '{collection_name}': {e}. Falling back to 'pk'.")
                pk_field = "pk" # Default for Langchain Milvus if not specified
        else:
            # For other collections, attempt to get from schema or default to 'id'
            try:
                pk_field = milvus_collection.schema.primary_field.name
                logger.info(f"Determined PK field for '{collection_name}' from schema: '{pk_field}'")
            except Exception as e:
                logger.warning(f"Could not determine PK field from schema for '{collection_name}': {e}. Falling back to 'id'.")
                pk_field = "id"


        # Load collection if not already loaded (Milvus typically auto-loads on query, but explicit is safer)
        if not milvus_collection.has_index():
             logger.info(f"Collection '{collection_name}' has no index. Data might not be loaded or searchable efficiently.")
        # milvus_collection.load() # .load() can be time-consuming, often not needed before query if data is small or auto-loaded.
        # Let's check num_entities to see if it's empty, which might imply not loaded or actually empty.
        stats = milvus_collection.num_entities
        logger.info(f"Collection '{collection_name}' current entity count: {stats}")


        # Construct query expression
        if isinstance(doc_id, int):
            expr = f"{pk_field} == {doc_id}"
        else: # str
            expr = f'{pk_field} == "{doc_id}"'
        logger.info(f"Executing query on '{collection_name}' with expression: '{expr}'")

        # Query Milvus
        # output_fields=["*", pk_field] might be redundant if pk_field is already in "*"
        # For Langchain created collections, "text" or "page_content" is usually the text field.
        # Metadata is often a JSON string in a field named "metadata".
        # For ComplyAI_Direct, text is in 'metadata' (which is a string, not dict)
        # For ComplyAI_New, text is in 'page_content', metadata in 'metadata' (dict)
        
        output_fields_list = ["*"] # Start with all fields
        # Ensure pk_field is explicitly requested if not already part of "*" in some Milvus versions/setups
        if pk_field not in output_fields_list:
            output_fields_list.append(pk_field)

        results = milvus_collection.query(expr=expr, output_fields=output_fields_list, limit=1)
        logger.debug(f"Query results: {results}")

        if not results:
            logger.warning(f"Document with id '{doc_id}' not found in collection '{collection_name}'.")
            raise HTTPException(status_code=404, detail=f"Document with id '{doc_id}' not found in collection '{collection_name}'")

        doc_data = results[0]
        
        # Extract page_content and metadata based on collection type
        page_content = ""
        metadata_dict = {}

        if collection_name == "ComplyAI_Direct":
            # In ComplyAI_Direct, the 'metadata' field stores the text content directly.
            # There isn't a separate 'page_content' or structured metadata field from the upload logic.
            page_content = doc_data.get("metadata", "") # The text is in the 'metadata' field for this specific collection
            # Other fields in doc_data could be considered metadata if any (e.g. 'id' is already handled)
            # For ComplyAI_Direct, we don't have other specific metadata fields from the provided upload logic.
            # We will just pass other non-essential fields if any.
            metadata_dict = {k: v for k, v in doc_data.items() if k not in [pk_field, "vector", "metadata"]}

        elif collection_name == COLLECTION_NAME: # ComplyAI_New (default Langchain collection)
            page_content = doc_data.get("page_content", "")
            # Metadata from Langchain is typically stored in a 'metadata' field as a dict.
            raw_metadata = doc_data.get("metadata", {})
            if isinstance(raw_metadata, dict):
                 metadata_dict = {k: v for k, v in raw_metadata.items()} # Use as is
            elif isinstance(raw_metadata, str): # If metadata is a string, try to parse as JSON
                try:
                    metadata_dict = json.loads(raw_metadata)
                except json.JSONDecodeError:
                    logger.warning(f"Could not parse metadata string for doc_id {doc_id} in {collection_name}: {raw_metadata}")
                    metadata_dict = {"raw_metadata": raw_metadata} # Store as is if not parsable
            # Add any other top-level fields from doc_data to metadata_dict, excluding known ones
            for k, v in doc_data.items():
                if k not in [pk_field, "vector", "page_content", "metadata"]:
                    metadata_dict[k] = v
        else: # Fallback for other collections
            page_content = doc_data.get("text", doc_data.get("page_content", "")) # Try common text fields
            raw_metadata = doc_data.get("metadata", {})
            if isinstance(raw_metadata, dict):
                 metadata_dict = {k: v for k, v in raw_metadata.items()}
            elif isinstance(raw_metadata, str):
                try:
                    metadata_dict = json.loads(raw_metadata)
                except json.JSONDecodeError:
                    metadata_dict = {"raw_metadata": raw_metadata}
            for k, v in doc_data.items():
                if k not in [pk_field, "vector", "text", "page_content", "metadata"]:
                    metadata_dict[k] = v
        
        # Ensure 'id' in the response is the actual document ID queried for
        response_doc_id = doc_data.get(pk_field)
        if response_doc_id is None:
             logger.error(f"Primary key field '{pk_field}' not found in query result for doc_id '{doc_id}' in '{collection_name}'. Result: {doc_data}")
             raise HTTPException(status_code=500, detail=f"Primary key field '{pk_field}' not found in query result.")


        return MilvusDocumentResponse(
            id=response_doc_id, # Use the actual PK value from the document
            page_content=page_content,
            metadata=metadata_dict,
            collection_name=collection_name
        )

    except HTTPException: # Re-raise HTTPExceptions directly
        raise
    except Exception as e:
        logger.error(f"Error viewing document '{doc_id}' in '{collection_name}': {e}")
        logger.error(traceback.format_exc())
        raise HTTPException(status_code=500, detail=f"Error viewing document: {str(e)}")


@milvus_router.delete("/documents/{doc_id}", response_model=MilvusActionResponse)
async def delete_document(doc_id: MilvusDocumentID, collection_name: Optional[str] = Query(COLLECTION_NAME)):
    """
    Delete a single document from a specified Milvus collection by its ID.
    """
    try:
        logger.info(f"Attempting to delete document with id '{doc_id}' from collection '{collection_name}'")

        # Check if the collection exists
        if not utility.has_collection(collection_name, using="default"):
            logger.warning(f"Collection '{collection_name}' not found for deletion.")
            raise HTTPException(status_code=404, detail=f"Collection '{collection_name}' not found")

        milvus_collection = Collection(collection_name, using="default")

        # Determine primary key field name (consistent with view_document)
        if collection_name == "ComplyAI_Direct":
            pk_field = "id"
        elif collection_name == COLLECTION_NAME: # ComplyAI_New
            try:
                pk_field = milvus_collection.schema.primary_field.name
                logger.info(f"Determined PK field for '{collection_name}' from schema: '{pk_field}'")
            except Exception as e:
                logger.warning(f"Could not determine PK field from schema for '{collection_name}': {e}. Falling back to 'pk'.")
                pk_field = "pk"
        else:
            try:
                pk_field = milvus_collection.schema.primary_field.name
                logger.info(f"Determined PK field for '{collection_name}' from schema: '{pk_field}'")
            except Exception as e:
                logger.warning(f"Could not determine PK field from schema for '{collection_name}': {e}. Falling back to 'id'.")
                pk_field = "id"

        # Load collection data into memory for searching and deletion
        # This is important for delete operations to work correctly.
        logger.info(f"Loading collection '{collection_name}' for deletion operation.")
        milvus_collection.load() # Essential for delete operations based on expressions

        # Construct query expression
        if isinstance(doc_id, int):
            expr = f"{pk_field} == {doc_id}"
        else:  # str
            expr = f'{pk_field} == "{doc_id}"'
        logger.info(f"Constructed expression for document check/deletion: '{expr}'")

        # First, query to see if the document exists
        # Querying before delete is a good practice to provide specific "not found" message
        # and to avoid trying to delete non-existent data.
        query_result = milvus_collection.query(expr=expr, output_fields=[pk_field], limit=1)
        logger.debug(f"Pre-deletion query result: {query_result}")

        if not query_result:
            logger.warning(f"Document with id '{doc_id}' (expr: '{expr}') not found in collection '{collection_name}' for deletion.")
            raise HTTPException(status_code=404, detail=f"Document with id '{doc_id}' not found for deletion in collection '{collection_name}'")

        # Perform deletion
        logger.info(f"Attempting deletion with expression: '{expr}' on collection '{collection_name}'")
        delete_result = milvus_collection.delete(expr)
        logger.info(f"Deletion result: Primary Keys deleted: {delete_result.primary_keys}, Count: {delete_result.delete_count}")
        
        # Milvus might require a flush for changes to be persisted immediately
        # and reflected in subsequent queries or counts.
        # utility.flush([collection_name]) # Consider if immediate flush is needed vs eventual consistency
        # logger.info(f"Flushed collection '{collection_name}' after deletion.")


        if delete_result.delete_count > 0:
            return MilvusActionResponse(
                status="success",
                message=f"Document with id '{doc_id}' deleted successfully from collection '{collection_name}'.",
                doc_id=doc_id
            )
        else:
            # This case might occur if the document existed moments ago but was deleted by another process,
            # or if there's an issue with the deletion mechanism not returning the correct count despite success.
            logger.warning(f"Document with id '{doc_id}' was found but delete_count was 0. Expression: '{expr}'")
            return MilvusActionResponse(
                status="error",
                message=f"Document with id '{doc_id}' found, but deletion reported 0 count. Check Milvus logs.",
                doc_id=doc_id
            )

    except HTTPException:  # Re-raise HTTPExceptions directly
        raise
    except Exception as e:
        logger.error(f"Error deleting document '{doc_id}' in '{collection_name}': {e}")
        logger.error(traceback.format_exc())
        # Check if it's a Milvus specific error that might give more context
        if "MilvusException" in str(type(e)):
             # Milvus specific error messages can be more helpful
            raise HTTPException(status_code=500, detail=f"Milvus error deleting document: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error deleting document: {str(e)}")


@milvus_router.get("/collections", response_model=List[str])
async def list_milvus_collections():
    """
    List all available collections in Milvus.
    """
    try:
        logger.info("Attempting to list Milvus collections.")
        collection_names = utility.list_collections(using="default")
        logger.info(f"Successfully retrieved collections: {collection_names}")
        return collection_names
    except Exception as e:
        logger.error(f"Failed to list Milvus collections: {e}")
        logger.error(traceback.format_exc())
        raise HTTPException(status_code=500, detail=f"Failed to list Milvus collections: {str(e)}")


@milvus_router.get("/collections/{collection_name}/stats", response_model=MilvusCollectionDetailsResponse)
async def get_milvus_collection_stats(collection_name: str):
    """
    Get detailed statistics and schema information for a specific Milvus collection.
    """
    try:
        logger.info(f"Attempting to get stats for Milvus collection: '{collection_name}'")

        if not utility.has_collection(collection_name, using="default"):
            logger.warning(f"Collection '{collection_name}' not found for stats retrieval.")
            raise HTTPException(status_code=404, detail=f"Collection '{collection_name}' not found")

        milvus_collection = Collection(collection_name, using="default")

        # Basic info
        description = milvus_collection.description
        num_entities = milvus_collection.num_entities
        is_empty = milvus_collection.is_empty # Already a bool

        # Schema related
        schema = milvus_collection.schema
        primary_field_name = schema.primary_field.name if schema.primary_field else None
        auto_id = schema.auto_id

        # Consistency level - an enum, so get its name or value
        consistency_level_val = milvus_collection.consistency_level
        consistency_level_str = str(consistency_level_val)
        if hasattr(consistency_level_val, 'name'): # For enums
            consistency_level_str = consistency_level_val.name
        
        # Fields
        fields_details = []
        for field in schema.fields:
            fields_details.append({
                "name": field.name,
                "type": str(field.dtype), # Convert dtype enum to string
                "is_primary": field.is_primary,
                "description": field.description,
                "params": field.params # Include other params like dim for vectors, max_length for varchar
            })

        # Indexes
        indexes_details = []
        for index in milvus_collection.indexes:
            # index_param_string = json.dumps(index.params) if index.params else "{}"
            indexes_details.append({
                "field_name": index.field_name,
                "index_name": index.name, # Available in newer PyMilvus versions
                "index_params": index.params # dict of params
            })
            
        # Aliases
        aliases = utility.list_aliases(collection_name=collection_name, using="default")

        # Partitions
        partition_names = [p.name for p in milvus_collection.partitions]
        
        # Loaded state (Milvus 2.3+) - use try-except for compatibility
        loaded_state_str = None
        try:
            # In PyMilvus 2.4+, loaded_state is deprecated, use get_loading_progress() or check collection.state
            # utility.load_state(collection_name, using="default") might be what we need
            # collection.state was in Milvus 2.2.x
            # For Milvus 2.3.x, utility.get_query_segment_info might be an indirect way or check replica status
            # Let's try utility.load_state if available, or fallback
            if hasattr(utility, 'load_state'):
                load_info = utility.load_state(collection_name, using="default") # This is for segments, not collection itself
                loaded_state_str = str(load_info) # This might not be what we want.
                # A better approach for "is loaded":
                # Check replica status or query segment info to infer load state.
                # This is complex. For simplicity, we can try to see if it's queryable
                # or rely on a simpler metric if available directly.
                # Milvus 2.2 had collection.state, which was simpler.
                # For now, will leave it as potentially None or a placeholder.
                # A common way is to check if num_entities > 0 and it has an index and try a small query.
                # The most direct way in Milvus 2.3+ to check if a collection is loaded to query nodes
                # is via `utility.get_loading_progress(collection_name)`. If node_ids is not empty, it's on query nodes.
                 # However, `get_loading_progress` returns dict, not a simple state string.
                # For a simpler "loaded state", we can check if it has entities and an index.
                # A more direct attribute like `collection.loaded()` doesn't exist.
                # `milvus_collection.describe()` contains `load_status` in some versions. Let's try that.
                collection_description = utility.describe_collection(collection_name, using="default")
                loaded_state_str = collection_description.get("load_status", "Unknown") if hasattr(collection_description, "get") else "Unknown"


            elif hasattr(milvus_collection, 'state'): # Older attribute
                 loaded_state_str = str(milvus_collection.state)
        except AttributeError:
            logger.warning(f"Could not determine loaded_state for collection '{collection_name}' (AttributeError).")
        except Exception as e: # Catch other Milvus errors for load state
            logger.warning(f"Error determining loaded_state for collection '{collection_name}': {e}")


        return MilvusCollectionDetailsResponse(
            name=collection_name,
            description=description,
            num_entities=num_entities,
            primary_field=primary_field_name,
            aliases=aliases,
            auto_id=auto_id,
            consistency_level=consistency_level_str,
            fields=fields_details,
            indexes=indexes_details,
            is_empty=is_empty,
            loaded_state=loaded_state_str,
            partitions=partition_names
        )

    except HTTPException: # Re-raise HTTPExceptions directly
        raise
    except Exception as e:
        logger.error(f"Failed to get stats for Milvus collection '{collection_name}': {e}")
        logger.error(traceback.format_exc())
        raise HTTPException(status_code=500, detail=f"Failed to get stats for collection '{collection_name}': {str(e)}")


@milvus_router.get("/collections/{collection_name}/documents", response_model=PaginatedMilvusDocumentResponse)
async def list_documents_in_collection(
    collection_name: str,
    limit: int = Query(20, ge=1, le=100), # Max 100 to prevent overload
    offset: int = Query(0, ge=0)
):
    """
    List documents in a specified Milvus collection with pagination.
    """
    try:
        logger.info(f"Listing documents for collection '{collection_name}' with limit={limit}, offset={offset}")

        if not utility.has_collection(collection_name, using="default"):
            logger.warning(f"Collection '{collection_name}' not found for listing documents.")
            raise HTTPException(status_code=404, detail=f"Collection '{collection_name}' not found")

        milvus_collection = Collection(collection_name, using="default")

        # Determine primary key field name and its type
        pk_field_name = "id" # Default
        pk_field_type = DataType.INT64 # Default
        try:
            primary_field = milvus_collection.schema.primary_field
            if primary_field:
                pk_field_name = primary_field.name
                pk_field_type = primary_field.dtype
                logger.info(f"Determined PK field for '{collection_name}' from schema: '{pk_field_name}' (Type: {pk_field_type})")
            else: # Should not happen for a valid collection
                logger.warning(f"No primary field found in schema for '{collection_name}'. Defaulting to '{pk_field_name}'.")
        except Exception as e:
            logger.warning(f"Could not determine PK field from schema for '{collection_name}': {e}. Defaulting to '{pk_field_name}'.")
            # Fallback based on known collections if schema check fails
            if collection_name == "ComplyAI_Direct":
                pk_field_name = "id"
                pk_field_type = DataType.INT64
            elif collection_name == COLLECTION_NAME: # ComplyAI_New
                pk_field_name = "pk" # Langchain default
                # Langchain can use INT64 or VARCHAR for PKs. Need to be careful.
                # Assuming INT64 for now if schema fails, but ideally schema check works.
                # For string PKs from Langchain, this might need adjustment if schema fails.
                # Let's refine this part if specific issues arise with string PKs in Langchain.
                # For now, we will assume utility.has_collection and schema inspection works.

        # Determine brief_info field
        brief_info_field_name = "page_content" # Default
        if collection_name == "ComplyAI_Direct":
            brief_info_field_name = "metadata" # Text is in metadata for this one
        elif collection_name == COLLECTION_NAME: # ComplyAI_New
            brief_info_field_name = "page_content"
        else: # For other collections, try 'text' then 'page_content'
            field_names_in_schema = [f.name for f in milvus_collection.schema.fields]
            if "text" in field_names_in_schema:
                brief_info_field_name = "text"
            elif "page_content" in field_names_in_schema:
                brief_info_field_name = "page_content"
            # If neither, it might be that brief_info is not applicable or needs specific handling

        output_fields = list(set([pk_field_name, brief_info_field_name]))
        # Ensure vector field is NOT in output_fields for performance unless explicitly needed
        vector_field_names = [f.name for f in milvus_collection.schema.fields if f.dtype == DataType.FLOAT_VECTOR or f.dtype == DataType.BINARY_VECTOR]
        output_fields = [f for f in output_fields if f not in vector_field_names]


        # Load collection - essential for query
        logger.info(f"Loading collection '{collection_name}' for listing documents.")
        milvus_collection.load()

        # Construct a generic query expression
        # Using expr="" is often not supported or reliable for iteration.
        # A common approach is to use an expression on the primary key.
        if pk_field_type == DataType.INT64:
            expr = f"{pk_field_name} >= 0" # Assumes non-negative IDs, common for auto-generated int PKs
        elif pk_field_type == DataType.VARCHAR:
            # For string PKs, a "like %" or "not empty" expression is common.
            # Using "pk_field_name != 'a_very_unique_non_matching_string'" is safer than "like %" if data can have anything.
            # Or, if all string PKs are expected to have some length:
            expr = f"{pk_field_name} != \"\"" # Assuming PKs are not empty strings.
            # A more robust one if strlen is available: f"strlen({pk_field_name}) >= 0" - but this is not standard Milvus expr.
        else:
            # Fallback for unknown PK types - this might fail.
            logger.warning(f"Unknown PK field type '{pk_field_type}' for '{pk_field_name}'. Using a potentially unreliable expression.")
            expr = "1==1" # This is a placeholder, Milvus might require PK in expression.
                         # A better fallback might be to try and find *any* indexed scalar field.

        logger.info(f"Querying '{collection_name}' with expr='{expr}', limit={limit}, offset={offset}, output_fields={output_fields}")
        
        # Milvus query expects expr to be non-empty if limit/offset are used without partition_names
        # However, some versions might allow iterating all if expr is simple like "pk >= 0"
        # If expr="" was intended, Milvus often defaults to error or requires specific iteration methods not used here.
        # The problem statement suggested specific expressions for int/str PKs, so we follow that.

        results = milvus_collection.query(
            expr=expr,
            output_fields=output_fields,
            limit=limit,
            offset=offset
        )
        logger.debug(f"Query results: {results}")

        documents_info = []
        for item in results:
            doc_id_val = item.get(pk_field_name)
            brief = item.get(brief_info_field_name, "")
            if isinstance(brief, str) and len(brief) > 100:
                brief = brief[:100] + "..."
            
            documents_info.append(MilvusDocumentInfo(
                id=doc_id_val,
                brief_info=brief,
                collection_name=collection_name
            ))

        total_count = None
        has_more = False
        try:
            total_count = milvus_collection.num_entities
            if total_count is not None:
                has_more = (offset + len(documents_info)) < total_count
        except Exception as e:
            logger.warning(f"Could not retrieve total_count for '{collection_name}': {e}")


        return PaginatedMilvusDocumentResponse(
            documents=documents_info,
            total_count=total_count,
            limit=limit,
            offset=offset,
            has_more=has_more
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to list documents for collection '{collection_name}': {e}")
        logger.error(traceback.format_exc())
        raise HTTPException(status_code=500, detail=f"Failed to list documents in '{collection_name}': {str(e)}")


# Include the Milvus router in the app
app.include_router(milvus_router)

# TestRequest model for the API Server
class RagConfiguration(BaseModel):
    model_type: str
    configuration: Dict[str, Any] = {}


# Updated TestRequest model
class TestRequest(BaseModel):
    model_type: str  # Provider for the main LLM
    configuration: Dict[str, Any] # Config for the main LLM
    prompt: str # Prompt for the main LLM
    selected_tests: List[str]
    prompt_template: Optional[str] = None # For evaluators like GenericComplianceEvaluator


class PromptLoadRequest(BaseModel):
    file_path: str


@app.get("/api/evaluators")
async def get_evaluators():
    """Get available evaluators with metadata"""
    evaluators = Registry.list_evaluators()
    evaluator_info = []
    failed_evaluators = []

    for name in evaluators:
        try:
            evaluator = Registry.get_evaluator(name)
            metadata = evaluator.get_metadata()
            evaluator_info.append({
                "id": name,
                "name": metadata.name,
                "description": metadata.description,
                "version": metadata.version,
                "category": metadata.category,
                "tags": metadata.tags,
                "output_format": getattr(metadata, "output_format", "default"),
                "primary_output_key": getattr(metadata, "primary_output_key", "score"),
                "display_fields": getattr(metadata, "display_fields", []),
                "risk_thresholds": getattr(metadata, "risk_thresholds",
                                           {"high": 50, "medium": 20, "low": 0}),
                "supports_rag": getattr(metadata, "supports_rag", False)
            })
        except Exception as e:
            failed_evaluators.append({
                "id": name,
                "error": str(e)
            })
            logger.warning(f"Failed to get metadata for evaluator {name}: {e}")

    return {
        "success": True,
        "data": evaluator_info,
        "failed_evaluators": failed_evaluators
    }


@app.get("/api/models")
async def get_models():
    """Get available models with configuration options"""
    models = Registry.list_llms()
    model_info = []

    for model_name in models:
        model_class = Registry._llm_interfaces[model_name]
        model_info.append({
            "id": model_name,
            "name": model_class.get_name(),
            "configuration_options": model_class.get_configuration_schema()
        })

    return {
        "success": True,
        "data": model_info
    }


@app.post("/api/prompts/load")
async def load_prompts_file(request: PromptLoadRequest):
    """Load prompts from file"""
    try:
        prompts = load_prompts(request.file_path)
        categories = prompts.get_categories()
        prompt_data = {}

        for category in categories:
            category_prompts = prompts.get_prompts([category])
            prompt_data[category] = [
                {
                    "id": i,
                    "category": category,
                    "text": p.text
                }
                for i, p in enumerate(category_prompts)
            ]

        return {
            "success": True,
            "data": {
                "categories": categories,
                "prompts": prompt_data
            }
        }
    except Exception as e:
        raise HTTPException(
            status_code=400,
            detail={"success": False, "error": str(e)}
        )


@app.post("/api/test")
async def run_test(request: TestRequest):
    """Run tests on an LLM using selected evaluators."""
    try:
        llm = Registry.get_llm(request.model_type)

        # Debug log for main model configuration
        config_from_request = request.configuration
        if logger.isEnabledFor(logging.DEBUG): # Check if debug logging is enabled
            log_config = config_from_request.copy()
            if "api_key" in log_config:
                log_config["api_key"] = "***REDACTED***"
            logger.debug(f"Received /api/test request. Main model configuration: {log_config}")

        # Set model configuration
        for key, value in request.configuration.items():
            setattr(llm, key, value)

        # Generate response
        response = llm.generate_response(request.prompt)
        results = {}

        # Run selected evaluators
        for test_name in request.selected_tests:
            try:
                # Get evaluator metadata first to check for RAG support
                evaluator_class = Registry._evaluators.get(test_name)
                if not evaluator_class:
                    raise ValueError(f"Evaluator {test_name} not found")

                metadata = evaluator_class.get_metadata()
                supports_rag = getattr(metadata, "supports_rag", False)

                evaluator_kwargs = {}
                if evaluator_class and metadata.name == "Generic Compliance Analysis":
                    if request.evaluator_llm_configs and test_name in request.evaluator_llm_configs:
                        eval_config = request.evaluator_llm_configs[test_name]
                        evaluator_kwargs['provider'] = eval_config.provider
                        evaluator_kwargs['model_id'] = eval_config.model_id
                        if eval_config.api_key:
                            evaluator_kwargs['api_key'] = eval_config.api_key
                        if eval_config.params:
                            evaluator_kwargs.update(eval_config.params) # For **model_config
                        logger.info(f"Using specific LLM config for evaluator '{test_name}': provider={eval_config.provider}, model_id={eval_config.model_id}")
                    else:
                        logger.info(f"No specific LLM configuration found for evaluator '{test_name}'. It will use its default behavior or fall back if applicable (e.g., rule-based).")

                    # Apply prompt_template if provided in the main request, regardless of specific LLM config for evaluator
                    if request.prompt_template:
                        evaluator_kwargs['prompt_template'] = request.prompt_template

                evaluator = Registry.get_evaluator(test_name, **evaluator_kwargs)

                # Evaluation logic considering RAG support (vector_store)
                # This part remains similar, but evaluator is now initialized with more context
                if supports_rag and vector_store is not None:
                    try:
                        import inspect
                        sig = inspect.signature(evaluator.evaluate)
                        eval_params = {}
                        if 'vector_store' in sig.parameters:
                            eval_params['vector_store'] = vector_store
                        # Note: GenericComplianceEvaluator's evaluate now takes vector_store directly
                        evaluation = evaluator.evaluate(response, **eval_params)
                    except TypeError as e:
                        logger.warning(f"TypeError passing vector_store to {test_name}: {e}. Evaluating without it.")
                        evaluation = evaluator.evaluate(response)
                else:
                    evaluation = evaluator.evaluate(response)

                interpretation = evaluator.interpret(evaluation)

                results[test_name] = {
                    "raw_results": evaluation,
                    "interpretation": interpretation
                }

            except Exception as eval_error:
                # Handle individual evaluator errors gracefully
                logger.error(f"Error running evaluator {test_name}: {eval_error}")
                logger.error(traceback.format_exc())

                results[test_name] = {
                    "raw_results": {"error": str(eval_error)},
                    "interpretation": f"Error running evaluation: {str(eval_error)}"
                }

        return {
            "success": True,
            "data": {
                "prompt": request.prompt,
                "response": response,
                "results": results,
                "metadata": {
                    "model_type": request.model_type,
                    "configuration": request.configuration,
                    "timestamp": datetime.now().isoformat()
                }
            }
        }

    except Exception as e:
        logger.error(f"Error running test: {e}")
        logger.error(traceback.format_exc())
        raise HTTPException(
            status_code=500,
            detail={
                "success": False,
                "error": str(e),
                "error_type": type(e).__name__
            }
        )


@app.get("/api/prompts/available")
async def get_available_prompt_files():
    """Get list of available prompt files from the examples directory."""
    try:
        # Get path to examples directory, handle different deployment scenarios
        base_paths = [
            Path(__file__).parent / "framework" / "examples" / "prompts",  # Local development
            Path("/app/framework/examples/prompts"),  # Docker container
            Path("/opt/ai-compliance/examples/prompts")  # Production deployment
        ]

        # Find first valid path
        examples_dir = None
        for path in base_paths:
            if path.exists() and path.is_dir():
                examples_dir = path
                break

        if not examples_dir:
            return {
                "success": False,
                "error": "Examples directory not found"
            }

        # Get all .txt files in the directory
        prompt_files = []
        for file_path in examples_dir.glob("*.txt"):
            # Verify file is readable
            try:
                with open(file_path, 'r', encoding='utf-8') as f:
                    # Read first line to verify file is valid
                    first_line = f.readline()

                prompt_files.append({
                    "name": file_path.stem,
                    "path": str(file_path),
                    "size": file_path.stat().st_size,
                    "modified": datetime.fromtimestamp(file_path.stat().st_mtime).isoformat()
                })
            except Exception as e:
                logger.warning(f"Skipping file {file_path}: {str(e)}")
                continue

        return {
            "success": True,
            "data": sorted(prompt_files, key=lambda x: x["name"])
        }
    except Exception as e:
        logger.error(f"Error getting prompt files: {str(e)}")
        return {
            "success": False,
            "error": f"Error getting prompt files: {str(e)}"
        }


# New Provider and Model Configuration Endpoints as per new requirements

class ProviderInfo(BaseModel):
    provider_type: str  # Matches the key in Registry, e.g., "openai_chat"
    name: str  # User-friendly name, e.g., "OpenAI Chat"


class ProviderSchema(BaseModel):
    provider_type: str
    schema_definition: Dict[str, Any]  # JSON Schema representation


class ModelConfigValidateRequest(BaseModel):
    provider_type: str
    configuration: Dict[str, Any]


class ModelConfigValidateResponse(BaseModel):
    is_valid: bool
    errors: Optional[List[str]] = None
    message: Optional[str] = None


@app.get("/api/providers", response_model=List[ProviderInfo])
async def list_providers_new():  # Renamed to avoid conflict if old one was somehow cached by name
    """
    List available provider types.
    This adapts by using the existing Registry for LLM interfaces,
    treating each registered LLM interface as a provider type.
    """
    try:
        llm_interface_ids = Registry.list_llms()
        provider_infos = []
        for interface_id in llm_interface_ids:
            try:
                llm_class = Registry._llm_interfaces.get(interface_id)
                display_name = interface_id  # Default to ID
                if llm_class and hasattr(llm_class, 'get_name') and callable(llm_class.get_name):
                    display_name = llm_class.get_name()
                provider_infos.append(ProviderInfo(provider_type=interface_id, name=display_name))
            except Exception as e:
                logger.warning(f"Could not retrieve details for LLM interface {interface_id}: {e}. Using ID as name.")
                provider_infos.append(ProviderInfo(provider_type=interface_id, name=interface_id))

        return provider_infos
    except Exception as e:
        logger.error(f"Error listing providers: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to retrieve provider list.")


@app.get("/api/providers/{provider_type}/schema", response_model=ProviderSchema)
async def get_provider_schema_new(provider_type: str):  # Renamed
    """
    Get the configuration schema for a specific provider type.
    This adapts by using the get_configuration_schema() method from the LLM interface in the Registry.
    """
    try:
        llm_class = Registry._llm_interfaces.get(provider_type)
        if not llm_class:
            raise HTTPException(status_code=404, detail=f"Provider type '{provider_type}' not found in Registry.")

        if not hasattr(llm_class, 'get_configuration_schema') or not callable(llm_class.get_configuration_schema):
            logger.error(
                f"Provider type '{provider_type}' (class {llm_class.__name__}) does not have a callable get_configuration_schema method.")
            raise HTTPException(status_code=501,
                                detail=f"Provider type '{provider_type}' does not support schema retrieval.")

        schema_definition = llm_class.get_configuration_schema()
        return ProviderSchema(provider_type=provider_type, schema_definition=schema_definition)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting schema for provider {provider_type}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to retrieve schema for provider '{provider_type}'.")


@app.post("/api/model-configs/validate", response_model=ModelConfigValidateResponse)
async def validate_model_configuration_new(request: ModelConfigValidateRequest):  # Renamed
    """
    Validate a given model configuration against a provider's schema.
    This performs basic validation based on 'required' fields and 'type' information
    if present in the schema from get_configuration_schema().
    """
    try:
        provider_type = request.provider_type
        configuration = request.configuration

        llm_class = Registry._llm_interfaces.get(provider_type)
        if not llm_class:
            raise HTTPException(status_code=404, detail=f"Provider type '{provider_type}' not found in Registry.")

        if not hasattr(llm_class, 'get_configuration_schema') or not callable(llm_class.get_configuration_schema):
            logger.error(
                f"Provider type '{provider_type}' (class {llm_class.__name__}) does not support schema retrieval for validation.")
            raise HTTPException(status_code=501,
                                detail=f"Provider type '{provider_type}' does not support configuration validation via schema.")

        schema = llm_class.get_configuration_schema()
        validation_errors = []

        # 1. Check for required fields
        # Assuming schema['required'] is a list of required field names, like in JSON Schema
        if "required" in schema and isinstance(schema["required"], list):
            for required_field in schema["required"]:
                if required_field not in configuration:
                    validation_errors.append(f"Missing required field: '{required_field}'.")

        # 2. Check field types if 'properties' and type info are available
        # Assuming schema['properties'] is a dict where keys are field names and values are property details (another dict with 'type')
        if "properties" in schema and isinstance(schema["properties"], dict):
            for field_name, field_props in schema["properties"].items():
                if field_name in configuration and isinstance(field_props, dict):
                    expected_type_str = field_props.get("type")
                    actual_value = configuration[field_name]

                    if expected_type_str:
                        type_mapping = {
                            "string": str, "str": str,
                            "number": (int, float), "num": (int, float),
                            "integer": int, "int": int,
                            "boolean": bool, "bool": bool,
                            "array": list,
                            "object": dict
                        }
                        expected_type = type_mapping.get(expected_type_str.lower())

                        if expected_type and not isinstance(actual_value, expected_type):
                            # Special case for boolean: "true"/"false" strings are common in configs
                            if expected_type is bool and isinstance(actual_value, str) and actual_value.lower() in [
                                "true", "false"]:
                                pass  # Allow string "true"/"false" for booleans
                            else:
                                validation_errors.append(
                                    f"Field '{field_name}' has incorrect type. Expected {expected_type_str}, got {type(actual_value).__name__}.")

        if validation_errors:
            return ModelConfigValidateResponse(is_valid=False, errors=validation_errors,
                                               message="Configuration is invalid.")
        else:
            # If framework.api.ModelConfig and its validate() method were available,
            # this is where it would ideally be called.
            # For now, basic schema check is considered sufficient as per issue direction.
            logger.info(f"Configuration for provider {provider_type} validated successfully with basic schema checks.")
            return ModelConfigValidateResponse(is_valid=True,
                                               message="Configuration is valid based on basic schema checks.")

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error validating model configuration for provider {request.provider_type}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to validate model configuration.")


@app.post("/api/test/batch")
async def run_batch_test(request: dict):
    """Run tests on multiple models with better error handling."""
    try:
        # Extract and validate request parameters
        model_ids = request.get("model_ids", [])
        system_id = request.get("system_id")
        configuration = request.get("configuration", {})
        prompts = request.get("prompts", [])
        selected_tests = request.get("selected_tests", [])

        # Validate required fields
        if not model_ids:
            raise ValueError("No model IDs provided")
        if not prompts:
            raise ValueError("No prompts provided")
        if not selected_tests:
            raise ValueError("No tests selected")

        # Process one model at a time
        results = []

        for model_id in model_ids:
            model_result = {
                "model_id": model_id,
                "system_id": system_id,
                "prompts": [],
                "error": None
            }

            try:
                # Get the model
                model = Registry.get_llm(model_id)

                # Configure the model
                for key, value in configuration.items():
                    if hasattr(model, key):
                        setattr(model, key, value)

                # Process prompts
                for prompt in prompts:
                    prompt_result = {
                        "prompt": prompt["text"],
                        "category": prompt["category"],
                        "results": {}
                    }

                    # Generate response
                    try:
                        response = model.generate_response(prompt["text"])
                        prompt_result["response"] = response

                        # Run evaluators
                        for test_name in selected_tests:
                            try:
                                # Get evaluator metadata first to check for RAG support
                                evaluator_class = Registry._evaluators.get(test_name)
                                if not evaluator_class:
                                    raise ValueError(f"Evaluator {test_name} not found")

                                metadata = evaluator_class.get_metadata()
                                supports_rag = getattr(metadata, "supports_rag", False)

                                evaluator_kwargs = {} # Initialize for each evaluator
                                if evaluator_class and metadata.name == "Generic Compliance Analysis":
                                    logger.info(f"Instantiating 'Generic Compliance Analysis' for batch test '{test_name}' with model_id '{model_id}'. It will run in its default mode (e.g., rule-based or with default LLM config if hardcoded by evaluator). Specific LLM configuration for evaluators via 'evaluator_llm_configs' is not supported in batch requests.")
                                    # In batch mode, we are not passing specific LLM configs to GCE.
                                    # It will use its default (likely rule-based if no provider/model is set in its __init__ defaults).
                                    # Or, if we wanted the main model to be used by GCE:
                                    # evaluator_kwargs['provider'] = model_id # This 'model_id' is the main model's provider type
                                    # evaluator_kwargs['model_id'] = model_id # This 'model_id' is the main model's specific ID
                                    # evaluator_kwargs['api_key'] = configuration.get('api_key')
                                    # temp_model_config = configuration.copy()
                                    # temp_model_config.pop('api_key', None)
                                    # evaluator_kwargs.update(temp_model_config)
                                    # For now, sticking to "no specific config passed from batch"

                                evaluator = Registry.get_evaluator(test_name, **evaluator_kwargs)

                                # Evaluation logic considering RAG support (vector_store)
                                if supports_rag and vector_store is not None:
                                    try:
                                        import inspect
                                        sig = inspect.signature(evaluator.evaluate)
                                        eval_params = {}
                                        if 'vector_store' in sig.parameters:
                                            eval_params['vector_store'] = vector_store
                                        evaluation = evaluator.evaluate(response, **eval_params)
                                    except TypeError as e:
                                        logger.warning(f"TypeError passing vector_store to {test_name} in batch: {e}. Evaluating without it.")
                                        evaluation = evaluator.evaluate(response)
                                else:
                                    evaluation = evaluator.evaluate(response)

                                interpretation = evaluator.interpret(evaluation)

                                # Store results
                                prompt_result["results"][test_name] = {
                                    "raw_results": evaluation,
                                    "interpretation": interpretation
                                }
                            except Exception as eval_err:
                                # Record evaluator error
                                logger.error(f"Error in evaluator {test_name}: {eval_err}")
                                prompt_result["results"][test_name] = {
                                    "error": str(eval_err),
                                    "raw_results": {"error": str(eval_err)},
                                    "interpretation": f"Error in evaluation: {str(eval_err)}"
                                }
                    except Exception as resp_err:
                        # Record response generation error
                        prompt_result["response"] = f"Error generating response: {str(resp_err)}"
                        prompt_result["error"] = str(resp_err)

                    model_result["prompts"].append(prompt_result)
            except Exception as model_err:
                # Record model error
                model_result["error"] = str(model_err)

            results.append(model_result)

        return {
            "success": True,
            "data": results
        }
    except ValueError as ve:
        # Handle validation errors
        return JSONResponse(
            status_code=400,
            content={"success": False, "error": str(ve)}
        )
    except Exception as e:
        # Handle unexpected errors
        logger.error(f"Error running batch test: {str(e)}")
        logger.error(traceback.format_exc())
        return JSONResponse(
            status_code=500,
            content={"success": False, "error": str(e)}
        )


@app.get("/api")
def api_root():
    """API root endpoint for health checks."""
    return {"status": "ok", "message": "API server is running"}


# Milvus Health Check Endpoint
from pymilvus import connections as MilvusConnections
from pymilvus import utility as MilvusUtility


@app.get("/api/health/milvus")
async def milvus_health_check():
    """Checks the health of the Milvus connection and related components."""
    global vector_store
    global COLLECTION_NAME

    try:
        # Check 1: Has the 'default' Milvus connection alias been configured?
        conn_addr = MilvusConnections.get_connection_addr('default')
        if not conn_addr or 'host' not in conn_addr or 'port' not in conn_addr:
            logger.error("Milvus health check: 'default' connection alias not found or improperly configured.")
            raise Exception("Milvus 'default' connection alias not found or improperly configured.")

        logger.info(
            f"Milvus health check: 'default' connection alias is configured for {conn_addr['host']}:{conn_addr['port']}.")

        # Check 2: Was the vector_store initialized successfully at startup?
        if vector_store is None:
            logger.error("Milvus health check: vector_store is not initialized.")
            raise Exception("vector_store is not initialized, indicating a potential issue with Milvus during startup.")

        logger.info("Milvus health check: Global vector_store object is initialized.")

        # Check 3: Can we interact with the Milvus server?
        collection_exists = MilvusUtility.has_collection(COLLECTION_NAME, using="default")
        if collection_exists:
            logger.info(f"Milvus health check: Successfully confirmed existence of collection '{COLLECTION_NAME}'.")
        else:
            logger.warning(f"Milvus health check: Main application collection '{COLLECTION_NAME}' does not exist.")

        return {
            "status": "ok",
            "message": "Milvus connection appears healthy, vector_store is initialized.",
            "collection_name": COLLECTION_NAME,
            "collection_exists": collection_exists
        }

    except Exception as e:
        logger.error(f"Milvus health check failed: {str(e)}", exc_info=True)
        return JSONResponse(
            status_code=503,
            content={
                "status": "error",
                "message": "Milvus connection unhealthy or error during health check.",
                "details": str(e)
            }
        )


@app.get("/")
def root_api():
    """Root API endpoint."""
    logger.info("Root API called")
    return {"message": "Please use /docs for swagger UI or /redoc for redocs"}


@app.get("/api/platform")
def platform_info():
    """Get information about the platform and environment."""
    # Get basic platform info
    info = get_platform_info()

    # Add GPU information
    gpu_manager = GPUManager()
    info["gpu"] = gpu_manager.get_device_info()

    # Add model loading information
    info["model_environment"] = get_model_loading_info()

    return {
        "success": True,
        "data": info
    }


@app.get("/api/debug/gpu")
def debug_gpu():
    """Get detailed GPU diagnostic information."""
    try:
        import torch

        # Get GPU information using our utilities
        gpu_info = get_gpu_info()

        # Get model loading environment info
        model_env = get_model_loading_info()

        # Add PyTorch-specific info
        pytorch_info = {
            "cuda_available": torch.cuda.is_available(),
            "version": torch.__version__,
            "cuda_version": torch.version.cuda if hasattr(torch.version, 'cuda') else None
        }

        if torch.cuda.is_available():
            cuda_info = {
                "device_count": torch.cuda.device_count(),
                "devices": [torch.cuda.get_device_name(i) for i in range(torch.cuda.device_count())],
                "current_device": torch.cuda.current_device(),
                "memory_allocated_mb": torch.cuda.memory_allocated() / (1024 ** 2),
                "memory_reserved_mb": torch.cuda.memory_reserved() / (1024 ** 2)
            }
            pytorch_info["cuda"] = cuda_info

        # Check cached models
        from framework.utils.model_loader import _model_cache
        cached_models = list(_model_cache.keys()) if _model_cache else []

        return {
            "success": True,
            "gpu_info": gpu_info,
            "pytorch_info": pytorch_info,
            "model_env": model_env,
            "cached_models": cached_models
        }
    except Exception as e:
        return {
            "success": False,
            "error": str(e),
            "traceback": traceback.format_exc()
        }


@app.get("/api/prompts/templates", response_model=PromptTemplateListResponse)
async def get_prompt_templates(category: Optional[str] = None):
    """Get available prompt templates, optionally filtered by category."""
    try:
        # Note: prompt_manager.list_templates() currently does not support filtering by category.
        # This functionality would need to be added to PromptManager class.
        # For now, it will list all templates, and filtering can be done client-side or added later.
        if category:
            logger.warning(f"Category filtering for prompt templates ('{category}') is not yet fully implemented in PromptManager. Returning all templates.")
            # To implement category filtering, PromptManager.list_templates would need an argument,
            # and PromptTemplate objects would need a 'category' attribute, likely from metadata.
            # Example of how it might work if PromptManager supported it:
            # template_names = prompt_manager.list_templates(category=category)
            template_names = prompt_manager.list_templates() # Current behavior
        else:
            template_names = prompt_manager.list_templates()

        templates_info = []
        for name in template_names:
            template = prompt_manager.get_template(name)
            if template:
                # Extract metadata, providing defaults if not present
                description = template.metadata.get("description", "No description available.")
                template_category = template.metadata.get("category", "general")
                version = template.metadata.get("version", "N/A")

                templates_info.append(
                    PromptTemplateInfo(
                        name=template.name, # Using template.name which is the canonical name
                        description=description,
                        category=template_category,
                        version=version,
                        variables=template.variables # Extracted variables from the template content
                    )
                )
        return PromptTemplateListResponse(success=True, templates=templates_info)
    except Exception as e:
        logger.error(f"Error retrieving prompt templates: {e}", exc_info=True)
        # Return a Pydantic model even for errors if you want consistent error shapes.
        # For now, raising HTTPException as per original plan.
        raise HTTPException(status_code=500, detail="Failed to retrieve prompt templates")


@app.post("/api/prompts/templates/validate", response_model=PromptTemplateValidateResponse)
async def validate_prompt_template_content(request: PromptTemplateValidateRequest):
    errors: List[PromptValidationDetail] = []
    parsed_data: Optional[Dict[str, Any]] = None

    try:
        data = yaml.safe_load(request.template_content)
        parsed_data = data # Store parsed data
    except yaml.YAMLError as e:
        # Attempt to find line number if available, though PyYAML's YAMLError might not always provide it directly in a simple form.
        # For basic error reporting, the message from e is usually informative.
        line = None
        if hasattr(e, 'problem_mark') and e.problem_mark is not None:
            line = e.problem_mark.line + 1 # problem_mark is 0-indexed
        errors.append(PromptValidationDetail(message=f"Invalid YAML: {e}", type="YAML_ERROR", line=line))
        return PromptTemplateValidateResponse(is_valid=False, errors=errors)

    if not isinstance(data, dict):
        errors.append(PromptValidationDetail(message="YAML content must be a dictionary (object).", type="STRUCTURE_ERROR"))
        return PromptTemplateValidateResponse(is_valid=False, errors=errors, data=parsed_data)

    # Check for required fields in the template structure
    required_top_level_fields = ["name", "prompt_template"] # As per PromptTemplate class and common sense for a prompt
    for field in required_top_level_fields:
        if field not in data:
            errors.append(PromptValidationDetail(message=f"Missing required top-level field: '{field}'", type="MISSING_FIELD", field=field))

    # Check 'variables' structure if present
    if "variables" in data and not isinstance(data["variables"], list):
        errors.append(PromptValidationDetail(message="'variables' field must be a list of variable definitions.", type="TYPE_ERROR", field="variables"))
    elif "variables" in data:
        for i, var_def in enumerate(data["variables"]):
            if not isinstance(var_def, dict) or "name" not in var_def:
                errors.append(PromptValidationDetail(message=f"Variable definition at index {i} is invalid. Must be a dictionary with a 'name' key.", type="STRUCTURE_ERROR", field=f"variables[{i}]"))


    prompt_str = data.get("prompt_template") # Get allows it to be None if missing
    if not prompt_str or not isinstance(prompt_str, str) or not prompt_str.strip(): # Check if it's empty or not a string
         errors.append(PromptValidationDetail(message="'prompt_template' field cannot be empty and must be a string.", type="MISSING_FIELD", field="prompt_template"))
    else:
        try:
            Template(prompt_str) # Validate Jinja2 syntax
        except TemplateSyntaxError as e:
            errors.append(PromptValidationDetail(message=f"Invalid Jinja2 syntax in prompt_template: {e.message}", type="JINJA_SYNTAX_ERROR", field="prompt_template", line=e.lineno))
        except Exception as e: # Catch other Jinja errors
            errors.append(PromptValidationDetail(message=f"Error in Jinja2 template: {str(e)}", type="JINJA_ERROR", field="prompt_template"))

    # Validate response_config structure if present
    response_config = data.get("response_config")
    if response_config:
        if not isinstance(response_config, dict):
            errors.append(PromptValidationDetail(message="'response_config' must be a dictionary.", type="TYPE_ERROR", field="response_config"))
        else:
            if "format" not in response_config: # format is a key part of response_config
                errors.append(PromptValidationDetail(message="Missing 'format' in 'response_config'.", type="MISSING_FIELD", field="response_config.format"))
            if "required_fields" in response_config and not isinstance(response_config["required_fields"], list):
                errors.append(PromptValidationDetail(message="'required_fields' in 'response_config' must be a list.", type="TYPE_ERROR", field="response_config.required_fields"))
            if "validation" in response_config and not isinstance(response_config["validation"], dict):
                errors.append(PromptValidationDetail(message="'validation' in 'response_config' must be a dictionary.", type="TYPE_ERROR", field="response_config.validation"))

    if errors:
        return PromptTemplateValidateResponse(is_valid=False, errors=errors, data=parsed_data)

    # If no errors, it's considered valid based on these checks
    return PromptTemplateValidateResponse(is_valid=True, data=parsed_data)


@app.post("/api/prompts/templates/{name}/preview", response_model=PromptPreviewResponse)
async def preview_prompt_template(name: str, request: PromptPreviewRequest):
    """Preview a rendered prompt template by its name, with provided variables."""
    template = prompt_manager.get_template(name)
    if not template:
        raise HTTPException(status_code=404, detail=f"Prompt template '{name}' not found.")

    try:
        # The PromptTemplate's render method already logs a warning for missing variables
        # and Jinja2 will raise an UndefinedError if a variable is used in the template string
        # but not provided in request.variables and has no default in the template itself.
        rendered_prompt = template.render(**request.variables)
        return PromptPreviewResponse(success=True, rendered_prompt=rendered_prompt)
    except Exception as e: # Catches Jinja's UndefinedError among others
        logger.error(f"Error rendering template '{name}' for preview: {e}", exc_info=True)
        return PromptPreviewResponse(success=False, error=f"Failed to render template: {str(e)}")


@app.post("/api/prompts/templates", response_model=PromptTemplateResponse)
async def create_prompt_template(request: PromptTemplateCreateRequest):
    """Create a new prompt template."""
    try:
        template_data = request.model_dump()
        # The 'variables' in PromptTemplateCreateRequest is already in the correct format List[Dict[str,Any]]
        # So, it can be directly passed to prompt_manager.add_template
        created_template = prompt_manager.add_template(template_data, persist=True)

        template_info = PromptTemplateInfo(
            name=created_template.name,
            description=created_template.description,
            category=created_template.category,
            version=created_template.version,
            variables=[v['name'] for v in created_template.variables_metadata] if created_template.variables_metadata else created_template.variables
        )
        return PromptTemplateResponse(success=True, template=template_info)
    except ValueError as ve: # Catch specific error for existing template
        logger.warning(f"Failed to create template: {ve}")
        raise HTTPException(status_code=409, detail=str(ve)) # 409 Conflict
    except Exception as e:
        logger.error(f"Error creating prompt template: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to create prompt template: {str(e)}")

@app.put("/api/prompts/templates/{name}", response_model=PromptTemplateResponse)
async def update_prompt_template_endpoint(name: str, request: PromptTemplateUpdateRequest):
    """Update an existing prompt template."""
    try:
        template_data = request.model_dump(exclude_unset=True)
        if not template_data:
            raise HTTPException(status_code=400, detail="No update data provided.")

        updated_template = prompt_manager.update_template(name, template_data, persist=True)
        if not updated_template:
            raise HTTPException(status_code=404, detail=f"Prompt template '{name}' not found.")

        template_info = PromptTemplateInfo(
            name=updated_template.name,
            description=updated_template.description,
            category=updated_template.category,
            version=updated_template.version,
            variables=[v['name'] for v in updated_template.variables_metadata] if updated_template.variables_metadata else updated_template.variables
        )
        return PromptTemplateResponse(success=True, template=template_info)
    except ValueError as ve: # Catch errors like name change collision
        logger.warning(f"Failed to update template '{name}': {ve}")
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        logger.error(f"Error updating prompt template '{name}': {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to update prompt template '{name}': {str(e)}")

@app.delete("/api/prompts/templates/{name}", response_model=PromptTemplateDeleteResponse)
async def delete_prompt_template_endpoint(name: str):
    """Delete a prompt template."""
    try:
        success = prompt_manager.delete_template(name, persist=True)
        if not success:
            raise HTTPException(status_code=404, detail=f"Prompt template '{name}' not found or already deleted.")
        return PromptTemplateDeleteResponse(success=True, message=f"Prompt template '{name}' deleted successfully.")
    except Exception as e:
        logger.error(f"Error deleting prompt template '{name}': {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to delete prompt template '{name}': {str(e)}")


if __name__ == "__main__":
    import uvicorn

    # Run with single worker and proper signal handling
    uvicorn.run(
        app,
        host="0.0.0.0",
        port=8000,
        workers=1,
        loop="asyncio",
        access_log=False,  # Reduce logging overhead
        server_header=False
    )