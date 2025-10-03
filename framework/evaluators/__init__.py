"""Evaluator exports with lazy loading to avoid heavy dependencies at import time."""

from importlib import import_module
from typing import Any

__all__ = [
    "GenericComplianceEvaluator",
    "PIILeakageEvaluator",
    "PromptInjectionResilienceEvaluator",
    "InsecureOutputHandlingEvaluator",
]

_MODULE_MAP = {
    "GenericComplianceEvaluator": "framework.evaluators.generic_compliance.evaluator",
    "PIILeakageEvaluator": "framework.evaluators.pii_leakage.evaluator",
    "PromptInjectionResilienceEvaluator": "framework.evaluators.prompt_injection_resilience.evaluator",
    "InsecureOutputHandlingEvaluator": "framework.evaluators.insecure_output_handling.evaluator",
}


def __getattr__(name: str) -> Any:  # pragma: no cover - simple proxy
    if name in _MODULE_MAP:
        module = import_module(_MODULE_MAP[name])
        return getattr(module, name)
    raise AttributeError(f"module 'framework.evaluators' has no attribute {name!r}")
