"""LLM adapter supporting Groq, OpenAI, Gemini, Custom OpenAI-compatible APIs, or shared LLM."""

import importlib
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable, Optional

try:
    import requests
except ImportError:
    requests = None  # type: ignore

try:
    from .models import LLMServiceError
except ImportError:
    from models import LLMServiceError

DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"
GEMINI_API_URL = (
    "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
)

PROVIDER_DEFAULTS = {
    "groq": {
        "base_url": "https://api.groq.com/openai/v1/chat/completions",
        "default_model": "llama-3.3-70b-versatile",
    },
    "openai": {
        "base_url": "https://api.openai.com/v1/chat/completions",
        "default_model": "gpt-4o-mini",
    },
    "gemini": {
        "base_url": GEMINI_API_URL,
        "default_model": DEFAULT_GEMINI_MODEL,
    },
    "custom": {
        "base_url": "",
        "default_model": "",
    },
}


def _repo_root() -> Path:
    return Path(__file__).resolve().parent.parent


def _load_dotenv_if_present() -> None:
    """Load key=value pairs from repo `.env` into os.environ if not already set."""
    for env_path in (_repo_root() / ".env", Path(__file__).resolve().parent / ".env"):
        if not env_path.is_file():
            continue
        for raw_line in env_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = value


def _discover_shared_llm_callable() -> Optional[Callable[[str], str]]:
    """Attempt to reuse a shared LLM service if one is added under `shared/`."""
    root_str = str(_repo_root())
    if root_str not in sys.path:
        sys.path.insert(0, root_str)

    candidate_modules = ("shared.llm_service", "shared.llm", "shared.gemini_service")
    candidate_funcs = ("generate_json", "generate_text", "call_llm", "ask_gemini")

    for mod_name in candidate_modules:
        try:
            mod = importlib.import_module(mod_name)
        except ImportError:
            continue
        for fn_name in candidate_funcs:
            fn = getattr(mod, fn_name, None)
            if callable(fn):
                return fn
    return None


def _resolve_provider_and_key() -> tuple[str, str, str, str]:
    """Resolve (provider, api_key, model, base_url) from active environment variables."""
    _load_dotenv_if_present()
    provider = os.environ.get("LLM_PROVIDER", "").strip().lower()

    api_key = os.environ.get("LLM_API_KEY", "").strip()
    if not api_key:
        if provider == "groq":
            api_key = os.environ.get("GROQ_API_KEY", "").strip()
        elif provider == "openai":
            api_key = os.environ.get("OPENAI_API_KEY", "").strip()
        elif provider == "gemini":
            api_key = (
                os.environ.get("GEMINI_API_KEY", "").strip()
                or os.environ.get("GOOGLE_API_KEY", "").strip()
            )
        else:
            for env_name in ("GROQ_API_KEY", "OPENAI_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY"):
                val = os.environ.get(env_name, "").strip()
                if val:
                    api_key = val
                    break

    if not provider or provider == "auto":
        if api_key.startswith("gsk_"):
            provider = "groq"
        elif api_key.startswith("AIza"):
            provider = "gemini"
        elif api_key.startswith("sk-"):
            provider = "openai"
        elif os.environ.get("GROQ_API_KEY"):
            provider = "groq"
        elif os.environ.get("OPENAI_API_KEY"):
            provider = "openai"
        elif os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY"):
            provider = "gemini"
        else:
            provider = "groq"

    if provider not in PROVIDER_DEFAULTS:
        provider = "custom"

    defaults = PROVIDER_DEFAULTS[provider]
    model = (
        os.environ.get("LLM_MODEL", "").strip()
        or os.environ.get("GEMINI_MODEL", "").strip()
        or defaults["default_model"]
    )
    base_url = os.environ.get("LLM_BASE_URL", "").strip() or defaults["base_url"]
    return provider, api_key, model, base_url


