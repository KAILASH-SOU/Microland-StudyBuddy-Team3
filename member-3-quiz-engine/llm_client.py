"""Provider-agnostic LLM client supporting Groq, OpenAI, Gemini, and Custom OpenAI-compatible APIs."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import requests
from dotenv import load_dotenv


DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"
GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"

PROVIDER_DEFAULTS: dict[str, dict[str, str]] = {
    "groq": {
        "label": "Groq",
        "base_url": "https://api.groq.com/openai/v1/chat/completions",
        "default_model": "llama-3.3-70b-versatile",
    },
    "openai": {
        "label": "OpenAI",
        "base_url": "https://api.openai.com/v1/chat/completions",
        "default_model": "gpt-4o-mini",
    },
    "gemini": {
        "label": "Google Gemini",
        "base_url": GEMINI_API_BASE,
        "default_model": DEFAULT_GEMINI_MODEL,
    },
    "custom": {
        "label": "Custom (OpenAI-compatible)",
        "base_url": "",
        "default_model": "",
    },
}

_REPO_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(_REPO_ROOT / ".env")
load_dotenv()


class LLMClientError(Exception):
    """User-safe error raised when calling an LLM API fails (never includes API keys)."""

    def __init__(self, message: str, code: str = "LLM_ERROR") -> None:
        super().__init__(message)
        self.message = message
        self.code = code


def infer_provider_from_key(api_key: str | None) -> str | None:
    """Guess provider from common API key prefixes when not explicitly set."""
    key = (api_key or "").strip()
    if not key:
        return None
    if key.startswith("gsk_"):
        return "groq"
    if key.startswith("AIza"):
        return "gemini"
    if key.startswith("sk-"):
        return "openai"
    return None


def resolve_llm_api_key(
    api_key: str | None = None,
    provider: str | None = None,
) -> str | None:
    """Resolve API key: explicit UI key overrides provider/generic environment variables."""
    if api_key and api_key.strip():
        return api_key.strip()

    chosen_provider = (provider or os.getenv("LLM_PROVIDER") or "").strip().lower()
    env_candidates = ["LLM_API_KEY"]
    if chosen_provider == "groq":
        env_candidates.append("GROQ_API_KEY")
    elif chosen_provider == "openai":
        env_candidates.append("OPENAI_API_KEY")
    elif chosen_provider == "gemini":
        env_candidates.extend(["GEMINI_API_KEY", "GOOGLE_API_KEY"])
    else:
        env_candidates.extend(["GROQ_API_KEY", "OPENAI_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY"])

    for var_name in env_candidates:
        val = os.getenv(var_name)
        if val and val.strip():
            return val.strip()
    return None


def resolve_gemini_api_key(api_key: str | None = None) -> str | None:
    """Backwards-compatible alias for resolving an API key."""
    if api_key and api_key.strip():
        return api_key.strip()
    for var_name in ("LLM_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY", "GROQ_API_KEY", "OPENAI_API_KEY"):
        val = os.getenv(var_name)
        if val and val.strip():
            return val.strip()
    return None


def has_llm_api_key(api_key: str | None = None, provider: str | None = None) -> bool:
    """Return True if an API key is configured from UI input or environment."""
    return resolve_llm_api_key(api_key=api_key, provider=provider) is not None


def has_gemini_api_key(api_key: str | None = None) -> bool:
    """Backwards-compatible check for whether any LLM API key is available."""
    return resolve_gemini_api_key(api_key) is not None


def resolve_llm_config(
    api_key: str | None = None,
    provider: str | None = None,
    model: str | None = None,
    base_url: str | None = None,
) -> dict[str, str]:
    """Resolve provider, api_key, model, and base_url from arguments and environment."""
    resolved_key = resolve_llm_api_key(api_key=api_key, provider=provider) or ""
    chosen_provider = (provider or os.getenv("LLM_PROVIDER") or "").strip().lower()

    if not chosen_provider or chosen_provider == "auto":
        inferred = infer_provider_from_key(resolved_key)
        if inferred:
            chosen_provider = inferred
        elif os.getenv("GROQ_API_KEY"):
            chosen_provider = "groq"
        elif os.getenv("OPENAI_API_KEY"):
            chosen_provider = "openai"
        elif os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY"):
            chosen_provider = "gemini"
        else:
            chosen_provider = "groq"

    if chosen_provider not in PROVIDER_DEFAULTS:
        chosen_provider = "custom"

    defaults = PROVIDER_DEFAULTS[chosen_provider]
    chosen_model = (
        (model or "").strip()
        or (os.getenv("LLM_MODEL") or "").strip()
        or (os.getenv("GEMINI_MODEL") or "").strip()
        or defaults["default_model"]
    )
    chosen_base_url = (
        (base_url or "").strip()
        or (os.getenv("LLM_BASE_URL") or "").strip()
        or defaults["base_url"]
    )

    return {
        "provider": chosen_provider,
        "api_key": resolved_key,
        "model": chosen_model,
        "base_url": chosen_base_url,
    }


def _models_url_from_chat_url(endpoint_url: str) -> str:
    clean = endpoint_url.strip().rstrip("/")
    if clean.endswith("/chat/completions"):
        return clean[: -len("/chat/completions")] + "/models"
    if clean.endswith("/models"):
        return clean
    return f"{clean}/models"


def _is_chat_candidate_model(model_id: str) -> bool:
    low = model_id.lower()
    blocked_terms = ("whisper", "tts", "guard", "embed", "moderation", "dall-e", "realtime", "audio")
    return not any(term in low for term in blocked_terms)


def list_available_models(
    api_key: str | None = None,
    provider: str | None = None,
    base_url: str | None = None,
    timeout_seconds: int = 10,
) -> list[str]:
    """Query the provider's /models endpoint and return chat-capable model IDs."""
    cfg = resolve_llm_config(api_key=api_key, provider=provider, base_url=base_url)
    resolved_key = cfg["api_key"]
    if not resolved_key:
        return []

    if cfg["provider"] == "gemini":
        try:
            resp = requests.get(
                GEMINI_API_BASE,
                headers={"x-goog-api-key": resolved_key},
                timeout=timeout_seconds,
            )
            if resp.status_code != 200:
                return []
            models_raw = resp.json().get("models") or []
            results: list[str] = []
            for item in models_raw:
                methods = item.get("supportedGenerationMethods") or []
                name = str(item.get("name") or "")
                if "generateContent" in methods and name.startswith("models/"):
                    results.append(name[len("models/") :])
            return results
        except (requests.RequestException, ValueError):
            return []

    if not cfg["base_url"]:
        return []
    models_url = _models_url_from_chat_url(cfg["base_url"])
    try:
        resp = requests.get(
            models_url,
            headers={"Authorization": f"Bearer {resolved_key}"},
            timeout=timeout_seconds,
        )
        if resp.status_code != 200:
            return []
        data = resp.json().get("data") or []
        ids = [str(item.get("id") or "").strip() for item in data if isinstance(item, dict)]
        chat_ids = [m for m in ids if m and _is_chat_candidate_model(m)]
        return chat_ids or [m for m in ids if m]
    except (requests.RequestException, ValueError):
        return []


