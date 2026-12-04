"""Unified FastAPI backend combining Member 2, Member 3, and Member 5 APIs on port 8000."""

from __future__ import annotations

import importlib
import os
from pathlib import Path
import sys

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from app.module_loader import (  # noqa: E402
    load_member2_api,
    load_member3_api,
    load_member5_api,
)


class LLMConfigPayload(BaseModel):
    """Provider-agnostic AI config sent from the Streamlit UI."""

    provider: str = "auto"
    apiKey: str = ""
    model: str = ""
    baseUrl: str = ""


class GeminiKeyPayload(BaseModel):
    """Backwards-compatible payload for setting a Gemini API key."""

    apiKey: str = ""


def _any_llm_key_present() -> bool:
    for name in ("LLM_API_KEY", "GROQ_API_KEY", "OPENAI_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY"):
        if (os.getenv(name) or "").strip():
            return True
    return False


def create_unified_app() -> FastAPI:
    """Create one FastAPI application serving Study View, Quiz Engine, and Progress routes."""
    application = FastAPI(
        title="StudyBuddy Unified API",
        description="Unified backend for Member 2 (Study View), Member 3 (Quiz), and Member 5 (Progress).",
        version="1.0.0",
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    m2_api = load_member2_api()
    m3_api = load_member3_api()
    m5_main = load_member5_api()

    application.include_router(m2_api.app.router)
    application.include_router(m3_api.router)
    application.include_router(m5_main.app.router)

    @application.get("/api/app/health")
    def unified_health() -> dict[str, object]:
        return {
            "status": "ok",
            "modules": ["study-view", "quiz-engine", "progress-dashboard"],
            "llmConfigured": _any_llm_key_present(),
            "provider": os.getenv("LLM_PROVIDER", ""),
            "model": os.getenv("LLM_MODEL", ""),
        }

    @application.post("/api/app/llm-config")
    def set_llm_config(payload: LLMConfigPayload) -> dict[str, object]:
        """Store user-provided AI provider, model, base URL, and API key on the server."""
        provider = payload.provider.strip().lower() or "auto"
        api_key = payload.apiKey.strip()
        model = payload.model.strip()
        base_url = payload.baseUrl.strip()

        os.environ["LLM_PROVIDER"] = "" if provider == "auto" else provider
        os.environ["LLM_MODEL"] = model
        os.environ["LLM_BASE_URL"] = base_url

        if api_key:
            os.environ["LLM_API_KEY"] = api_key
        else:
            os.environ.pop("LLM_API_KEY", None)

        return {
            "configured": _any_llm_key_present(),
            "provider": os.environ["LLM_PROVIDER"] or "auto",
            "model": model,
        }

    @application.post("/api/app/gemini-key")
    def set_gemini_key(payload: GeminiKeyPayload) -> dict[str, object]:
        """Backwards-compatible endpoint forwarding to set_llm_config."""
        return set_llm_config(LLMConfigPayload(provider="auto", apiKey=payload.apiKey))

    @application.post("/api/app/models")
    def get_available_models(payload: LLMConfigPayload) -> dict[str, object]:
        """Fetch chat-capable models enabled for the user's API key."""
        m3_llm = importlib.import_module("member3_quiz_engine.llm_client")
        models = m3_llm.list_available_models(
            api_key=payload.apiKey.strip() or None,
            provider=None if payload.provider == "auto" else payload.provider,
            base_url=payload.baseUrl.strip() or None,
        )
        return {"models": models}

    return application


app = create_unified_app()
