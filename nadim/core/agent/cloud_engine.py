"""
core/agent/cloud_engine.py — Cloud LLM Inference Engine for Project Nadim.

Supports:
- Google Gemini API via official `google-genai` SDK (default: gemini-2.5-flash / gemini-2.5-pro)
- OpenAI API (gpt-4o, gpt-4o-mini)
- Direct HTTP fallback with standard Bearer token
- Loads environment variables from workspace .env
"""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


def load_dotenv_if_present() -> None:
    """Load key-value pairs from .env in workspace root or home dir."""
    candidates = [
        Path.cwd() / ".env",
        Path.cwd().parent / ".env",
        Path.home() / ".nadim" / ".env",
    ]
    for p in candidates:
        if p.is_file():
            try:
                for line in p.read_text(encoding="utf-8").splitlines():
                    line = line.strip()
                    if line and not line.startswith("#") and "=" in line:
                        k, v = line.split("=", 1)
                        k = k.strip()
                        v = v.strip().strip("'\"")
                        if k not in os.environ:
                            os.environ[k] = v
                logger.info("Loaded environment variables from %s", p)
                break
            except Exception as e:
                logger.debug("Failed reading .env file %s: %s", p, e)


class CloudInferenceClient:
    """Cloud-native LLM engine supporting Gemini and OpenAI."""

    def __init__(
        self,
        provider: str = "gemini",
        model: Optional[str] = None,
        api_key: Optional[str] = None,
    ) -> None:
        load_dotenv_if_present()
        self.provider = provider.lower()
        self.api_key = (
            api_key
            or os.environ.get("GEMINI_API_KEY")
            or os.environ.get("GOOGLE_API_KEY")
            or os.environ.get("OPENAI_API_KEY")
        )
        self.model = model or ("gemini-2.5-flash" if "gemini" in self.provider else "gpt-4o-mini")
        self._gemini_client = None
        self._init_client()

    def _init_client(self) -> None:
        if not self.api_key:
            logger.info("No cloud API key found in environment (GEMINI_API_KEY or OPENAI_API_KEY).")
            return

        if "gemini" in self.provider or os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY"):
            try:
                from google import genai
                self._gemini_client = genai.Client(api_key=self.api_key)
                logger.info("Initialized Google GenAI Cloud Client with model %s", self.model)
            except Exception as ex:
                logger.warning("Could not initialize google-genai client: %s", ex)
                self._gemini_client = None

    def generate(
        self,
        prompt: str,
        system_instruction: Optional[str] = None,
        temperature: float = 0.7,
    ) -> Optional[str]:
        """Generate response via cloud API."""
        if not self.api_key:
            return None

        # 1. Google Gemini via SDK
        if self._gemini_client is not None:
            try:
                from google.genai import types

                config = types.GenerateContentConfig(
                    temperature=temperature,
                    system_instruction=system_instruction,
                )
                response = self._gemini_client.models.generate_content(
                    model=self.model,
                    contents=prompt,
                    config=config,
                )
                if response and response.text:
                    return response.text.strip()
            except Exception as ex:
                logger.error("Gemini API call failed: %s", ex)

        # 2. OpenAI / HTTP fallback
        openai_key = os.environ.get("OPENAI_API_KEY") or self.api_key
        if openai_key and openai_key.startswith("sk-"):
            try:
                import httpx
                headers = {
                    "Authorization": f"Bearer {openai_key}",
                    "Content-Type": "application/json",
                }
                messages = []
                if system_instruction:
                    messages.append({"role": "system", "content": system_instruction})
                messages.append({"role": "user", "content": prompt})

                payload = {
                    "model": "gpt-4o-mini",
                    "messages": messages,
                    "temperature": temperature,
                }
                with httpx.Client(timeout=20.0) as client:
                    resp = client.post("https://api.openai.com/v1/chat/completions", headers=headers, json=payload)
                    if resp.status_code == 200:
                        data = resp.json()
                        return data["choices"][0]["message"]["content"].strip()
            except Exception as ex:
                logger.error("OpenAI API call failed: %s", ex)

        return None