def _safe_error_detail(response: requests.Response, secret_key: str) -> str:
    detail = ""
    try:
        err_json = response.json()
        err_obj = err_json.get("error")
        if isinstance(err_obj, dict):
            detail = str(err_obj.get("message", ""))
        elif err_obj:
            detail = str(err_obj)
    except ValueError:
        detail = ""
    if secret_key and secret_key in detail:
        return "Request rejected by AI provider."
    return detail


def _call_openai_compatible(
    system_prompt: str,
    user_prompt: str,
    *,
    api_key: str,
    model: str,
    endpoint_url: str,
    provider_label: str,
    timeout_seconds: int = 30,
) -> str:
    """Call Groq, OpenAI, or any OpenAI-compatible /chat/completions endpoint."""
    if not endpoint_url:
        raise LLMClientError(
            "Custom provider requires a valid API Base URL (e.g. https://.../v1/chat/completions).",
            code="INVALID_CONFIG",
        )
    if not model:
        raise LLMClientError(
            f"Please enter a model name for {provider_label}.",
            code="INVALID_CONFIG",
        )

    url = endpoint_url.rstrip("/")
    if not url.endswith("/chat/completions"):
        url = f"{url}/chat/completions"

    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
    }
    base_payload: dict[str, Any] = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.2,
    }

    # Try JSON mode first; if a specific model/provider rejects response_format, retry without it.
    for use_json_mode in (True, False):
        payload = dict(base_payload)
        if use_json_mode:
            payload["response_format"] = {"type": "json_object"}

        try:
            response = requests.post(
                url,
                headers=headers,
                json=payload,
                timeout=timeout_seconds,
            )
        except requests.Timeout as exc:
            raise LLMClientError(
                f"{provider_label} request timed out. Please try again.",
                code="TIMEOUT",
            ) from exc
        except requests.RequestException as exc:
            raise LLMClientError(
                f"Could not reach {provider_label}. Check your internet connection or use Offline Demo Mode.",
                code="NETWORK_ERROR",
            ) from exc

        if response.status_code == 400 and use_json_mode:
            detail = _safe_error_detail(response, api_key).lower()
            if "response_format" in detail or "json" in detail:
                continue

        if response.status_code in (401, 403):
            raise LLMClientError(
                f"{provider_label} rejected the API key. Please check your key and try again.",
                code="INVALID_API_KEY",
            )
        if response.status_code == 429:
            raise LLMClientError(
                f"{provider_label} rate limit reached. Wait a moment and retry, or use Offline Demo Mode.",
                code="RATE_LIMIT",
            )
        if response.status_code == 404:
            detail = _safe_error_detail(response, api_key)
            raise LLMClientError(
                f"{provider_label} model '{model}' was not found ({detail or '404'}).",
                code="MODEL_NOT_FOUND",
            )
        if response.status_code >= 400:
            detail = _safe_error_detail(response, api_key)
            raise LLMClientError(
                f"{provider_label} API error ({response.status_code}): {detail or 'Unexpected error.'}",
                code="API_ERROR",
            )

        try:
            data = response.json()
            text = str(data["choices"][0]["message"]["content"] or "")
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise LLMClientError(
                f"{provider_label} returned an unexpected response structure.",
                code="MALFORMED_API_RESPONSE",
            ) from exc

        if not text.strip():
            raise LLMClientError(
                f"{provider_label} returned an empty response.",
                code="EMPTY_RESPONSE",
            )
        return text

    raise LLMClientError(f"{provider_label} request failed.", code="API_ERROR")


