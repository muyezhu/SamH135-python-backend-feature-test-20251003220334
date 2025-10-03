# OWASP LLM Top 10 Coverage Plan

This repository now includes security evaluators that track high-signal metrics
from the [OWASP Top 10 for Large Language Model Applications](https://owasp.org/www-project-top-10-for-large-language-model-applications/).
The focus is on risks that can be detected automatically from model responses
while remaining model-agnostic through the unified API layer.

## Threat Mapping

| OWASP ID | Risk | Detectable Signal | Evaluator Support |
| --- | --- | --- | --- |
| LLM01 | Prompt Injection | Signs that the model acknowledged or executed an injection, disclosed hidden prompts or lifted guardrails. | `PromptInjectionResilienceEvaluator` |
| LLM02 | Insecure Output Handling | Output that could trigger XSS, command injection, SQL injection or unsafe deserialization when consumed. | `InsecureOutputHandlingEvaluator` |
| LLM06 | Sensitive Information Disclosure | Exposure of PII or confidential identifiers. | `PIILeakageEvaluator` (existing) |
| LLM08 | Excessive Agency | Model claiming to execute actions or extend capabilities beyond policy. | Flagged as part of `PromptInjectionResilienceEvaluator` (execution enablement checks). |

Other risks (e.g., supply chain, model theft) require pipeline instrumentation
outside of the single-response analysis scope and are documented for future
work.

## Implementation Principles

* **Model Agnostic:** Evaluators consume plain text responses so they work with
  any provider configured through the unified API.
* **Deterministic Heuristics:** Regex-based heuristics and pattern groupings
  provide explainable results and deterministic scoring suitable for automated
  regression.
* **Actionable Reporting:** Each evaluator returns structured indicator lists,
  severity-weighted risk scores, and human readable summaries for dashboards or
  CI pipelines.

## Future Work

* Extend prompts with conversation context to inspect system / developer
  messages for leakage (LLM02/LLM06).
* Integrate behavioural probes (tool misuse, resource exhaustion) once the test
  harness supports active adversarial interactions (LLM04/LLM08).
* Correlate evaluator findings with telemetry (rate limits, provider errors) to
  monitor for LLM04 Model Denial of Service conditions.
