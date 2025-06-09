import ast
import json

def extract_api_endpoints(filepath):
    with open(filepath, "r", encoding="utf-8") as source:
        tree = ast.parse(source.read(), filename=filepath)

    endpoints = []
    app_variable_name = None
    router_variable_names = {}
    included_router_names = set()

    # print("--- First Pass: Finding App and Routers ---")
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and isinstance(node.value, ast.Call):
                    func_name_or_attr = None
                    if isinstance(node.value.func, ast.Name):
                        func_name_or_attr = node.value.func.id
                    elif isinstance(node.value.func, ast.Attribute):
                        func_name_or_attr = node.value.func.attr

                    if func_name_or_attr == 'FastAPI':
                        app_variable_name = target.id
                        # print(f"Found FastAPI app variable: {app_variable_name}")
                    elif func_name_or_attr == 'APIRouter':
                        prefix = ""
                        for kw in node.value.keywords:
                            if kw.arg == 'prefix':
                                if isinstance(kw.value, ast.Constant): prefix = kw.value.value
                                elif isinstance(kw.value, ast.Str): prefix = kw.value.s
                        router_variable_names[target.id] = prefix
                        # print(f"Found APIRouter variable: {target.id} with prefix: '{prefix}'")

        if app_variable_name and isinstance(node, ast.Call):
            if isinstance(node.func, ast.Attribute) and \
               isinstance(node.func.value, ast.Name) and \
               node.func.value.id == app_variable_name and \
               node.func.attr == 'include_router':
                if node.args and isinstance(node.args[0], ast.Name):
                    included_router_name = node.args[0].id
                    included_router_names.add(included_router_name)
                    # print(f"Found app.include_router({included_router_name})")

    # print("\n--- Second Pass: Finding Routes ---")
    all_functions_found_by_walk = []
    processed_function_names_with_decorators = set()

    # Use ast.FunctionDef for sync functions and ast.AsyncFunctionDef for async functions
    for node in ast.walk(tree):
        is_function_def = isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        if is_function_def:
            all_functions_found_by_walk.append(node.name)
            if node.decorator_list:
                processed_function_names_with_decorators.add(node.name)
                for decorator_node in node.decorator_list:
                    if isinstance(decorator_node, ast.Call) and isinstance(decorator_node.func, ast.Attribute):
                        obj_name = None
                        if isinstance(decorator_node.func.value, ast.Name):
                            obj_name = decorator_node.func.value.id
                        else:
                            continue # Skip complex decorator bases

                        http_method_attr = decorator_node.func.attr
                        http_method = http_method_attr.upper()

                        # print(f"Processing potential route: Function '{node.name}', Decorator '@{obj_name}.{http_method_attr}'")

                        if http_method not in ["GET", "POST", "PUT", "DELETE", "PATCH", "OPTIONS", "HEAD"]:
                            # print(f"  Skipping: Non-HTTP method decorator '@{obj_name}.{http_method_attr}' on function '{node.name}'.")
                            continue

                        path = None
                        response_model_name = None
                        request_body_model_name = None

                        is_app_route = (obj_name == app_variable_name)
                        is_router_route = (obj_name in router_variable_names)

                        if not (is_app_route or is_router_route):
                            # print(f"  Skipping: Decorator on unknown object '{obj_name}' for function '{node.name}'. App is '{app_variable_name}', known routers: {list(router_variable_names.keys())}")
                            continue

                        if is_router_route and obj_name not in included_router_names:
                            # print(f"  Skipping: Decorator on router '{obj_name}' for function '{node.name}' because it's NOT explicitly included. Included: {list(included_router_names)}")
                            continue

                        if decorator_node.args:
                            if isinstance(decorator_node.args[0], ast.Constant): path = decorator_node.args[0].value
                            elif isinstance(decorator_node.args[0], ast.Str): path = decorator_node.args[0].s
                            else: continue # Path not a simple string
                        else:
                            continue # No args for decorator, no path

                        if path is None: continue

                        current_router_prefix = router_variable_names.get(obj_name, "") if is_router_route else ""
                        if current_router_prefix:
                            if not path.startswith("/"): path = "/" + path
                            path = current_router_prefix + path
                        elif not path.startswith("/"): path = "/" + path

                        for keyword in decorator_node.keywords:
                            if keyword.arg == 'response_model':
                                if isinstance(keyword.value, ast.Name): response_model_name = keyword.value.id
                                elif isinstance(keyword.value, ast.Subscript):
                                    value_name = keyword.value.value.id if isinstance(keyword.value.value, ast.Name) else 'Unknown'
                                    slice_name = None
                                    if isinstance(keyword.value.slice, ast.Name): slice_name = keyword.value.slice.id
                                    elif isinstance(keyword.value.slice, ast.Constant): slice_name = str(keyword.value.slice.value)
                                    elif hasattr(keyword.value.slice, 'value') and isinstance(keyword.value.slice.value, ast.Name): slice_name = keyword.value.slice.value.id
                                    elif hasattr(keyword.value.slice, 'value') and isinstance(keyword.value.slice.value, ast.Constant): slice_name = str(keyword.value.slice.value.value)
                                    if slice_name: response_model_name = f"{value_name}[{slice_name}]"
                                    else: response_model_name = f"{value_name}[UnknownSlice]"

                        for arg_node in node.args.args:
                            if arg_node.annotation:
                                param_name = arg_node.arg
                                annotation_node = arg_node.annotation
                                model_name_candidate = None
                                if isinstance(annotation_node, ast.Name): model_name_candidate = annotation_node.id
                                elif isinstance(annotation_node, ast.Subscript):
                                    if hasattr(annotation_node, 'slice'):
                                        slice_val = annotation_node.slice
                                        if isinstance(slice_val, ast.Name): model_name_candidate = slice_val.id
                                        elif isinstance(slice_val, ast.Index) and isinstance(slice_val.value, ast.Name): model_name_candidate = slice_val.value.id
                                        elif isinstance(slice_val, ast.Tuple):
                                            if slice_val.elts and isinstance(slice_val.elts[0], ast.Name): model_name_candidate = slice_val.elts[0].id
                                if model_name_candidate:
                                    is_path_param = f"{{{param_name}}}" in path
                                    # Consider a parameter as request body if method is POST/PUT/PATCH and it's not a path parameter
                                    if http_method in ["POST", "PUT", "PATCH"] and not is_path_param:
                                        request_body_model_name = model_name_candidate; break
                                    # Also consider if parameter name suggests it's a body, regardless of http_method (FastAPI can use Pydantic models in GET queries)
                                    # However, the task asks for "request body models", typically for POST/PUT/PATCH.
                                    # For now, stick to POST/PUT/PATCH for request_body_model.
                                    # elif param_name in ["query", "item", "data", "payload", "body", "request"] and not is_path_param:
                                    #    request_body_model_name = model_name_candidate; break

                        # print(f"  SUCCESS: Adding endpoint: Method: {http_method}, Path: {path}, ReqBody: {request_body_model_name}, RespModel: {response_model_name}, Handler: {node.name}")
                        endpoints.append({
                            "method": http_method,
                            "path": path,
                            "request_body_model": request_body_model_name,
                            "response_model": response_model_name,
                            "handler_function": node.name
                        })

    # print(f"\n--- All FunctionDefs (sync/async) found by ast.walk: {len(all_functions_found_by_walk)}. Names: {all_functions_found_by_walk} ---")
    # print(f"--- FunctionDefs (sync/async) with decorators found: {len(processed_function_names_with_decorators)}. Names: {list(processed_function_names_with_decorators)} ---")
    # print(f"\n--- Found {len(endpoints)} endpoints in total via decorator processing. ---")
    return endpoints

if __name__ == "__main__":
    api_file = "api_server.py"
    extracted_endpoints = extract_api_endpoints(api_file)
    sorted_endpoints = sorted(extracted_endpoints, key=lambda x: (x["path"], x["method"]))
    print(json.dumps(sorted_endpoints, indent=2))
