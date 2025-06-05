import os
import logging
from typing import Dict, Any, List, Optional
import yaml
import jinja2
from pathlib import Path
import re

# Configure logging
logger = logging.getLogger(__name__)


class PromptTemplate:
    """
    A class to represent and render a Jinja2 prompt template.
    """

    def __init__(self, name: str, template_str: str, metadata: Optional[Dict[str, Any]] = None, template_path: Optional[Path] = None):
        """
        Initialize a PromptTemplate.

        Args:
            name (str): The name of the prompt template.
            template_str (str): The Jinja2 template string.
            metadata (Optional[Dict[str, Any]]): Optional metadata for the template.
            template_path (Optional[Path]): The file system path of the template.
        """
        self.name = name
        self.prompt_template_str = template_str # Store the raw string
        if not template_str or not template_str.strip():
            raise ValueError(f"Template string for '{name}' cannot be empty.")
        try:
            self.jinja_template = jinja2.Template(template_str) # Renamed from self.template
        except jinja2.exceptions.TemplateSyntaxError as e:
            logger.error(f"Syntax error in template '{name}': {e}")
            raise ValueError(f"Syntax error in template '{name}': {e}") from e
        except Exception as e:
            logger.error(f"Error initializing Jinja2 template '{name}': {e}")
            raise ValueError(f"Error initializing Jinja2 template '{name}': {e}") from e

        self.metadata = metadata if metadata is not None else {}
        self.template_path = template_path # Store the path

        # Extract common fields from metadata for easier access
        self.description = self.metadata.get("description", "")
        self.version = self.metadata.get("version", "1.0.0")
        self.category = self.metadata.get("category", "general")
        self.system_prompt = self.metadata.get("system_prompt", None)
        self.response_config = self.metadata.get("response_config", {})

        # Extract declared variables from metadata if present, otherwise parse from template
        declared_vars_meta = self.metadata.get("variables", [])
        if isinstance(declared_vars_meta, list) and all(isinstance(v, dict) and 'name' in v for v in declared_vars_meta):
            self.variables_metadata = declared_vars_meta # Store full variable metadata
            self.variables = [v['name'] for v in declared_vars_meta]
        else:
            self.variables_metadata = [] # Ensure it's always a list
            self.variables = self._extract_variables_from_str(template_str)


    def _extract_variables_from_str(self, template_str: str) -> List[str]:
        """
        Extracts variables from the Jinja2 template string.
        Note: This method uses Jinja2's internal AST parsing, which is generally reliable.
        """
        try:
            env = jinja2.Environment()
            parsed_content = env.parse(template_str)
            return list(jinja2.meta.find_undeclared_variables(parsed_content))
        except Exception as e:
            logger.error(f"Error extracting variables from template '{self.name}': {e}")
            # Return empty list or raise, depending on desired strictness
            return []

    def render(self, **kwargs: Any) -> str:
        """
        Renders the prompt template with the given keyword arguments.

        Args:
            **kwargs: Keyword arguments to use for rendering the template.

        Returns:
            str: The rendered prompt string.

        Raises:
            jinja2.exceptions.UndefinedError: If a required variable is not provided.
            Exception: For other rendering errors.
        """
        try:
            # Basic check for missing variables before attempting to render
            # self.variables now contains names derived from metadata (if provided) or string parsing
            missing_vars = [var_name for var_name in self.variables if var_name not in kwargs]

            # Check against required variables defined in metadata
            if self.variables_metadata:
                required_vars_from_meta = [
                    v['name'] for v in self.variables_metadata if v.get('required', False) and v['name'] not in kwargs
                ]
                if required_vars_from_meta:
                    logger.error(f"Missing required variables (from metadata) for template '{self.name}': {', '.join(required_vars_from_meta)}")
                    raise jinja2.exceptions.UndefinedError(f"Missing required variables: {', '.join(required_vars_from_meta)}")

            if missing_vars and not required_vars_from_meta: # Log warning only if not already covered by stricter required check
                 # This warning is for variables found in template string but not explicitly in metadata or provided
                logger.warning(
                    f"Potentially missing variables (found in template string, not in kwargs) for template '{self.name}': {', '.join(missing_vars)}. "
                    f"Rendering might fail or produce unexpected output if these are not optional or defaulted in template."
                )

            return self.jinja_template.render(**kwargs)
        except jinja2.exceptions.UndefinedError as e:
            logger.error(f"Error rendering template '{self.name}': Missing variable - {e}")
            raise
        except Exception as e:
            logger.error(f"An unexpected error occurred while rendering template '{self.name}': {e}")
            raise

    def __repr__(self) -> str:
        return f"PromptTemplate(name='{self.name}', variables={self.variables})"


