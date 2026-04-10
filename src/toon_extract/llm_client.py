"""HTTP client for LLM and VLM endpoints (OpenAI-compatible API format).

Replaces litellm with direct requests.post() calls to configurable endpoints.
"""

from __future__ import annotations

import json
import logging
from typing import TYPE_CHECKING

import requests

if TYPE_CHECKING:
    from .config import ExtractionConfig

logger = logging.getLogger(__name__)


def call_llm(
    system: str,
    user: str,
    config: ExtractionConfig,
    response_format: dict | None = None,
) -> str | None:
    """Text-only LLM call. POST to config.llm_endpoint.

    Returns the assistant message content string, or None on failure.
    """
    headers = {"Content-Type": "application/json"}
    if config.api_key:
        headers["Authorization"] = f"Bearer {config.api_key}"

    payload: dict = {
        "model": config.llm_model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "temperature": config.llm_temperature,
        "max_tokens": config.llm_max_tokens,
    }
    if response_format is not None:
        payload["response_format"] = response_format

    for attempt in range(config.llm_max_retries + 1):
        try:
            resp = requests.post(
                config.llm_endpoint,
                json=payload,
                headers=headers,
                timeout=config.llm_timeout,
            )
            resp.raise_for_status()
            data = resp.json()
            return data["choices"][0]["message"]["content"]
        except Exception:
            logger.warning(
                "LLM call failed (attempt %d/%d)",
                attempt + 1,
                config.llm_max_retries + 1,
                exc_info=True,
            )
    return None


def call_vlm(
    system: str,
    user_text: str,
    image_b64: str,
    config: ExtractionConfig,
    response_format: dict | None = None,
) -> str | None:
    """Vision LLM call with a base64-encoded image. POST to config.vlm_endpoint.

    Uses the OpenAI vision content format with inline base64 image data.
    Returns the assistant message content string, or None on failure.
    """
    headers = {"Content-Type": "application/json"}
    if config.api_key:
        headers["Authorization"] = f"Bearer {config.api_key}"

    messages = [
        {"role": "system", "content": system},
        {
            "role": "user",
            "content": [
                {"type": "text", "text": user_text},
                {
                    "type": "image_url",
                    "image_url": {"url": f"data:image/png;base64,{image_b64}"},
                },
            ],
        },
    ]

    payload: dict = {
        "model": config.vlm_model,
        "messages": messages,
        "temperature": config.llm_temperature,
        "max_tokens": config.llm_max_tokens,
    }
    if response_format is not None:
        payload["response_format"] = response_format

    for attempt in range(config.llm_max_retries + 1):
        try:
            resp = requests.post(
                config.vlm_endpoint,
                json=payload,
                headers=headers,
                timeout=config.llm_timeout,
            )
            resp.raise_for_status()
            data = resp.json()
            return data["choices"][0]["message"]["content"]
        except Exception:
            logger.warning(
                "VLM call failed (attempt %d/%d)",
                attempt + 1,
                config.llm_max_retries + 1,
                exc_info=True,
            )
    return None