def call_gemini(
    system_prompt: str,
    user_prompt: str,
    api_key: str | None = None,
    model: str | None = None,
    timeout_seconds: int = 30,
) -> str:
    """Call Google Gemini generateContent REST API and return raw JSON text."""
    resolved_key = resolve_llm_api_key(api_key=api_key, provider="gemini")
    if not resolved_key:
        raise LLMClientError(
            "No AI API key provided. Enter your API key and model in the UI or set it in .env.",
            code="MISSING_API_KEY",
        )

    chosen_model = (
        (model or "").strip()
        or (os.getenv("LLM_MODEL") or "").strip()
        or (os.getenv("GEMINI_MODEL") or "").strip()
        or DEFAULT_GEMINI_MODEL
    )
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
    if response.status_code == 404:
        detail = _safe_error_detail(response, resolved_key)
        raise LLMClientError(
            f"Gemini model '{chosen_model}' was not found ({detail or '404'}).",
            code="MODEL_NOT_FOUND",
        )
    if response.status_code >= 400:
        detail = _safe_error_detail(response, resolved_key)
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


def call_llm(
    system_prompt: str,
    user_prompt: str,
    *,
    api_key: str | None = None,
    provider: str | None = None,
    model: str | None = None,
    base_url: str | None = None,
    timeout_seconds: int = 30,
) -> str:
    """Call whichever AI provider and model the user configured (Groq, OpenAI, Gemini, Custom)."""
    model_was_explicit = bool(
        (model or "").strip()
        or (os.getenv("LLM_MODEL") or "").strip()
        or (os.getenv("GEMINI_MODEL") or "").strip()
    )
    cfg = resolve_llm_config(
        api_key=api_key,
        provider=provider,
        model=model,
        base_url=base_url,
    )
    if not cfg["api_key"]:
        raise LLMClientError(
            "No AI API key provided. Enter your API key and model in the UI or enable Offline Demo Mode.",
            code="MISSING_API_KEY",
        )

    def _invoke(chosen_model: str) -> str:
        if cfg["provider"] == "gemini":
            return call_gemini(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                api_key=cfg["api_key"],
                model=chosen_model,
                timeout_seconds=timeout_seconds,
            )
        label = PROVIDER_DEFAULTS.get(cfg["provider"], {}).get("label", cfg["provider"].title())
        return _call_openai_compatible(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            api_key=cfg["api_key"],
            model=chosen_model,
            endpoint_url=cfg["base_url"],
            provider_label=label,
            timeout_seconds=timeout_seconds,
        )

    try:
        return _invoke(cfg["model"])
    except LLMClientError as exc:
        if exc.code != "MODEL_NOT_FOUND":
            raise

        available = list_available_models(
            api_key=cfg["api_key"],
            provider=cfg["provider"],
            base_url=cfg["base_url"],
        )
        fallback_candidates = [m for m in available if m != cfg["model"]]
        if not model_was_explicit and fallback_candidates:
            return _invoke(fallback_candidates[0])

        hint = (
            f" Available models on your key: {', '.join(available[:6])}."
            if available
            else " Please verify the Model Name in AI Settings."
        )
        raise LLMClientError(f"{exc.message}{hint}", code="MODEL_NOT_FOUND") from exc


class LLMClient:
    """Simple, mockable provider-agnostic LLM client."""

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        provider: str | None = None,
        base_url: str | None = None,
        timeout_seconds: int = 30,
    ) -> None:
        self._api_key = api_key
        self.model = model
        self.provider = provider
        self.base_url = base_url
        self.timeout_seconds = timeout_seconds

    def generate(self, system_prompt: str, user_prompt: str) -> str:
        """Send prompts to the configured AI provider and return raw text output."""
        return call_llm(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            api_key=self._api_key,
            provider=self.provider,
            model=self.model,
            base_url=self.base_url,
            timeout_seconds=self.timeout_seconds,
        )


# Backwards-compatible alias
GeminiClient = LLMClient