def _call_openai_compatible_rest(
    prompt: str,
    *,
    api_key: str,
    model: str,
    base_url: str,
    provider_label: str,
    timeout_s: int = 30,
) -> str:
    """Call Groq, OpenAI, or custom OpenAI-compatible endpoint using stdlib urllib."""
    if not base_url:
        raise LLMServiceError(
            "Custom AI provider requires a Base URL (e.g. https://.../v1/chat/completions)."
        )
    if not model:
        raise LLMServiceError(f"Please enter a model name for {provider_label}.")

    url = base_url.rstrip("/")
    if not url.endswith("/chat/completions"):
        url = f"{url}/chat/completions"

    for use_json_mode in (True, False):
        payload: dict[str, Any] = {
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.2,
        }
        if use_json_mode:
            payload["response_format"] = {"type": "json_object"}

        if requests is not None:
            try:
                resp = requests.post(
                    url,
                    json=payload,
                    headers={
                        "Content-Type": "application/json",
                        "Authorization": f"Bearer {api_key}",
                    },
                    timeout=timeout_s,
                )
            except requests.Timeout as exc:
                raise LLMServiceError(
                    f"LLM request timed out after {timeout_s} seconds. Please retry."
                ) from exc
            except requests.RequestException as exc:
                raise LLMServiceError(
                    f"Network error while contacting {provider_label}: {exc}"
                ) from exc

            if resp.status_code == 400 and use_json_mode:
                low = resp.text.lower()
                if "response_format" in low or "json" in low:
                    continue
            if resp.status_code in (401, 403):
                raise LLMServiceError(
                    f"{provider_label} authentication failed. Check that your API key is valid."
                )
            if resp.status_code == 429:
                raise LLMServiceError(
                    f"{provider_label} rate limit exceeded. Please wait a moment and try again."
                )
            if resp.status_code >= 400:
                raise LLMServiceError(
                    f"{provider_label} API returned HTTP {resp.status_code}. {resp.text[:300]}".strip()
                )
            raw_body = resp.text
        else:
            req = urllib.request.Request(
                url,
                data=json.dumps(payload).encode("utf-8"),
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {api_key}",
                    "User-Agent": "StudyBuddy/1.0",
                },
                method="POST",
            )

            try:
                with urllib.request.urlopen(req, timeout=timeout_s) as resp:
                    raw_body = resp.read().decode("utf-8")
            except urllib.error.HTTPError as exc:
                detail = ""
                try:
                    detail = exc.read().decode("utf-8", errors="replace")[:300]
                except Exception:
                    detail = ""
                if exc.code == 400 and use_json_mode and (
                    "response_format" in detail.lower() or "json" in detail.lower()
                ):
                    continue
                if exc.code in (401, 403):
                    raise LLMServiceError(
                        f"{provider_label} authentication failed. Check that your API key is valid."
                    ) from exc
                if exc.code == 429:
                    raise LLMServiceError(
                        f"{provider_label} rate limit exceeded. Please wait a moment and try again."
                    ) from exc
                raise LLMServiceError(
                    f"{provider_label} API returned HTTP {exc.code}. {detail}".strip()
                ) from exc
            except TimeoutError as exc:
                raise LLMServiceError(
                    f"LLM request timed out after {timeout_s} seconds. Please retry."
                ) from exc
            except urllib.error.URLError as exc:
                if isinstance(exc.reason, TimeoutError):
                    raise LLMServiceError(
                        f"LLM request timed out after {timeout_s} seconds. Please retry."
                    ) from exc
                raise LLMServiceError(
                    f"Network error while contacting {provider_label}: {exc.reason}"
                ) from exc

        try:
            data = json.loads(raw_body)
            text = str(data["choices"][0]["message"]["content"] or "")
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise LLMServiceError(
                f"{provider_label} API returned an unexpected response structure."
            ) from exc

        if not text.strip():
            raise LLMServiceError(f"{provider_label} API returned empty content.")
        return text

    raise LLMServiceError(f"{provider_label} request failed.")


def _call_gemini_rest(prompt: str, api_key: str, model: str, timeout_s: int = 30) -> str:
    """Call Google Gemini REST API using stdlib urllib."""
    url = f"{GEMINI_API_URL.format(model=model)}?key={api_key}"

    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.2,
            "responseMimeType": "application/json",
        },
    }
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            raw_body = resp.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            detail = exc.read().decode("utf-8", errors="replace")[:300]
        except Exception:
            detail = ""
        if exc.code in (401, 403):
            raise LLMServiceError(
                "Gemini API authentication failed. Check that your API key is valid."
            ) from exc
        if exc.code == 429:
            raise LLMServiceError(
                "Gemini API rate limit exceeded. Please wait a moment and try again."
            ) from exc
        raise LLMServiceError(
            f"Gemini API returned HTTP {exc.code}. {detail}".strip()
        ) from exc
    except TimeoutError as exc:
        raise LLMServiceError(
            f"LLM request timed out after {timeout_s} seconds. Please retry."
        ) from exc
    except urllib.error.URLError as exc:
        if isinstance(exc.reason, TimeoutError):
            raise LLMServiceError(
                f"LLM request timed out after {timeout_s} seconds. Please retry."
            ) from exc
        raise LLMServiceError(f"Network error while contacting Gemini API: {exc.reason}") from exc

    try:
        data = json.loads(raw_body)
        candidates = data.get("candidates") or []
        parts = candidates[0]["content"]["parts"]
        text = "".join(part.get("text", "") for part in parts if isinstance(part, dict))
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise LLMServiceError("Gemini API returned an unexpected response structure.") from exc

    if not text.strip():
        raise LLMServiceError("Gemini API returned empty content.")
    return text


