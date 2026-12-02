"""Pluggable OpenAI-compatible LLM / Multimodal VLM client for optional unattended CAD automation."""

from __future__ import annotations

import base64
import json
import os
import re
from pathlib import Path
from typing import Any

import httpx


class LLMClient:
    """Minimal OpenAI-compatible Chat Completions client supporting text, JSON, and vision."""

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
        vlm_model: str | None = None,
        timeout: float = 120.0,
    ) -> None:
        self.api_key = api_key or os.getenv("CADFLOW_LLM_API_KEY") or os.getenv("OPENAI_API_KEY") or ""
        self.base_url = (
            base_url or os.getenv("CADFLOW_LLM_BASE_URL") or os.getenv("OPENAI_BASE_URL") or "https://api.openai.com/v1"
        ).rstrip("/")
        self.model = model or os.getenv("CADFLOW_LLM_MODEL") or "gpt-4o"
        self.vlm_model = vlm_model or os.getenv("CADFLOW_VLM_MODEL") or self.model
        self.timeout = timeout

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key.strip())

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

    def chat(
        self,
        messages: list[dict[str, Any]],
        model: str | None = None,
        temperature: float = 0.1,
    ) -> str:
        if not self.is_configured:
            raise RuntimeError(
                "LLM API is not configured. Set CADFLOW_LLM_API_KEY (and optionally CADFLOW_LLM_BASE_URL / CADFLOW_LLM_MODEL), "
                "or run cad-flow in Coding Agent mode using skills/cad-flow/SKILL.md."
            )
        payload = {
            "model": model or self.model,
            "messages": messages,
            "temperature": temperature,
        }
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.post(f"{self.base_url}/chat/completions", headers=self._headers(), json=payload)
            resp.raise_for_status()
            data = resp.json()
        return str(data["choices"][0]["message"]["content"])

    def chat_json(self, system_prompt: str, user_prompt: str, model: str | None = None) -> dict[str, Any]:
        raw = self.chat(
            [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            model=model,
        )
        return _extract_json_block(raw)

    def chat_vision_json(
        self,
        system_prompt: str,
        user_prompt: str,
        image_paths: list[Path],
    ) -> dict[str, Any]:
        content: list[dict[str, Any]] = [{"type": "text", "text": user_prompt}]
        for img_path in image_paths:
            if not img_path.exists():
                continue
            b64 = base64.b64encode(img_path.read_bytes()).decode("ascii")
            content.append(
                {
                    "type": "image_url",
                    "image_url": {"url": f"data:image/png;base64,{b64}", "detail": "high"},
                }
            )
        raw = self.chat(
            [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": content},
            ],
            model=self.vlm_model,
        )
        return _extract_json_block(raw)


def _extract_json_block(text: str) -> dict[str, Any]:
    """Extract JSON object from raw LLM response (handles ```json fenced blocks)."""
    m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, flags=re.DOTALL)
    candidate = m.group(1) if m else text.strip()
    start = candidate.find("{")
    end = candidate.rfind("}")
    if start != -1 and end != -1:
        candidate = candidate[start : end + 1]
    return json.loads(candidate)


def extract_python_code(text: str) -> str:
    """Extract Python code block from an LLM response."""
    m = re.search(r"```(?:python|py)\s*(.*?)\s*```", text, flags=re.DOTALL)
    if m:
        return m.group(1).strip() + "\n"
    return text.strip() + "\n"
