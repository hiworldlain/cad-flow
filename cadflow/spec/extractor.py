"""Optional LLM-powered natural language -> TaskSpec extractor."""

from __future__ import annotations

from cadflow.llm import LLMClient, SPEC_EXTRACTOR_SYSTEM
from cadflow.models.spec import DrawingDomain, StandardCode, TaskSpec


def extract_spec_from_prompt(
    prompt: str,
    standard: StandardCode = StandardCode.GB_T,
    domain: DrawingDomain | None = None,
    llm: LLMClient | None = None,
) -> TaskSpec:
    """Use configured LLM to transform a natural-language engineering request into a validated TaskSpec."""
    client = llm or LLMClient()
    hints = [f"Preferred standard: {standard.value}"]
    if domain is not None:
        hints.append(f"Preferred domain: {domain.value}")
    user_msg = f"User request:\n{prompt}\n\nConstraints:\n" + "\n".join(hints)
    raw = client.chat_json(SPEC_EXTRACTOR_SYSTEM, user_msg)
    return TaskSpec.model_validate(raw)
