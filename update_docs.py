import re

def remove_toc_entry(content_lines, toc_entry_to_remove_exact):
    """Removes a TOC entry exactly matching the given string."""
    new_lines = []
    found = False
    for line in content_lines:
        if line.strip() == toc_entry_to_remove_exact.strip():
            found = True
            continue
        new_lines.append(line)
    if not found:
        print(f"Warning: Exact TOC entry '{toc_entry_to_remove_exact}' not found for removal.")
    return new_lines

def remove_endpoint_section(content_lines, section_header_start):
    """Removes a markdown section starting with a specific header (### or ##)."""
    new_lines = []
    in_section_to_remove = False
    found_section = False
    for line in content_lines:
        if line.strip().startswith(section_header_start): # Match if the line *starts with* the header
            in_section_to_remove = True
            found_section = True
            continue
        elif in_section_to_remove and (line.strip().startswith("### ") or line.strip().startswith("## ")):
            in_section_to_remove = False
            new_lines.append(line)
        elif in_section_to_remove:
            continue
        else:
            new_lines.append(line)
    if not found_section:
        print(f"Warning: Section for '{section_header_start}' not found for removal.")
    return new_lines


# Define endpoints to manage
# For TOC removal, we'll use more exact strings based on observed markdown
outdated_endpoints_definitions = [
    {"method": "GET", "path": "/milvus/documents/{doc_id}", "toc_entry": "- [GET /milvus/documents/{doc_id}](#get-milvusdocumentsdoc_id)"},
    {"method": "DELETE", "path": "/milvus/documents/{doc_id}", "toc_entry": "- [DELETE /milvus/documents/{doc_id}](#delete-milvusdocumentsdoc_id)"},
    {"method": "GET", "path": "/milvus/collections", "toc_entry": "- [GET /milvus/collections](#get-milvuscollections)"},
    {"method": "GET", "path": "/milvus/collections/{collection_name}/stats", "toc_entry": "- [GET /milvus/collections/{collection_name}/stats](#get-milvuscollectionscollection_namestats)"},
    {"method": "GET", "path": "/milvus/collections/{collection_name}/documents", "toc_entry": "- [GET /milvus/collections/{collection_name}/documents](#get-milvuscollectionscollection_namedocuments)"},

    {"method": "GET", "path": "/api/providers", "toc_entry": "- [GET /api/providers](#get-apiproviders)"},
    {"method": "GET", "path": "/api/providers/{provider_type}/schema", "toc_entry": "- [GET /api/providers/{provider_type}/schema](#get-apiprovidersprovider_typeschema)"},
    {"method": "POST", "path": "/api/model-configs/validate", "toc_entry": "- [POST /api/model-configs/validate](#post-apimodel-configsvalidate)"},
]

new_endpoint_toc_entry_str = "  - [OPTIONS /rag/chatbot](#options-ragchatbot)"
post_chatbot_toc_entry_search_str = "- [POST /rag/chatbot]"

new_endpoint_section_content_str = """
### OPTIONS /rag/chatbot
Handles OPTIONS requests for CORS preflight for the RAG chatbot endpoint. This is typically used by browsers to verify CORS policy before sending a POST request.
**Response Body:**
- Empty response with appropriate CORS headers.
"""
post_chatbot_section_header_str = "### POST /rag/chatbot"


