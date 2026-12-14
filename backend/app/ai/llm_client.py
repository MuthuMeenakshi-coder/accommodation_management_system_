"""Optional LLM client (Gemini / OpenAI-compatible) with automatic graceful fallback."""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from typing import Any

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class LLMConfig:
    provider: str  # "gemini" | "openai"
    api_key: str
    model: str
    base_url: str


def resolve_llm_config() -> LLMConfig | None:
    """Resolve configured external AI provider and credentials, or None if disabled/unconfigured."""
    provider_pref = (settings.AI_PROVIDER or "auto").strip().lower()
    if provider_pref == "none":
        return None

    generic_key = settings.AI_API_KEY.get_secret_value().strip() if settings.AI_API_KEY else ""
    gemini_key = settings.GEMINI_API_KEY.get_secret_value().strip() if settings.GEMINI_API_KEY else ""
    openai_key = settings.OPENAI_API_KEY.get_secret_value().strip() if settings.OPENAI_API_KEY else ""
    custom_base = settings.AI_BASE_URL.strip().rstrip("/")
    model_override = settings.AI_MODEL.strip()

    if provider_pref == "gemini" or (
        provider_pref == "auto" and (gemini_key or generic_key.startswith("AIza"))
    ):
        key = gemini_key or generic_key
        if not key:
            return None
        return LLMConfig(
            provider="gemini",
            api_key=key,
            model=model_override or "gemini-2.5-flash",
            base_url=custom_base or "https://generativelanguage.googleapis.com/v1beta",
        )

    if provider_pref == "openai" or (
        provider_pref == "auto" and (openai_key or generic_key or custom_base)
    ):
        key = openai_key or generic_key
        if not key and not custom_base:
            return None
        return LLMConfig(
            provider="openai",
            api_key=key,
            model=model_override or "gpt-4o-mini",
            base_url=custom_base or "https://api.openai.com/v1",
        )

    return None


def _extract_json_object(raw_text: str) -> dict[str, Any] | None:
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.IGNORECASE | re.DOTALL).strip()
    try:
        parsed = json.loads(cleaned)
        return parsed if isinstance(parsed, dict) else None
    except ValueError:
        match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
        if not match:
            return None
        try:
            parsed = json.loads(match.group(0))
            return parsed if isinstance(parsed, dict) else None
        except ValueError:
            return None


def _request_llm_content(
    config: LLMConfig,
    system_prompt: str,
    user_prompt: str,
    *,
    expect_json: bool,
) -> str:
    timeout = float(settings.AI_TIMEOUT_SECONDS)

    if config.provider == "gemini":
        url = f"{config.base_url}/models/{config.model}:generateContent"
        generation_config: dict[str, Any] = {"temperature": 0.1}
        if expect_json:
            generation_config["responseMimeType"] = "application/json"
        payload: dict[str, Any] = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": generation_config,
        }
        response = httpx.post(
            url,
            params={"key": config.api_key},
            json=payload,
            timeout=timeout,
        )
        response.raise_for_status()
        data = response.json()
        candidates = data.get("candidates") or []
        parts = ((candidates[0].get("content") or {}).get("parts") or []) if candidates else []
        text = "".join(str(p.get("text") or "") for p in parts).strip()
        if not text:
            raise ValueError("Empty Gemini response.")
        return text

    # OpenAI-compatible chat completions endpoint
    url = f"{config.base_url}/chat/completions"
    headers: dict[str, str] = {"Content-Type": "application/json"}
    if config.api_key:
        headers["Authorization"] = f"Bearer {config.api_key}"
    payload = {
        "model": config.model,
        "temperature": 0.1,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    if expect_json:
        payload["response_format"] = {"type": "json_object"}
    response = httpx.post(url, headers=headers, json=payload, timeout=timeout)
    response.raise_for_status()
    data = response.json()
    choices = data.get("choices") or []
    message = (choices[0].get("message") or {}) if choices else {}
    text = str(message.get("content") or "").strip()
    if not text:
        raise ValueError("Empty LLM completion.")
    return text


def call_llm_json(system_prompt: str, user_prompt: str) -> tuple[dict[str, Any] | None, str | None, str]:
    """Call configured LLM expecting JSON; gracefully return (None, model, reason) on unavailability."""
    config = resolve_llm_config()
    if config is None:
        return None, None, "rule_based"

    try:
        raw = _request_llm_content(config, system_prompt, user_prompt, expect_json=True)
        parsed = _extract_json_object(raw)
        if parsed is None:
            logger.warning("LLM returned unparseable JSON; falling back to rule-based engine.")
            return None, config.model, "rule_based_fallback"
        return parsed, config.model, "llm"
    except (httpx.HTTPError, ValueError, KeyError, IndexError) as exc:
        logger.warning("LLM request failed (%s); falling back to rule-based engine.", exc)
        return None, config.model, "rule_based_fallback"


def call_llm_text(system_prompt: str, user_prompt: str) -> tuple[str | None, str | None, str]:
    """Call configured LLM for concise text insight; gracefully fall back on unavailability."""
    config = resolve_llm_config()
    if config is None:
        return None, None, "rule_based"

    try:
        text = _request_llm_content(config, system_prompt, user_prompt, expect_json=False)
        return text, config.model, "llm"
    except (httpx.HTTPError, ValueError, KeyError, IndexError) as exc:
        logger.warning("LLM text request failed (%s); falling back to deterministic summary.", exc)
        return None, config.model, "rule_based_fallback"