class PromptManager:
    """
    Manages a collection of prompt templates, loading them from YAML files.
    """

    def __init__(self):
        self.templates: Dict[str, PromptTemplate] = {}
        self._loaded_files: List[str] = []
        # Define and create the directory for custom/user-created prompts
        self.custom_prompts_dir = Path(__file__).parent.parent / "prompts" / "custom"
        self.custom_prompts_dir.mkdir(parents=True, exist_ok=True)
        logger.info(f"Custom prompts directory set to: {self.custom_prompts_dir}")

    def _sanitize_filename(self, name: str) -> str:
        """Sanitizes a template name to be used as a filename."""
        name = re.sub(r'[^\w\s-]', '', name.lower()) # Remove non-word/space/hyphen chars
        name = re.sub(r'[-\s]+', '_', name).strip('_') # Replace spaces/hyphens with underscore
        return name if name else "unnamed_template"

    def _get_template_path(self, name: str, category: Optional[str] = None) -> Path:
        """
        Determines the file path for a new template name.
        New templates are saved in the custom_prompts_dir.
        Category is used to potentially create subdirectories within custom_prompts_dir.
        """
        sane_filename = self._sanitize_filename(name) + ".yaml"
        if category:
            # Sanitize category for directory name
            sane_category = self._sanitize_filename(category)
            category_dir = self.custom_prompts_dir / sane_category
            category_dir.mkdir(parents=True, exist_ok=True) # Ensure category sub-directory exists
            return category_dir / sane_filename
        return self.custom_prompts_dir / sane_filename

    def save_template_to_file(self, template: PromptTemplate) -> None:
        """Saves a PromptTemplate object's data to its template_path."""
        if not template.template_path:
            logger.error(f"Cannot save template '{template.name}' without a template_path.")
            raise ValueError(f"Template '{template.name}' has no path defined for saving.")

        template_dict = {
            "name": template.name,
            "description": template.description,
            "version": template.version,
            "category": template.category,
            # Save variables metadata if it exists, otherwise save the parsed list (though ideally metadata is preferred)
            "variables": template.variables_metadata if template.variables_metadata else [{"name": v} for v in template.variables],
            "system_prompt": template.system_prompt,
            "prompt_template": template.prompt_template_str, # Save the raw template string
            "response_config": template.response_config
        }

        template.template_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with open(template.template_path, 'w', encoding='utf-8') as f:
                yaml.dump(template_dict, f, sort_keys=False, indent=2, default_flow_style=False)
            logger.info(f"Template '{template.name}' saved to {template.template_path}")
        except Exception as e:
            logger.error(f"Error saving template '{template.name}' to {template.template_path}: {e}")
            raise

    def load_prompts_from_file(self, file_path: str, encoding: str = 'utf-8') -> None:
        """
        Loads prompt templates from a YAML file.

        Args:
            file_path (str): The path to the YAML file.
            encoding (str): The encoding of the file.

        Raises:
            FileNotFoundError: If the file_path does not exist.
            yaml.YAMLError: If there's an error parsing the YAML file.
            ValueError: If the YAML structure is invalid or a template is malformed.
        """
        """
        Loads prompt templates from a single YAML file.
        The file can contain a single prompt template (as a root dictionary)
        or a list of prompts under a "prompts" key.
        """
        file_path_obj = Path(file_path)
        if not file_path_obj.exists():
            logger.error(f"Prompt file not found: {file_path_obj}")
            raise FileNotFoundError(f"Prompt file not found: {file_path_obj}")

        if str(file_path_obj) in self._loaded_files:
            logger.info(f"Prompt file already loaded: {file_path_obj}. Skipping.")
            return

        try:
            with open(file_path_obj, 'r', encoding=encoding) as f:
                all_data = yaml.safe_load(f)
        except yaml.YAMLError as e:
            logger.error(f"Error parsing YAML file {file_path_obj}: {e}")
            raise
        except Exception as e: # Catch other file reading errors
            logger.error(f"Unexpected error reading file {file_path_obj}: {e}")
            raise


        if not all_data: # Handle empty YAML file
            logger.warning(f"Prompt file {file_path_obj} is empty. Skipping.")
            return

        prompts_to_load = []
        if isinstance(all_data, list): # List of prompts at root
            prompts_to_load = all_data
        elif isinstance(all_data, dict):
            if "prompts" in all_data and isinstance(all_data["prompts"], list): # Standard multi-prompt format
                prompts_to_load = all_data["prompts"]
            else: # Single prompt at root
                prompts_to_load = [all_data]
        else:
            logger.error(f"Invalid YAML structure in {file_path_obj}. Expected a dictionary or a list of prompts.")
            raise ValueError(f"Invalid YAML structure in {file_path_obj}.")

        loaded_count = 0
        for entry in prompts_to_load:
            if not isinstance(entry, dict) or "name" not in entry or "prompt_template" not in entry:
                logger.warning(f"Skipping invalid prompt entry in {file_path_obj}: {entry}. Missing 'name' or 'prompt_template'.")
                continue

            name = entry["name"]
            template_str = entry["prompt_template"]

            # Construct metadata from all other keys in the entry
            metadata = {k: v for k, v in entry.items() if k not in ["name", "prompt_template"]}

            if name in self.templates:
                logger.warning(f"Duplicate prompt name '{name}' from {file_path_obj}. Overwriting existing template from {self.templates[name].template_path}.")

            try:
                # Pass the file_path_obj to PromptTemplate constructor
                self.templates[name] = PromptTemplate(name, template_str, metadata, template_path=file_path_obj)
                loaded_count += 1
            except ValueError as e: # Catch errors from PromptTemplate init (e.g., empty template_str)
                logger.error(f"Skipping malformed prompt '{name}' in {file_path_obj}: {e}")

        if loaded_count > 0:
            logger.info(f"Successfully loaded {loaded_count} prompts from {file_path_obj}.")
            self._loaded_files.append(str(file_path_obj))
        elif not prompts_to_load : # file was not empty but contained no valid prompt entries
             logger.info(f"No valid prompt entries found in {file_path_obj}.")


    def load_prompts_from_directory(self, dir_path: str, recursive: bool = True, encoding: str = 'utf-8') -> None: # Default recursive to True
        """
        Loads prompt templates from all YAML files in a directory.

        Args:
            dir_path (str): The path to the directory.
            recursive (bool): Whether to search recursively in subdirectories.
            encoding (str): The encoding of the files.
        """
        if not os.path.isdir(dir_path):
            logger.error(f"Prompt directory not found: {dir_path}")
            raise FileNotFoundError(f"Prompt directory not found: {dir_path}")

        for root, _, files in os.walk(dir_path):
            for file in files:
                if file.endswith((".yaml", ".yml")):
                    file_path = os.path.join(root, file)
                    try:
                        self.load_prompts_from_file(file_path, encoding=encoding)
                    except (FileNotFoundError, yaml.YAMLError, ValueError) as e:
                        logger.error(f"Failed to load prompts from {file_path}: {e}")
                        # Continue loading other files
            if not recursive:
                break # Only process the top-level directory if not recursive

    def get_template(self, name: str) -> Optional[PromptTemplate]:
        """
        Retrieves a prompt template by its name.

        Args:
            name (str): The name of the prompt template.

        Returns:
            Optional[PromptTemplate]: The PromptTemplate object if found, else None.
        """
        template = self.templates.get(name)
        if template is None:
            logger.warning(f"Prompt template '{name}' not found.")
        return template

    def render_prompt(self, name: str, **kwargs: Any) -> Optional[str]:
        """
        Renders a prompt template by its name with the given keyword arguments.

        Args:
            name (str): The name of the prompt template.
            **kwargs: Keyword arguments to use for rendering the template.

        Returns:
            Optional[str]: The rendered prompt string if the template is found and rendering succeeds, else None.
        """
        template = self.get_template(name)
        if template:
            try:
                return template.render(**kwargs)
            except Exception as e: # Catching Jinja2 UndefinedError or other rendering issues
                logger.error(f"Failed to render prompt '{name}': {e}")
                return None
        return None

    def list_templates(self) -> List[str]:
        """
        Lists the names of all loaded prompt templates.

        Returns:
            List[str]: A list of prompt template names.
        """
        # Consider adding category filtering here if PromptTemplate has a 'category' attribute
        # Example:
        # if category:
        #     return [name for name, tmpl in self.templates.items() if tmpl.category == category]
        return list(self.templates.keys())

    def add_template(self, template_data: Dict[str, Any], persist: bool = True) -> PromptTemplate:
        """Adds a new prompt template."""
        name = template_data.get("name")
        template_str = template_data.get("prompt_template")

        if not name or not isinstance(name, str):
            raise ValueError("Template name must be a non-empty string.")
        if not template_str or not isinstance(template_str, str):
            raise ValueError("Template content ('prompt_template') must be a non-empty string.")

        if name in self.templates:
            raise ValueError(f"Prompt template with name '{name}' already exists at {self.templates[name].template_path}.")

        metadata = {k: v for k, v in template_data.items() if k not in ["name", "prompt_template"]}
        category = metadata.get("category") # Used for path generation

        # Determine file path for the new template
        # New templates are saved in a 'custom' subdirectory or category-specific one
        template_path = self._get_template_path(name, category=category)

        template = PromptTemplate(name, template_str, metadata, template_path=template_path)

        if persist:
            self.save_template_to_file(template)
            if str(template_path) not in self._loaded_files: # Keep track if persisted
                 self._loaded_files.append(str(template_path))

        self.templates[name] = template
        logger.info(f"Added new prompt template '{name}'." + (f" Persisted to {template_path}" if persist else ""))
        return template

    def update_template(self, name: str, template_data: Dict[str, Any], persist: bool = True) -> Optional[PromptTemplate]:
        """Updates an existing prompt template."""
        existing_template = self.get_template(name)
        if not existing_template:
            logger.error(f"Template '{name}' not found for update.")
            return None

        # Update attributes directly on the PromptTemplate object
        # This requires PromptTemplate to handle updates to its internal state (e.g., re-init Jinja template)

        # Update metadata fields
        for key, value in template_data.items():
            if key == "name" and value != name: # Name change is complex, could mean new file/key. For now, disallow or handle carefully.
                logger.warning(f"Changing template name from '{name}' to '{value}' might have side effects on storage if not handled properly. Current implementation updates in-memory key.")
                # If name changes, the key in self.templates dictionary needs update.
                # And template_path might need to change if it's derived from name.
                # This is simplified here: we'll update the name attribute, but the key in self.templates remains 'name' (original).
                # A more robust solution might involve deleting old and adding new.
                # For now, let's assume 'name' in template_data is the *new* name for the object,
                # but the lookup key 'name' is the original. This is not ideal.
                # Let's assume 'name' is not changed via this method or handle it by re-adding.
                if value != name: # If name is actually changing
                     if value in self.templates:
                         raise ValueError(f"Cannot rename template to '{value}', a template with that name already exists.")
                # Update the name attribute
                existing_template.name = value # Update name on object
                # If key in self.templates should change: (more complex)
                # self.templates[value] = self.templates.pop(name)
                # name = value # update name for further processing in this method

            elif key == "prompt_template":
                existing_template.prompt_template_str = value
                try:
                    existing_template.jinja_template = jinja2.Template(value)
                    existing_template.variables = existing_template._extract_variables_from_str(value) # Re-extract variables
                except jinja2.exceptions.TemplateSyntaxError as e:
                    logger.error(f"Syntax error in updated template '{name}': {e}")
                    raise ValueError(f"Syntax error in updated template '{name}': {e}") from e
            elif key == "metadata": # If entire metadata dict is passed
                 existing_template.metadata.update(value if isinstance(value, dict) else {})
            elif key in ["description", "version", "category", "system_prompt", "response_config", "variables_metadata"]:
                 setattr(existing_template, key, value)
            else: # Other keys are assumed to be part of metadata
                existing_template.metadata[key] = value

        # Refresh direct access attributes from metadata after potential full metadata update
        existing_template.description = existing_template.metadata.get("description", existing_template.description)
        existing_template.version = existing_template.metadata.get("version", existing_template.version)
        existing_template.category = existing_template.metadata.get("category", existing_template.category)
        existing_template.system_prompt = existing_template.metadata.get("system_prompt", existing_template.system_prompt)
        existing_template.response_config = existing_template.metadata.get("response_config", existing_template.response_config)

        # Handle 'variables' field in template_data which might be variable metadata
        if 'variables' in template_data and isinstance(template_data['variables'], list):
            existing_template.variables_metadata = template_data['variables']
            existing_template.variables = [v['name'] for v in template_data['variables'] if isinstance(v, dict) and 'name' in v]


        if persist:
            if not existing_template.template_path:
                # If it was an in-memory only template, or path was lost, assign a new custom path.
                logger.warning(f"Template '{name}' had no template_path for update. Assigning new path in custom directory.")
                new_category = existing_template.category # Use updated category
                existing_template.template_path = self._get_template_path(existing_template.name, category=new_category)

            self.save_template_to_file(existing_template)

        logger.info(f"Updated prompt template '{existing_template.name}'.")
        return existing_template

    def delete_template(self, name: str, persist: bool = True) -> bool:
        """Deletes a prompt template."""
        template_to_delete = self.templates.get(name)
        if not template_to_delete:
            logger.warning(f"Prompt template '{name}' not found for deletion.")
            return False

        if persist and template_to_delete.template_path:
            try:
                if template_to_delete.template_path.exists():
                    os.remove(template_to_delete.template_path)
                    logger.info(f"Deleted prompt template file: {template_to_delete.template_path}")
                else:
                    logger.warning(f"Prompt template file not found for deletion: {template_to_delete.template_path}")
            except Exception as e:
                logger.error(f"Error deleting prompt template file {template_to_delete.template_path}: {e}")
                # Decide if failure to delete file should prevent removal from manager
                # For now, we'll proceed to remove from manager even if file deletion fails

        del self.templates[name]
        if template_to_delete.template_path and str(template_to_delete.template_path) in self._loaded_files:
            self._loaded_files.remove(str(template_to_delete.template_path))

        logger.info(f"Prompt template '{name}' removed from manager.")
        return True

    def clear_prompts(self) -> None:
        """
        Clears all loaded prompt templates and loaded file history.
        """
        self.templates.clear()
        self._loaded_files.clear()
        logger.info("All prompt templates have been cleared.")

    def get_loaded_files(self) -> List[str]:
        """
        Returns a list of file paths from which prompts have been successfully loaded.
        """
        return list(self._loaded_files)


# Global instance of PromptManager
prompt_manager = PromptManager()