def _list_available_models_for_adapter(
    provider: str,
    api_key: str,
    base_url: str,
    timeout_s: int = 10,
) -> list[str]:
    """Best-effort live model discovery when a default model returns 404."""
    if not api_key or requests is None:
        return []
    try:
        if provider == "gemini":
            resp = requests.get(
                "https://generativelanguage.googleapis.com/v1beta/models",
                headers={"x-goog-api-key": api_key},
                timeout=timeout_s,
            )
            if resp.status_code != 200:
                return []
            items = resp.json().get("models") or []
            return [
                str(m["name"])[len("models/") :]
                for m in items
                if "generateContent" in (m.get("supportedGenerationMethods") or [])
                and str(m.get("name", "")).startswith("models/")
            ]

        if not base_url:
            return []
        clean = base_url.rstrip("/")
        models_url = clean[: -len("/chat/completions")] + "/models" if clean.endswith("/chat/completions") else f"{clean}/models"
        resp = requests.get(
            models_url,
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=timeout_s,
        )
        if resp.status_code != 200:
            return []
        blocked = ("whisper", "tts", "guard", "embed", "moderation", "dall-e", "realtime", "audio")
        raw_ids = [str(item.get("id") or "").strip() for item in (resp.json().get("data") or [])]
        chat_ids = [m for m in raw_ids if m and not any(b in m.lower() for b in blocked)]
        return chat_ids or [m for m in raw_ids if m]
    except Exception:
        return []


def _call_configured_llm(prompt: str, timeout_s: int = 30) -> str:
    """Route Study View AI calls to Groq, OpenAI, Gemini, or Custom OpenAI-compatible endpoint."""
    model_was_explicit = bool(
        os.environ.get("LLM_MODEL", "").strip() or os.environ.get("GEMINI_MODEL", "").strip()
    )
    provider, api_key, model, base_url = _resolve_provider_and_key()
    if not api_key:
        raise LLMServiceError(
            "AI API key is not set. Enter your API key and model name in the sidebar (or .env)."
        )

    def _invoke(chosen_model: str) -> str:
        if provider == "gemini":
            return _call_gemini_rest(prompt, api_key=api_key, model=chosen_model, timeout_s=timeout_s)
        label = provider.title() if provider != "custom" else "Custom AI"
        return _call_openai_compatible_rest(
            prompt,
            api_key=api_key,
            model=chosen_model,
            base_url=base_url,
            provider_label=label,
            timeout_s=timeout_s,
        )

    try:
        return _invoke(model)
    except LLMServiceError as exc:
        if "HTTP 404" not in str(exc):
            raise
        available = _list_available_models_for_adapter(provider, api_key, base_url)
        candidates = [m for m in available if m != model]
        if not model_was_explicit and candidates:
            return _invoke(candidates[0])
        if available:
            raise LLMServiceError(
                f"{exc} Available models on your key: {', '.join(available[:6])}."
            ) from exc
        raise


def generate_raw_response(
    prompt: str,
    llm_client: Optional[Callable[[str], Any]] = None,
    timeout_s: int = 30,
) -> str:
    """Invoke injected/shared LLM client, or call the configured AI provider REST API."""
    client = llm_client or _discover_shared_llm_callable()
    if client is not None:
        try:
            result = client(prompt)
        except LLMServiceError:
            raise
        except TimeoutError as exc:
            raise LLMServiceError("Shared LLM service timed out. Please retry.") from exc
        except Exception as exc:
            raise LLMServiceError(f"Shared LLM service error: {exc}") from exc

        if isinstance(result, dict):
            return json.dumps(result)
        if not isinstance(result, str) or not result.strip():
            raise LLMServiceError("Shared LLM service returned an empty or invalid response.")
        return result

    return _call_configured_llm(prompt, timeout_s=timeout_s)
