import json
import re
import sys

# Hardcoded extracted endpoints
EXTRACTED_ENDPOINTS_JSON = """
[
  {
    "method": "GET",
    "path": "/",
    "request_body_model": null,
    "response_model": null,
    "handler_function": "root_api"
  },
  {
    "method": "GET",
    "path": "/api",
    "request_body_model": null,
    "response_model": null,
    "handler_function": "api_root"
  },
  {
    "method": "GET",
    "path": "/api/debug/gpu",
    "request_body_model": null,
    "response_model": null,
    "handler_function": "debug_gpu"
  },
  {
    "method": "GET",
    "path": "/api/evaluators",
    "request_body_model": null,
    "response_model": null,
    "handler_function": "get_evaluators"
  },
  {
    "method": "GET",
    "path": "/api/health/milvus",
    "request_body_model": null,
    "response_model": null,
    "handler_function": "milvus_health_check"
  },
  {
    "method": "GET",
    "path": "/api/models",
    "request_body_model": null,
    "response_model": null,
    "handler_function": "get_models"
  },
  {
    "method": "GET",
    "path": "/api/platform",
    "request_body_model": null,
    "response_model": null,
    "handler_function": "platform_info"
  },
  {
    "method": "GET",
    "path": "/api/prompts/available",
    "request_body_model": null,
    "response_model": null,
    "handler_function": "get_available_prompt_files"
  },
  {
    "method": "POST",
    "path": "/api/prompts/load",
    "request_body_model": "PromptLoadRequest",
    "response_model": null,
    "handler_function": "load_prompts_file"
  },
  {
    "method": "GET",
    "path": "/api/rag/models",
    "request_body_model": null,
    "response_model": null,
    "handler_function": "get_rag_models"
  },
  {
    "method": "POST",
    "path": "/api/test",
    "request_body_model": "TestRequest",
    "response_model": null,
    "handler_function": "run_test"
  },
  {
    "method": "POST",
    "path": "/api/test/batch",
    "request_body_model": "dict",
    "response_model": null,
    "handler_function": "run_batch_test"
  },
  {
    "method": "OPTIONS",
    "path": "/rag/chatbot",
    "request_body_model": null,
    "response_model": null,
    "handler_function": "options_chatbot"
  },
  {
    "method": "POST",
    "path": "/rag/chatbot",
    "request_body_model": "RagQuery",
    "response_model": null,
    "handler_function": "chatbot"
  },
  {
    "method": "GET",
    "path": "/rag/status/{request_id}",
    "request_body_model": null,
    "response_model": null,
    "handler_function": "get_rag_status"
  },
  {
    "method": "POST",
    "path": "/rag/upload-pdf",
    "request_body_model": "UploadFile",
    "response_model": null,
    "handler_function": "upload_pdf"
  }
]
"""

def parse_markdown_endpoints(markdown_content):
    documented_endpoints = []
    # Regex to capture specific HTTP METHODs and /path from headers like '### METHOD /path' or '## METHOD /path'
    # METHOD must be one of the standard HTTP verbs.
    endpoint_regex = re.compile(
        r"^(?:##|###)\s+`?(GET|POST|PUT|DELETE|PATCH|OPTIONS|HEAD)`?\s+`?([/\w\-\{\}]+)(?:\s*\(.*?\))?`?$"
    )

    for line in markdown_content.splitlines():
        match = endpoint_regex.match(line)
        if match:
            method, path = match.groups()
            documented_endpoints.append({"method": method.strip(), "path": path.strip()})

    # Additional check for Table of Contents format: "- [METHOD /path]"
    # Path must start with a '/'
    toc_regex = re.compile(r"-\s+\[([A-Z]+)\s+(/[/\w\-\{\}]+)\]")
    for line in markdown_content.splitlines():
        match = toc_regex.search(line)
        if match:
            method, path = match.groups()
            if not any(e["method"] == method.strip() and e["path"] == path.strip() for e in documented_endpoints):
                 documented_endpoints.append({"method": method.strip(), "path": path.strip()})

    for ep in documented_endpoints:
        if ep["path"] != "/" and ep["path"].endswith("/"):
            ep["path"] = ep["path"][:-1]

    unique_documented_endpoints = []
    seen_tuples = set()
    for ep in documented_endpoints:
        ep_tuple = (ep["method"], ep["path"])
        if ep_tuple not in seen_tuples:
            unique_documented_endpoints.append(ep)
            seen_tuples.add(ep_tuple)

    return unique_documented_endpoints

def normalize_path_params(path):
    return re.sub(r"\{[a-zA-Z0-9_]+\}", "{param}", path)

def compare_endpoints(extracted_eps_json_str, markdown_content_str):
    extracted_endpoints = json.loads(extracted_eps_json_str)
    documented_endpoints_md = parse_markdown_endpoints(markdown_content_str)

    extracted_set = set()
    for ep in extracted_endpoints:
        normalized_path = normalize_path_params(ep["path"])
        if normalized_path != "/" and normalized_path.endswith("/"):
            normalized_path = normalized_path[:-1]
        extracted_set.add((ep["method"], normalized_path))

    documented_set = set()
    for ep in documented_endpoints_md:
        normalized_path = normalize_path_params(ep["path"])
        documented_set.add((ep["method"], normalized_path))

    in_code_not_in_docs = []
    for ep in extracted_endpoints:
        normalized_path = normalize_path_params(ep["path"])
        if normalized_path != "/" and normalized_path.endswith("/"):
            normalized_path = normalized_path[:-1]
        if (ep["method"], normalized_path) not in documented_set:
            in_code_not_in_docs.append(ep)

    in_docs_not_in_code = []
    for ep_doc in documented_endpoints_md:
        normalized_path_doc = normalize_path_params(ep_doc["path"])
        if (ep_doc["method"], normalized_path_doc) not in extracted_set:
            in_docs_not_in_code.append(ep_doc)

    summary = []
    summary.append("API Documentation Comparison Summary:")
    summary.append("=" * 30)

    if in_code_not_in_docs:
        summary.append("\nEndpoints in CODE but MISSING from Documentation:")
        for ep in in_code_not_in_docs:
            summary.append(f"  - {ep['method']} {ep['path']} (Handler: {ep['handler_function']})")
    else:
        summary.append("\nNo endpoints found in code that are missing from documentation.")

    if in_docs_not_in_code:
        summary.append("\nEndpoints in DOCUMENTATION but MISSING from Code (potentially outdated):")
        for ep in in_docs_not_in_code:
            summary.append(f"  - {ep['method']} {ep['path']}")
    else:
        summary.append("\nNo endpoints found in documentation that are missing from code.")

    return "\n".join(summary)


if __name__ == "__main__":
    markdown_file_path = "API_DOCUMENTATION.md"
    try:
        with open(markdown_file_path, "r", encoding="utf-8") as f:
            markdown_content = f.read()
    except FileNotFoundError:
        print(f"Error: Markdown documentation file not found at {markdown_file_path}")
        sys.exit(1)
    except Exception as e:
        print(f"Error reading markdown file: {e}")
        sys.exit(1)

    extracted_json_input = EXTRACTED_ENDPOINTS_JSON

    comparison_summary = compare_endpoints(extracted_json_input, markdown_content)
    print(comparison_summary)
