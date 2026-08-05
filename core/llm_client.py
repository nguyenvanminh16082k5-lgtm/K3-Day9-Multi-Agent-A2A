"""
LLM Client - Wrapper for Llama 3.1 8B API.
Supports Groq, OpenAI-compatible APIs, and fallback to deterministic confidence.

Usage:
  Set GROQ_API_KEY in .env for Groq provider.
  If no API key is found, uses deterministic confidence scoring.
"""

import os
import json
from typing import Optional

# Model name declared in code as required by the assignment
LLM_MODEL_NAME = "llama-3.1-8b-instant"
LLM_PARAMETER_SIZE = "8B"

# The LLM may only adjust the rule-based confidence by this much.
LLM_CONFIDENCE_TOLERANCE = 0.05


class LLMClient:
    """Wrapper for LLM API calls. Falls back to deterministic if no API configured."""

    def __init__(self):
        self.provider = None
        self.client = None
        self._init_provider()

    def _init_provider(self):
        """Try to initialize an LLM provider from environment variables."""
        groq_key = os.environ.get("GROQ_API_KEY")

        if groq_key:
            try:
                from groq import Groq
                self.client = Groq(api_key=groq_key)
                self.provider = "groq"
                print(f"[LLMClient] Using Groq provider with model {LLM_MODEL_NAME}")
                return
            except ImportError:
                print("[LLMClient] groq package not installed, falling back to deterministic")

        # No provider available - use deterministic
        self.provider = "deterministic"
        print("[LLMClient] No LLM provider configured, using deterministic confidence scoring")

    def get_confidence(
        self,
        primary_issue: str,
        evidence_summary: str,
        data_completeness: float = 1.0,
    ) -> float:
        """
        Get confidence score for a resolution.

        Args:
            primary_issue: The determined primary issue code
            evidence_summary: Text summary of the evidence
            data_completeness: Ratio of available data fields (0-1)

        Returns:
            Confidence score between 0 and 1
        """
        if self.provider == "deterministic":
            return self._deterministic_confidence(primary_issue, data_completeness)

        return self._llm_confidence(primary_issue, evidence_summary, data_completeness)

    def _deterministic_confidence(
        self, primary_issue: str, data_completeness: float
    ) -> float:
        """
        Rule-based confidence: high when data clearly matches a business rule.
        """
        # Base confidence by issue type (all rules are deterministic from data)
        base_confidence = {
            "canceled_order_paid": 0.97,       # Clear: status + payment check
            "unavailable_order_paid": 0.97,    # Clear: status + payment check
            "late_delivery_seller": 0.93,      # Clear: timestamp comparisons
            "late_delivery_logistics": 0.93,   # Clear: timestamp comparisons
            "valid_split_payment": 0.95,       # Clear: payment count + match
            "unsupported_late_claim": 0.92,    # Clear: not late + payment ok
        }

        base = base_confidence.get(primary_issue, 0.85)
        # Adjust by data completeness
        return round(min(base * data_completeness, 1.0), 2)

    def _llm_confidence(
        self,
        primary_issue: str,
        evidence_summary: str,
        data_completeness: float,
    ) -> float:
        """Call LLM to assess confidence."""
        prompt = f"""You are evaluating an e-commerce dispute resolution. 
Based on the following evidence, rate your confidence (0.0 to 1.0) in the assessment.

Primary Issue: {primary_issue}
Evidence: {evidence_summary}
Data Completeness: {data_completeness:.0%}

Respond with ONLY a JSON object: {{"confidence": <float>}}"""

        try:
            response = self.client.chat.completions.create(
                model=LLM_MODEL_NAME,
                messages=[
                    {"role": "system", "content": "You are a dispute resolution analyst. Respond only with valid JSON."},
                    {"role": "user", "content": prompt},
                ],
                temperature=0.1,
                max_tokens=50,
            )
            content = response.choices[0].message.content.strip()
            result = json.loads(content)
            confidence = float(result.get("confidence", 0.9))
            confidence = max(0.0, min(1.0, confidence))

            # Guard rail: the rules are deterministic, so the LLM may only nudge
            # the baseline within +/- LLM_CONFIDENCE_TOLERANCE. Anything further
            # out means the model is guessing - keep the rule-based value.
            baseline = self._deterministic_confidence(primary_issue, data_completeness)
            if abs(confidence - baseline) > LLM_CONFIDENCE_TOLERANCE:
                print(
                    f"[LLMClient] LLM confidence {confidence:.2f} out of tolerance "
                    f"around baseline {baseline:.2f}, clamping"
                )
                confidence = baseline
            return round(confidence, 2)
        except Exception as e:
            print(f"[LLMClient] LLM call failed: {e}, using deterministic fallback")
            return self._deterministic_confidence(primary_issue, data_completeness)

    def generate_explanation(self, case_data: dict) -> Optional[str]:
        """Generate a natural language explanation for a case (optional enhancement)."""
        if self.provider == "deterministic":
            return None

        prompt = f"""Summarize this e-commerce dispute resolution in one sentence:
Issue: {case_data.get('primary_issue', 'unknown')}
Action: {case_data.get('action', 'unknown')}
Refund: {case_data.get('refund', 0)} BRL"""

        try:
            response = self.client.chat.completions.create(
                model=LLM_MODEL_NAME,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.3,
                max_tokens=100,
            )
            return response.choices[0].message.content.strip()
        except Exception:
            return None
