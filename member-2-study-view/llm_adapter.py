"""LLM adapter that reuses a shared LLM service when present, or calls Gemini."""

import importlib
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable, Optional

try:
    from .models import LLMServiceError
except ImportError:
    from models import LLMServiceError

DEFAULT_GEMINI_MODEL = "gemini-2.5-flash"
GEMINI_API_URL = (
    "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
)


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


def _call_gemini_rest(prompt: str, timeout_s: int = 30) -> str:
    """Call Google Gemini REST API using stdlib urllib (no extra package required)."""
    _load_dotenv_if_present()
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise LLMServiceError(
            "GEMINI_API_KEY is not set. Add GEMINI_API_KEY to your environment or .env file."
        )

    model = os.environ.get("GEMINI_MODEL", DEFAULT_GEMINI_MODEL).strip() or DEFAULT_GEMINI_MODEL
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
                "Gemini API authentication failed. Check that GEMINI_API_KEY is valid."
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


def generate_raw_response(
    prompt: str,
    llm_client: Optional[Callable[[str], Any]] = None,
    timeout_s: int = 30,
) -> str:
    """Invoke injected/shared LLM client, or fall back to Gemini REST API."""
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

    return _call_gemini_rest(prompt, timeout_s=timeout_s)
