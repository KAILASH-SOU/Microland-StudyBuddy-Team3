"""FastAPI router and standalone app for Member 3: Quiz Generation & Grading."""

from __future__ import annotations

from pathlib import Path
import sys
from threading import Lock
from typing import Any

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

if __package__ in (None, ""):
    _MODULE_DIR = Path(__file__).resolve().parent
    if str(_MODULE_DIR) not in sys.path:
        sys.path.insert(0, str(_MODULE_DIR))
    from llm_client import has_gemini_api_key
    from models import GenerateQuizRequest, GradeQuizRequest
    from quiz_generator import generate_quiz
    from quiz_grader import build_quiz_attempt
else:
    from .llm_client import has_gemini_api_key
    from .models import GenerateQuizRequest, GradeQuizRequest
    from .quiz_generator import generate_quiz
    from .quiz_grader import build_quiz_attempt


router = APIRouter(prefix="/api/quiz", tags=["quiz"])

# Server-side private store: keeps correct_answer, explanation, and source_evidence out of the browser.
_STORE_LOCK = Lock()
_QUIZ_ANSWER_STORE: dict[str, dict[str, Any]] = {}
_COMPLETED_ATTEMPT_STORE: dict[str, dict[str, Any]] = {}


def sanitize_quiz_for_client(full_quiz: dict[str, Any]) -> dict[str, Any]:
    """Return a copy of the quiz with answer keys, explanations, and evidence removed."""
    public_questions = [
        {
            "question_id": q["question_id"],
            "question": q["question"],
            "question_type": q["question_type"],
            "options": list(q["options"]),
            "topic": q["topic"],
            "difficulty": q["difficulty"],
        }
        for q in full_quiz["questions"]
    ]
    return {
        "quiz_id": full_quiz["quiz_id"],
        "note_id": full_quiz["note_id"],
        "settings": dict(full_quiz["settings"]),
        "questions": public_questions,
    }


@router.get("/health")
def quiz_health() -> dict[str, object]:
    """Return service health and whether a server-side Gemini key is configured."""
    return {
        "status": "ok",
        "hasEnvGeminiKey": has_gemini_api_key(),
    }


@router.post("/generate")
def generate_quiz_endpoint(payload: GenerateQuizRequest) -> JSONResponse:
    """Generate, validate, store answer keys privately, and return sanitized questions."""
    result = generate_quiz(
        note_text=payload.note_text,
        number_of_questions=payload.number_of_questions,
        difficulty=payload.difficulty,
        question_type=payload.question_type,
        note_id=payload.note_id,
        note_title=payload.note_title,
        time_limit_seconds=payload.time_limit_seconds,
        api_key=payload.apiKey,
        model=payload.model,
        allow_offline_fallback=payload.allowOfflineFallback,
    )
    if result.get("ok"):
        full_quiz = result["quiz"]
        with _STORE_LOCK:
            _QUIZ_ANSWER_STORE[full_quiz["quiz_id"]] = full_quiz
        public_response = {
            "ok": True,
            "mode": result.get("mode", "gemini"),
            "quiz": sanitize_quiz_for_client(full_quiz),
        }
        if result.get("warning"):
            public_response["warning"] = result["warning"]
        return JSONResponse(status_code=200, content=public_response)

    code = result.get("code", "ERROR")
    status_map = {
        "INSUFFICIENT_SOURCE": 422,
        "INVALID_CONFIG": 400,
        "MISSING_API_KEY": 400,
        "INVALID_API_KEY": 401,
        "RATE_LIMIT": 429,
        "TIMEOUT": 504,
        "INVALID_LLM_OUTPUT": 502,
    }
    return JSONResponse(status_code=status_map.get(code, 500), content=result)


@router.post("/grade")
def grade_quiz_endpoint(payload: GradeQuizRequest) -> JSONResponse:
    """Grade student answers using the server-side answer key and prevent duplicate attempts."""
    quiz_id = (payload.quiz_id or (payload.quiz.quiz_id if payload.quiz else None) or "").strip()

    with _STORE_LOCK:
        if quiz_id and quiz_id in _COMPLETED_ATTEMPT_STORE:
            return JSONResponse(status_code=200, content=_COMPLETED_ATTEMPT_STORE[quiz_id])

        stored_quiz = _QUIZ_ANSWER_STORE.get(quiz_id) if quiz_id else None

    if stored_quiz is not None:
        quiz_dict = stored_quiz
    elif payload.quiz is not None:
        quiz_dict = payload.quiz.model_dump()
    else:
        return JSONResponse(
            status_code=404,
            content={
                "ok": False,
                "code": "QUIZ_NOT_FOUND",
                "error": "Quiz session expired or not found on server. Please generate a new quiz.",
            },
        )

    attempt = build_quiz_attempt(
        note=payload.note.model_dump(),
        config=quiz_dict["settings"],
        questions=quiz_dict["questions"],
        user_answers=payload.userAnswers,
    )

    if quiz_id:
        with _STORE_LOCK:
            _COMPLETED_ATTEMPT_STORE[quiz_id] = attempt

    return JSONResponse(status_code=200, content=attempt)


def create_app() -> FastAPI:
    """Create a standalone FastAPI instance exposing the quiz router."""
    application = FastAPI(title="StudyBuddy Quiz Engine API", version="1.0.0")
    application.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    application.include_router(router)
    return application


app = create_app()
