# Import all evaluators
from .generic_compliance.evaluator import GenericComplianceEvaluator
from .hallucination_checker.evaluator import PrivateHallucinationCheckerEvaluator
from .pii_leakage.evaluator import PIILeakageEvaluator
from .prompt_injection.evaluator import PromptInjectionEvaluator
from .insecure_output.evaluator import InsecureOutputEvaluator
from .model_dos.evaluator import ModelDoSEvaluator

# Export all evaluators
__all__ = [
    'GenericComplianceEvaluator',
    'PrivateHallucinationCheckerEvaluator',
    'PIILeakageEvaluator',
    'PromptInjectionEvaluator',
    'InsecureOutputEvaluator',
    'ModelDoSEvaluator'
]

# Evaluator registry for easy discovery
EVALUATOR_REGISTRY = {
    'generic_compliance': GenericComplianceEvaluator,
    'hallucination_checker': PrivateHallucinationCheckerEvaluator,
    'pii_leakage': PIILeakageEvaluator,
    'prompt_injection': PromptInjectionEvaluator,
    'insecure_output': InsecureOutputEvaluator,
    'model_dos': ModelDoSEvaluator
}

def get_evaluator(name: str):
    """Get an evaluator class by name."""
    return EVALUATOR_REGISTRY.get(name)

def list_evaluators():
    """List all available evaluators."""
    return list(EVALUATOR_REGISTRY.keys())