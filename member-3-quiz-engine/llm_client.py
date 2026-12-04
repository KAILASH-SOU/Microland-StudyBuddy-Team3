"""Stateless Gemini REST client with optional UI-provided API key and easy mocking."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import requests
from dotenv import load_dotenv


DEFAULT_GEMINI_MODEL = "gemini-2.5-flash"
GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"

_REPO_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(_REPO_ROOT / ".env")
load_dotenv()


class LLMClientError(Exception):
    """User-safe error raised when calling the Gemini API fails (never includes API keys)."""

    def __init__(self, message: str, code: str = "LLM_ERROR") -> None:
        super().__init__(message)
        self.message = message
        self.code = code


def resolve_gemini_api_key(api_key: str | None = None) -> str | None:
    """Resolve Gemini API key: explicit UI key overrides GEMINI_API_KEY / GOOGLE_API_KEY."""
    if api_key and api_key.strip():
        return api_key.strip()
    env_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    if env_key and env_key.strip():
        return env_key.strip()
    return None


def has_gemini_api_key(api_key: str | None = None) -> bool:
    """Return True if a Gemini API key is configured from UI input or environment."""
    return resolve_gemini_api_key(api_key) is not None


class GeminiClient:
    """Simple, mockable LLM client wrapper for Gemini."""

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        timeout_seconds: int = 30,
    ) -> None:
        self._api_key = api_key
        self.model = (model or os.getenv("GEMINI_MODEL") or DEFAULT_GEMINI_MODEL).strip()
        self.timeout_seconds = timeout_seconds

    def generate(self, system_prompt: str, user_prompt: str) -> str:
        """Send prompts to Gemini and return raw text output."""
        return call_gemini(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            api_key=self._api_key,
            model=self.model,
            timeout_seconds=self.timeout_seconds,
        )


def call_gemini(
    system_prompt: str,
    user_prompt: str,
    api_key: str | None = None,
    model: str | None = None,
    timeout_seconds: int = 30,
) -> str:
    """Call Gemini generateContent REST API and return raw JSON text."""
    resolved_key = resolve_gemini_api_key(api_key)
    if not resolved_key:
        raise LLMClientError(
            "No Gemini API key provided. Enter a key in the UI or set GEMINI_API_KEY in .env.",
            code="MISSING_API_KEY",
        )

    chosen_model = (model or os.getenv("GEMINI_MODEL") or DEFAULT_GEMINI_MODEL).strip()
    url = f"{GEMINI_API_BASE}/{chosen_model}:generateContent"

    payload: dict[str, Any] = {
        "system_instruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
        "generationConfig": {
            "temperature": 0.2,
            "responseMimeType": "application/json",
        },
    }

    try:
        response = requests.post(
            url,
            headers={
                "Content-Type": "application/json",
                "x-goog-api-key": resolved_key,
            },
            json=payload,
            timeout=timeout_seconds,
        )
    except requests.Timeout as exc:
        raise LLMClientError(
            "Gemini request timed out. Please try again.",
            code="TIMEOUT",
        ) from exc
    except requests.RequestException as exc:
        raise LLMClientError(
            "Could not reach the Gemini API. Check your internet connection or use Offline Demo Mode.",
            code="NETWORK_ERROR",
        ) from exc

    if response.status_code in (401, 403):
        raise LLMClientError(
            "Gemini rejected the API key. Please check your key and try again.",
            code="INVALID_API_KEY",
        )
    if response.status_code == 429:
        raise LLMClientError(
            "Gemini rate limit reached. Wait a moment and retry, or use Offline Demo Mode.",
            code="RATE_LIMIT",
        )
    if response.status_code >= 400:
        detail = ""
        try:
            err_json = response.json()
            detail = str(err_json.get("error", {}).get("message", ""))
        except ValueError:
            detail = ""
        # Guard against accidentally echoing any key-like token.
        if resolved_key in detail:
            detail = "Request rejected by Gemini API."
        raise LLMClientError(
            f"Gemini API error ({response.status_code}): {detail or 'Unexpected error.'}",
            code="API_ERROR",
        )

    try:
        data = response.json()
        candidates = data.get("candidates") or []
        parts = candidates[0]["content"]["parts"]
        text = "".join(part.get("text", "") for part in parts if isinstance(part, dict))
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise LLMClientError(
            "Gemini returned an unexpected response structure.",
            code="MALFORMED_API_RESPONSE",
        ) from exc

    if not text.strip():
        raise LLMClientError(
            "Gemini returned an empty response.",
            code="EMPTY_RESPONSE",
        )
    return text