def update_markdown_file(filepath):
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            content_lines = f.read().splitlines()
    except FileNotFoundError:
        print(f"Error: File not found at {filepath}")
        return

    # 1. Remove outdated endpoints (TOC and Sections)
    for ep_def in outdated_endpoints_definitions:
        content_lines = remove_toc_entry(content_lines, ep_def["toc_entry"])
        section_header = f"### {ep_def['method']} {ep_def['path']}"
        content_lines = remove_endpoint_section(content_lines, section_header)

    # 2. Specifically check and remove Milvus parent section if it's now empty
    milvus_parent_toc_entry = "- [Milvus Operations Endpoints](#milvus-operations-endpoints)"
    milvus_parent_section_header = "## Milvus Operations Endpoints"

    # Check if any Milvus sub-TOC entries are left
    milvus_sub_toc_exists = any(line.strip().startswith("  - [") and "/milvus/" in line for line in content_lines)

    if not milvus_sub_toc_exists:
        content_lines = remove_toc_entry(content_lines, milvus_parent_toc_entry)
        # Check if the Milvus body section is now effectively empty (only header, no '###' children)
        idx_milvus_parent_header = -1
        for i, line in enumerate(content_lines):
            if line.strip() == milvus_parent_section_header:
                idx_milvus_parent_header = i
                break

        if idx_milvus_parent_header != -1:
            is_empty_below_header = True
            # Look from header down to next '##' or end of file
            for i in range(idx_milvus_parent_header + 1, len(content_lines)):
                line_strip = content_lines[i].strip()
                if line_strip.startswith("## "): # Reached next major section
                    break
                if line_strip.startswith("### "): # Found a sub-section, so not empty
                    is_empty_below_header = False
                    break
                # Consider non-empty lines other than known formatting as content
                # For now, only '###' indicates content for this check.

            if is_empty_below_header:
                content_lines = remove_endpoint_section(content_lines, milvus_parent_section_header)

    # 3. Add new OPTIONS endpoint
    # Add TOC entry for OPTIONS /rag/chatbot
    new_toc_lines = []
    options_toc_inserted = False
    for line in content_lines:
        # Insert before the POST /rag/chatbot TOC entry
        if line.strip().startswith(post_chatbot_toc_entry_search_str) and not options_toc_inserted:
            new_toc_lines.append(new_endpoint_toc_entry_str)
            options_toc_inserted = True
        new_toc_lines.append(line)

    if not options_toc_inserted: # Fallback if POST entry wasn't found (e.g. RAG section is empty)
        # Try to find the main RAG TOC entry and insert after it
        fallback_toc_lines = []
        main_rag_toc_entry = "- [RAG Endpoints](#rag-endpoints)"
        for line in new_toc_lines: # Use new_toc_lines which might already have some changes
            fallback_toc_lines.append(line)
            if line.strip() == main_rag_toc_entry and not options_toc_inserted:
                 fallback_toc_lines.append(new_endpoint_toc_entry_str)
                 options_toc_inserted = True
        if options_toc_inserted:
            content_lines = fallback_toc_lines
        else:
            print(f"Warning: Could not find anchor for new TOC entry '{new_endpoint_toc_entry_str}'. It may be missing.")
    else:
        content_lines = new_toc_lines

    # Add section body for OPTIONS /rag/chatbot
    new_body_lines = []
    options_section_inserted = False
    for line in content_lines:
        # Insert before the POST /rag/chatbot section body
        if line.strip().startswith(post_chatbot_section_header_str) and not options_section_inserted:
            new_body_lines.append(new_endpoint_section_content_str.strip())
            new_body_lines.append("\n")
            options_section_inserted = True
        new_body_lines.append(line)

    if not options_section_inserted: # Fallback if POST section wasn't found
        # Try to find the main "## RAG Endpoints" header and insert at the start of that section
        fallback_body_lines = []
        main_rag_body_header = "## RAG Endpoints"
        idx_main_rag_header = -1
        for i, line in enumerate(new_body_lines): # Use new_body_lines
            if line.strip() == main_rag_body_header:
                idx_main_rag_header = i
                break

        if idx_main_rag_header != -1 and not options_section_inserted:
            # Insert after the "## RAG Endpoints" header line
            insert_at = idx_main_rag_header + 1
            prefix_lines = new_body_lines[:insert_at]
            suffix_lines = new_body_lines[insert_at:]
            content_lines = prefix_lines + [new_endpoint_section_content_str.strip(), "\n"] + suffix_lines
            options_section_inserted = True
        else:
            print(f"Warning: Could not find anchor for new section body for OPTIONS /rag/chatbot. It may be misplaced or missing.")
            if not options_section_inserted: # Append to very end if all else fails
                 content_lines = new_body_lines + ["\n", new_endpoint_section_content_str.strip()]
    else:
        content_lines = new_body_lines

    updated_content = "\n".join(content_lines)

    try:
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(updated_content)
        print(f"Successfully updated {filepath}")
    except Exception as e:
        print(f"Error writing updated file: {e}")

if __name__ == "__main__":
    update_markdown_file("API_DOCUMENTATION.md")
