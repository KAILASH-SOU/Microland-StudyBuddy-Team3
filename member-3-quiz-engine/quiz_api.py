"""FastAPI router and standalone app for Member 3: Quiz Generation, Grading & Results Handoff."""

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
    from llm_client import has_llm_api_key
    from models import GenerateQuizRequest, GradeQuizRequest
    from quiz_generator import generate_quiz
    from quiz_grader import build_quiz_attempt, persist_attempt
else:
    from .llm_client import has_llm_api_key
    from .models import GenerateQuizRequest, GradeQuizRequest
    from .quiz_generator import generate_quiz
    from .quiz_grader import build_quiz_attempt, persist_attempt


router = APIRouter(prefix="/api/quiz", tags=["quiz"])

# Server-side stores: keep answer keys private during quiz & allow refresh recovery of completed attempts.
_STORE_LOCK = Lock()
_QUIZ_ANSWER_STORE: dict[str, dict[str, Any]] = {}
_COMPLETED_ATTEMPT_STORE: dict[str, dict[str, Any]] = {}
_ATTEMPTS_BY_ID_STORE: dict[str, dict[str, Any]] = {}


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
    """Return service health and whether a server-side AI API key is configured."""
    has_key = has_llm_api_key()
    return {
        "status": "ok",
        "hasEnvApiKey": has_key,
        "hasEnvGeminiKey": has_key,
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
        provider=payload.provider,
        model=payload.model,
        base_url=payload.baseUrl,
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
        "MODEL_NOT_FOUND": 400,
        "MISSING_API_KEY": 400,
        "INVALID_API_KEY": 401,
        "RATE_LIMIT": 429,
        "TIMEOUT": 504,
        "API_ERROR": 502,
        "INVALID_LLM_OUTPUT": 502,
    }
    return JSONResponse(status_code=status_map.get(code, 500), content=result)


@router.post("/grade")
def grade_quiz_endpoint(payload: GradeQuizRequest) -> JSONResponse:
    """
    Grade student answers using the server-side answer key, persist via Member 5,
    and prevent duplicate attempt creation.
    """
    quiz_id = (payload.quiz_id or (payload.quiz.quiz_id if payload.quiz else None) or "").strip()

    with _STORE_LOCK:
        existing_attempt = _COMPLETED_ATTEMPT_STORE.get(quiz_id) if quiz_id else None
        stored_quiz = _QUIZ_ANSWER_STORE.get(quiz_id) if quiz_id else None

    if existing_attempt is not None:
        attempt = dict(existing_attempt)
        if payload.persist and not attempt.get("persisted"):
            save_res = persist_attempt(attempt, progress_api_url=payload.progressApiUrl)
            attempt["persisted"] = save_res["saved"]
            attempt["saveError"] = save_res.get("error")
            with _STORE_LOCK:
                _COMPLETED_ATTEMPT_STORE[quiz_id] = attempt
                _ATTEMPTS_BY_ID_STORE[attempt["id"]] = attempt
        return JSONResponse(status_code=200, content=attempt)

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
        quiz_id=quiz_id or quiz_dict.get("quiz_id"),
        started_at=payload.startedAt,
    )

    if payload.persist:
        save_res = persist_attempt(attempt, progress_api_url=payload.progressApiUrl)
        attempt["persisted"] = save_res["saved"]
        attempt["saveError"] = save_res.get("error")
    else:
        attempt["persisted"] = False
        attempt["saveError"] = None

    with _STORE_LOCK:
        if quiz_id:
            _COMPLETED_ATTEMPT_STORE[quiz_id] = attempt
        _ATTEMPTS_BY_ID_STORE[attempt["id"]] = attempt

    return JSONResponse(status_code=200, content=attempt)


@router.get("/attempts/{attempt_id}")
def get_completed_attempt(attempt_id: str) -> JSONResponse:
    """Retrieve a completed QuizAttempt by ID so Results survives a page refresh."""
    with _STORE_LOCK:
        attempt = _ATTEMPTS_BY_ID_STORE.get(attempt_id.strip())
    if attempt is None:
        return JSONResponse(
            status_code=404,
            content={"ok": False, "error": "Quiz attempt not found."},
        )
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
