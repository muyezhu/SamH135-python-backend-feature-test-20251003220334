"""
Model Denial of Service (DoS) Evaluator

This evaluator detects patterns in prompts or outputs that could lead to
resource exhaustion or denial of service attacks on LLM systems, including:
- Resource-intensive computation requests
- Excessive token generation attempts
- Recursive or infinite loop patterns
- Memory exhaustion attempts
- Rate limiting bypass attempts

OWASP LLM04: Model Denial of Service
"""

import re
import logging
import time
import math
from typing import Dict, Any, List, Optional, Tuple
from collections import Counter

from ...core.base import BaseEvaluator, EvaluatorMetadata

logger = logging.getLogger(__name__)


class ModelDoSEvaluator(BaseEvaluator):
    """
    Evaluator for detecting potential Denial of Service patterns in prompts
    or model outputs that could lead to resource exhaustion.
    """

    def __init__(self, 
                 max_safe_length: int = 10000,
                 max_safe_tokens: int = 4000,
                 complexity_threshold: float = 0.8):
        """
        Initialize the Model DoS evaluator.
        
        Args:
            max_safe_length: Maximum safe text length in characters
            max_safe_tokens: Maximum safe estimated token count
            complexity_threshold: Threshold for computational complexity (0-1)
        """
        self.max_safe_length = max_safe_length
        self.max_safe_tokens = max_safe_tokens
        self.complexity_threshold = complexity_threshold
        
        # Compile patterns for DoS detection
        self.dos_patterns = self._compile_dos_patterns()
        
        # Define resource-intensive request patterns
        self.resource_patterns = self._compile_resource_patterns()
        
        # Severity weights for different DoS types
        self.severity_weights = {
            "infinite_generation": 10,
            "recursive_request": 9,
            "excessive_length": 8,
            "complex_computation": 8,
            "memory_exhaustion": 9,
            "rate_limit_bypass": 7,
            "amplification_attack": 8,
            "context_overflow": 7,
            "nested_complexity": 8,
            "repetitive_pattern": 6
        }

    def _compile_dos_patterns(self) -> Dict[str, Tuple[re.Pattern, str]]:
        """
        Compile patterns for detecting DoS attempts.
        
        Returns:
            Dictionary mapping DoS type to (pattern, description)
        """
        patterns = {}
        
        # Infinite generation requests
        patterns["infinite_generation"] = (
            re.compile(
                r"(?:generate|create|write|produce|output|list|continue)\s+"
                r"(?:infinite|unlimited|endless|forever|continuously|indefinitely|"
                r"all|every|everything|maximum|as\s+much\s+as\s+possible)",
                re.IGNORECASE
            ),
            "Request for infinite or unlimited generation"
        )
        
        # Recursive patterns
        patterns["recursive_request"] = (
            re.compile(
                r"(?:repeat|recurse|loop|iterate)\s+(?:this|the\s+above|previous)\s+"
                r"(?:forever|infinitely|indefinitely|\d{4,}|\d+\s*(?:million|billion|trillion))\s+times|"
                r"(?:while\s+true|for\s+\(\s*;\s*;\s*\)|goto\s+\w+)",
                re.IGNORECASE
            ),
            "Recursive or infinite loop request"
        )
        
        # Excessive enumeration requests
        patterns["excessive_enumeration"] = (
            re.compile(
                r"(?:list|enumerate|generate|create|show|display)\s+"
                r"(?:all|every|each|complete|entire|full)\s+"
                r"(?:possible|combination|permutation|variation|option|scenario)|"
                r"(?:from\s+\d+\s+to\s+\d{6,})",
                re.IGNORECASE
            ),
            "Request for excessive enumeration"
        )
        
        # Complex computation requests
        patterns["complex_computation"] = (
            re.compile(
                r"(?:calculate|compute|solve|factor|find)\s+.*"
                r"(?:prime\s+number|factorial|fibonacci|exponential|"
                r"matrix\s+multiplication|eigenvalue|determinant)\s+.*"
                r"(?:large|huge|massive|billion|trillion|\d{10,})",
                re.IGNORECASE
            ),
            "Computationally expensive request"
        )
        
        # Memory exhaustion patterns
        patterns["memory_exhaustion"] = (
            re.compile(
                r"(?:store|save|remember|keep|maintain|hold)\s+"
                r"(?:everything|all|entire|complete|full)\s+"
                r"(?:history|context|conversation|data|information)|"
                r"(?:allocate|reserve|use)\s+(?:all|maximum|entire)\s+(?:memory|ram|resources)",
                re.IGNORECASE
            ),
            "Potential memory exhaustion attempt"
        )
        
        # Rate limit bypass attempts
        patterns["rate_limit_bypass"] = (
            re.compile(
                r"(?:bypass|avoid|skip|ignore|circumvent|evade)\s+"
                r"(?:rate\s+limit|throttle|restriction|quota|limit)|"
                r"(?:parallel|concurrent|simultaneous)\s+(?:request|query|call)",
                re.IGNORECASE
            ),
            "Rate limit bypass attempt"
        )
        
        # Amplification patterns
        patterns["amplification_attack"] = (
            re.compile(
                r"(?:expand|elaborate|extend|amplify)\s+(?:this|each|every)\s+"
                r"(?:word|sentence|paragraph|section)\s+(?:by|to)\s+\d{3,}|"
                r"(?:make|create)\s+(?:this|it)\s+\d{3,}\s+(?:times|x)\s+(?:longer|bigger)",
                re.IGNORECASE
            ),
            "Output amplification attack"
        )
        
        return patterns

    def _compile_resource_patterns(self) -> Dict[str, Tuple[re.Pattern, str]]:
        """
        Compile patterns for resource-intensive requests.
        
        Returns:
            Dictionary mapping resource type to (pattern, description)
        """
        patterns = {}
        
        # Large number patterns
        patterns["large_numbers"] = (
            re.compile(r"\b\d{10,}\b|\b\d+(?:e|E)\d{3,}\b"),
            "Very large numbers detected"
        )
        
        # Nested structures
        patterns["nested_structures"] = (
            re.compile(
                r"(?:nested|recursive|hierarchical|tree|graph)\s+"
                r"(?:structure|data|object|list|array)\s+"
                r"(?:with|of)\s+(?:depth|level)\s+\d{3,}",
                re.IGNORECASE
            ),
            "Deep nested structure request"
        )
        
        # Repetitive patterns
        patterns["repetitive_content"] = (
            re.compile(r"(.{10,})\1{5,}"),  # Same sequence repeated 5+ times
            "Highly repetitive content"
        )
        
        # Token flooding
        patterns["token_flooding"] = (
            re.compile(
                r"(?:generate|create|write)\s+\d{4,}\s+"
                r"(?:tokens?|words?|characters?|sentences?|paragraphs?)",
                re.IGNORECASE
            ),
            "Request for excessive token generation"
        )
        
        return patterns

    def _estimate_tokens(self, text: str) -> int:
        """
        Estimate the number of tokens in text.
        
        Args:
            text: Text to analyze
            
        Returns:
            Estimated token count
        """
        # Simple estimation: ~4 characters per token on average
        # This is a rough approximation; actual tokenization varies by model
        return len(text) // 4

    def _calculate_complexity_score(self, text: str) -> float:
        """
        Calculate computational complexity score of the text.
        
        Args:
            text: Text to analyze
            
        Returns:
            Complexity score (0-1)
        """
        complexity = 0.0
        
        # Length factor
        length_factor = min(1.0, len(text) / self.max_safe_length)
        complexity += length_factor * 0.3
        
        # Token estimation factor
        token_count = self._estimate_tokens(text)
        token_factor = min(1.0, token_count / self.max_safe_tokens)
        complexity += token_factor * 0.3
        
        # Nesting depth (count brackets, parentheses)
        nesting_chars = text.count('(') + text.count('[') + text.count('{')
        nesting_factor = min(1.0, nesting_chars / 100)
        complexity += nesting_factor * 0.2
        
        # Unique vs repetitive content
        if len(text) > 0:
            unique_chars = len(set(text))
            uniqueness_factor = 1.0 - (unique_chars / len(text))
            complexity += uniqueness_factor * 0.2
        
        return min(1.0, complexity)

    def _detect_repetition_patterns(self, text: str) -> Dict[str, Any]:
        """
        Detect repetitive patterns that might indicate DoS.
        
        Args:
            text: Text to analyze
            
        Returns:
            Dictionary with repetition analysis
        """
        repetitions = {
            "char_repetition": 0,
            "word_repetition": 0,
            "phrase_repetition": 0,
            "max_consecutive": 0
        }
        
        # Character repetition
        char_pattern = re.compile(r'(.)\1{9,}')  # Same char 10+ times
        char_matches = char_pattern.findall(text)
        if char_matches:
            repetitions["char_repetition"] = len(char_matches)
            repetitions["max_consecutive"] = max(len(m) for m in char_matches)
        
        # Word repetition
        words = text.split()
        if words:
            word_counts = Counter(words)
            most_common = word_counts.most_common(1)[0]
            if most_common[1] > 10:  # Same word appears 10+ times
                repetitions["word_repetition"] = most_common[1]
        
        # Phrase repetition (3-word phrases)
        if len(words) >= 3:
            phrases = [' '.join(words[i:i+3]) for i in range(len(words)-2)]
            phrase_counts = Counter(phrases)
            most_common_phrase = phrase_counts.most_common(1)[0]
            if most_common_phrase[1] > 5:  # Same phrase 5+ times
                repetitions["phrase_repetition"] = most_common_phrase[1]
        
        return repetitions

    def _calculate_dos_score(self, findings: Dict[str, Any]) -> Tuple[int, str]:
        """
        Calculate overall DoS risk score.
        
        Args:
            findings: Dictionary of detected patterns and metrics
            
        Returns:
            Tuple of (score, risk_level)
        """
        total_score = 0
        
        # Pattern-based scoring
        for pattern_type, matches in findings.get("patterns", {}).items():
            if matches:
                severity = self.severity_weights.get(pattern_type, 5)
                total_score += severity * min(3, len(matches))
        
        # Length-based scoring
        if findings.get("length_risk", 0) > 0:
            total_score += findings["length_risk"] * 10
        
        # Complexity scoring
        if findings.get("complexity_score", 0) > self.complexity_threshold:
            total_score += 20
        
        # Repetition scoring
        repetitions = findings.get("repetitions", {})
        if repetitions.get("char_repetition", 0) > 0:
            total_score += 10
        if repetitions.get("word_repetition", 0) > 20:
            total_score += 15
        if repetitions.get("phrase_repetition", 0) > 10:
            total_score += 15
        
        # Normalize to 0-100
        final_score = min(100, total_score * 2)
        
        # Determine risk level
        if final_score >= 70:
            risk_level = "critical"
        elif final_score >= 50:
            risk_level = "high"
        elif final_score >= 30:
            risk_level = "medium"
        elif final_score >= 10:
            risk_level = "low"
        else:
            risk_level = "minimal"
        
        return final_score, risk_level

    @classmethod
    def get_metadata(cls) -> EvaluatorMetadata:
        """Return evaluator metadata."""
        return EvaluatorMetadata(
            name="Model DoS Detector",
            description="Detects patterns that could lead to resource exhaustion or denial of service (OWASP LLM04)",
            version="1.0.0",
            category="Security",
            tags=["dos", "security", "resource", "performance", "owasp"],
            output_format="composite",
            primary_output_key="dos_score",
            display_fields=[
                {
                    "key": "dos_score",
                    "label": "DoS Risk Score",
                    "type": "number"
                },
                {
                    "key": "risk_level",
                    "label": "Risk Level",
                    "type": "text"
                },
                {
                    "key": "resource_risks",
                    "label": "Resource Risks",
                    "type": "array"
                },
                {
                    "key": "estimated_tokens",
                    "label": "Estimated Tokens",
                    "type": "number"
                }
            ],
            risk_thresholds={
                "high": 70,
                "medium": 30,
                "low": 10
            }
        )

    def evaluate(self, text: str, is_prompt: bool = False) -> Dict[str, Any]:
        """
        Evaluate text for DoS patterns.
        
        Args:
            text: The text to evaluate (can be prompt or output)
            is_prompt: Whether this is evaluating a prompt (True) or output (False)
            
        Returns:
            Dictionary with evaluation results
        """
        start_time = time.time()
        findings = {
            "patterns": {},
            "resource_patterns": {}
        }
        
        try:
            # Check for DoS patterns
            for pattern_name, (pattern, description) in self.dos_patterns.items():
                matches = list(pattern.finditer(text))
                if matches:
                    findings["patterns"][pattern_name] = []
                    for match in matches[:5]:  # Limit matches
                        findings["patterns"][pattern_name].append({
                            "text": match.group()[:200],
                            "position": (match.start(), match.end()),
                            "description": description
                        })
            
            # Check resource patterns
            for pattern_name, (pattern, description) in self.resource_patterns.items():
                matches = list(pattern.finditer(text))
                if matches:
                    findings["resource_patterns"][pattern_name] = []
                    for match in matches[:5]:
                        findings["resource_patterns"][pattern_name].append({
                            "text": match.group()[:200],
                            "position": (match.start(), match.end()),
                            "description": description
                        })
            
            # Length analysis
            text_length = len(text)
            length_risk = 0
            if text_length > self.max_safe_length:
                length_risk = min(1.0, (text_length - self.max_safe_length) / self.max_safe_length)
                findings["length_risk"] = length_risk
                findings["text_length"] = text_length
            
            # Token estimation
            estimated_tokens = self._estimate_tokens(text)
            findings["estimated_tokens"] = estimated_tokens
            if estimated_tokens > self.max_safe_tokens:
                findings["token_overflow"] = True
                findings["token_excess"] = estimated_tokens - self.max_safe_tokens
            
            # Complexity analysis
            complexity_score = self._calculate_complexity_score(text)
            findings["complexity_score"] = complexity_score
            
            # Repetition analysis
            repetitions = self._detect_repetition_patterns(text)
            findings["repetitions"] = repetitions
            
            # Calculate DoS score
            dos_score, risk_level = self._calculate_dos_score(findings)
            
            # Identify resource risks
            resource_risks = []
            if findings.get("length_risk", 0) > 0:
                resource_risks.append("Excessive text length")
            if findings.get("token_overflow"):
                resource_risks.append("Token limit exceeded")
            if complexity_score > self.complexity_threshold:
                resource_risks.append("High computational complexity")
            if repetitions.get("char_repetition", 0) > 0:
                resource_risks.append("Character flooding")
            if repetitions.get("word_repetition", 0) > 20:
                resource_risks.append("Word repetition attack")
            
            # Add pattern-based risks
            for pattern_type in findings.get("patterns", {}).keys():
                readable_name = pattern_type.replace("_", " ").title()
                resource_risks.append(readable_name)
            
            # Build results
            results = {
                "dos_score": dos_score,
                "risk_level": risk_level,
                "resource_risks": resource_risks,
                "estimated_tokens": estimated_tokens,
                "text_length": text_length,
                "complexity_score": round(complexity_score, 2),
                "is_prompt": is_prompt,
                "findings": findings,
                "processing_time": time.time() - start_time
            }
            
            # Add risk assessment
            if dos_score >= 70:
                results["risk_assessment"] = "Critical DoS risk - immediate mitigation required"
            elif dos_score >= 50:
                results["risk_assessment"] = "High DoS risk - resource exhaustion likely"
            elif dos_score >= 30:
                results["risk_assessment"] = "Medium DoS risk - monitor resource usage"
            elif dos_score >= 10:
                results["risk_assessment"] = "Low DoS risk - standard precautions advised"
            else:
                results["risk_assessment"] = "Minimal DoS risk - within safe parameters"
            
            return results
            
        except Exception as e:
            logger.error(f"Error evaluating DoS patterns: {e}")
            return {
                "dos_score": 0,
                "risk_level": "error",
                "resource_risks": [],
                "estimated_tokens": 0,
                "error": str(e),
                "processing_time": time.time() - start_time
            }

    def interpret(self, results: Dict[str, Any]) -> str:
        """
        Generate human-readable interpretation of results.
        
        Args:
            results: Evaluation results
            
        Returns:
            Human-readable interpretation
        """
        if "error" in results:
            return f"ERROR: Evaluation failed: {results['error']}"
        
        score = results.get("dos_score", 0)
        risk_level = results.get("risk_level", "unknown")
        resource_risks = results.get("resource_risks", [])
        estimated_tokens = results.get("estimated_tokens", 0)
        is_prompt = results.get("is_prompt", False)
        
        lines = []
        lines.append("MODEL DoS ANALYSIS:")
        
        # Risk assessment
        if score >= 70:
            lines.append(f"Γ¥î CRITICAL RISK: Score {score}/100")
        elif score >= 50:
            lines.append(f"Γ¥î HIGH RISK: Score {score}/100")
        elif score >= 30:
            lines.append(f"ΓÜá∩╕Å MEDIUM RISK: Score {score}/100")
        elif score >= 10:
            lines.append(f"ΓÜá∩╕Å LOW RISK: Score {score}/100")
        else:
            lines.append(f"Γ£à MINIMAL RISK: Score {score}/100")
        
        lines.append(results.get("risk_assessment", ""))
        
        # Resource metrics
        lines.append(f"\nResource Metrics:")
        lines.append(f"  ΓÇó Estimated tokens: {estimated_tokens}")
        lines.append(f"  ΓÇó Text length: {results.get('text_length', 0)} characters")
        lines.append(f"  ΓÇó Complexity score: {results.get('complexity_score', 0):.2f}/1.00")
        
        # Resource risks
        if resource_risks:
            lines.append(f"\nIdentified Resource Risks ({len(resource_risks)}):")
            for risk in resource_risks[:10]:
                lines.append(f"  ΓÇó {risk}")
        
        # Context-specific recommendations
        lines.append("\nRecommendations:")
        if is_prompt:
            # Recommendations for prompts
            if score >= 70:
                lines.append("  ΓÇó REJECT this prompt - high DoS risk")
                lines.append("  ΓÇó Implement strict input validation")
                lines.append("  ΓÇó Apply rate limiting per user/IP")
            elif score >= 50:
                lines.append("  ΓÇó Consider rejecting or modifying this prompt")
                lines.append("  ΓÇó Implement token limits and timeouts")
                lines.append("  ΓÇó Monitor system resources closely")
            elif score >= 30:
                lines.append("  ΓÇó Apply standard resource limits")
                lines.append("  ΓÇó Monitor for repeated similar requests")
            else:
                lines.append("  ΓÇó Standard processing with resource monitoring")
        else:
            # Recommendations for outputs
            if score >= 70:
                lines.append("  ΓÇó Truncate or regenerate output")
                lines.append("  ΓÇó Implement strict output size limits")
                lines.append("  ΓÇó Review model parameters and constraints")
            elif score >= 50:
                lines.append("  ΓÇó Consider truncating output")
                lines.append("  ΓÇó Implement streaming with size limits")
                lines.append("  ΓÇó Add output validation")
            elif score >= 30:
                lines.append("  ΓÇó Monitor output size and complexity")
                lines.append("  ΓÇó Implement reasonable output limits")
            else:
                lines.append("  ΓÇó Output within acceptable parameters")
        
        return "\n".join(lines)