"""Stage 1 task specification clarification and extraction."""

from cadflow.spec.clarifier import ClarificationResult, clarify_spec
from cadflow.spec.extractor import extract_spec_from_prompt

__all__ = ["ClarificationResult", "clarify_spec", "extract_spec_from_prompt"]
