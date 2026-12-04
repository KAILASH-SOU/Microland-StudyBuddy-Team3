"""Pure setup validation, backend communication, and UI error formatting for Quiz Setup & Runner."""

from __future__ import annotations

from typing import Any

from pydantic import ValidationError
import requests

if __package__ in (None, ""):
    from llm_client import DEFAULT_GEMINI_MODEL
    from models import DEFAULT_SECONDS_PER_QUESTION, PublicQuizSchema
    from quiz_generator import generate_quiz
    from quiz_runner import sanitize_public_questions
    from quiz_validator import validate_quiz_data
else:
    from .llm_client import DEFAULT_GEMINI_MODEL
    from .models import DEFAULT_SECONDS_PER_QUESTION, PublicQuizSchema
    from .quiz_generator import generate_quiz
    from .quiz_runner import sanitize_public_questions
    from .quiz_validator import validate_quiz_data


ALLOWED_DIFFICULTIES = ("easy", "medium", "hard")
ALLOWED_QUESTION_TYPES = ("mcq", "true_false")


def validate_quiz_setup(
    selected_note: dict[str, Any] | None,
    number_of_questions: int,
    difficulty: str,
    question_type: str,
    seconds_per_question: int = DEFAULT_SECONDS_PER_QUESTION,
) -> tuple[dict[str, Any] | None, str | None]:
    """
    Validate the selected note and Quiz Setup form values before calling the backend.

    Returns (quiz_config, error_message).
    """
    if not isinstance(selected_note, dict) or not str(selected_note.get("id") or "").strip():
        return None, "No study note is selected. Please select a note from the Notes Library first."

    note_content = str(selected_note.get("content") or "").strip()
    if not note_content:
        return None, "The selected study note has no text content. Please choose another note."

    try:
        q_count = int(number_of_questions)
    except (TypeError, ValueError):
        return None, "Number of questions must be between 5 and 10."

    if not (5 <= q_count <= 10):
        return None, "Please choose between 5 and 10 questions."

    diff = str(difficulty or "").strip().lower()
    if diff not in ALLOWED_DIFFICULTIES:
        return None, "Please choose a difficulty: Easy, Medium, or Hard."

    q_type = str(question_type or "").strip().lower()
    if q_type not in ALLOWED_QUESTION_TYPES:
        return None, "Please choose a question type: MCQ or True/False."

    try:
        per_q_seconds = max(5, int(seconds_per_question))
    except (TypeError, ValueError):
        per_q_seconds = DEFAULT_SECONDS_PER_QUESTION

    config = {
        "noteId": str(selected_note["id"]).strip(),
        "questionCount": q_count,
        "difficulty": diff,
        "questionType": q_type,
        "secondsPerQuestion": per_q_seconds,
        "timeLimitSeconds": q_count * per_q_seconds,
    }
    return config, None


def format_ui_error(result: dict[str, Any]) -> str:
    """Convert backend/generator error codes into clear student-friendly UI messages."""
    code = str(result.get("code") or "").upper()
    raw_msg = str(result.get("error") or "").strip()

    if code == "BACKEND_UNAVAILABLE":
        return (
            "The quiz backend is unavailable. Please make sure the FastAPI server is running "
            "or switch to Direct Local Python mode, then try again."
        )
    if code == "INSUFFICIENT_SOURCE":
        return raw_msg or (
            "The selected study note does not have enough information for that many questions. "
            "Try fewer questions or pick a longer note."
        )
    if code == "INVALID_LLM_OUTPUT":
        return (
            "The AI returned invalid quiz data even after retrying. "
            "Please click Start Quiz to try again."
        )
    if code == "MISSING_API_KEY":
        return (
            "No Gemini API key was provided. Paste a Gemini API key in AI Settings "
            "or enable Offline Demo Mode."
        )
    return raw_msg or "Quiz generation failed. Please try again."


def _validate_public_quiz_structure(
    quiz_payload: Any,
    expected_count: int,
    expected_type: str,
) -> dict[str, Any] | None:
    """Validate sanitized public questions returned by FastAPI (which holds answers privately)."""
    if not isinstance(quiz_payload, dict):
        return None
    try:
        validated = PublicQuizSchema.model_validate(quiz_payload)
    except ValidationError:
        return None

    questions = validated.questions
    if len(questions) != expected_count or len(questions) == 0:
        return None
    if len({q.question_id for q in questions}) != len(questions):
        return None

    for q in questions:
        if expected_type != "mixed" and q.question_type != expected_type:
            return None
        if q.question_type == "mcq" and len(q.options) != 4:
            return None
        if q.question_type == "true_false" and q.options != ["True", "False"]:
            return None
        if not q.question.strip() or not q.topic.strip():
            return None

    return validated.model_dump()


def request_quiz_generation(
    selected_note: dict[str, Any],
    config: dict[str, Any],
    *,
    api_key: str = "",
    allow_offline_fallback: bool = False,
    api_base_url: str | None = None,
    http_post: Any = None,
) -> dict[str, Any]:
    """
    Request quiz generation from FastAPI (sanitized public questions) or local Python,
    ensuring the quiz passes validation and keeping answer keys private from the runner UI.
    """
    note_text = str(selected_note.get("content") or "")
    note_id = str(selected_note.get("id") or "note-1")
    note_title = str(selected_note.get("title") or "Study Note")

    if api_base_url:
        post_fn = http_post or requests.post
        endpoint = f"{api_base_url.rstrip('/')}/api/quiz/generate"
        payload = {
            "note_id": note_id,
            "note_title": note_title,
            "note_text": note_text,
            "number_of_questions": int(config["questionCount"]),
            "difficulty": config["difficulty"],
            "question_type": config["questionType"],
            "time_limit_seconds": int(config["timeLimitSeconds"]),
            "apiKey": api_key.strip() or None,
            "model": DEFAULT_GEMINI_MODEL,
            "allowOfflineFallback": allow_offline_fallback,
        }
        try:
            response = post_fn(endpoint, json=payload, timeout=35)
        except requests.RequestException:
            return {
                "ok": False,
                "code": "BACKEND_UNAVAILABLE",
                "error": format_ui_error({"code": "BACKEND_UNAVAILABLE"}),
            }

        try:
            result = response.json()
        except ValueError:
            return {
                "ok": False,
                "code": "BACKEND_UNAVAILABLE",
                "error": "The quiz backend returned an unreadable response. Please try again.",
            }

        if response.status_code >= 500 and not result.get("code"):
            return {
                "ok": False,
                "code": "BACKEND_UNAVAILABLE",
                "error": format_ui_error({"code": "BACKEND_UNAVAILABLE"}),
            }

        if not result.get("ok"):
            return {
                "ok": False,
                "code": result.get("code", "GENERATION_FAILED"),
                "error": format_ui_error(result),
            }

        public_quiz = _validate_public_quiz_structure(
            result.get("quiz"),
            expected_count=int(config["questionCount"]),
            expected_type=config["questionType"],
        )
        if public_quiz is None:
            return {
                "ok": False,
                "code": "INVALID_LLM_OUTPUT",
                "error": format_ui_error({"code": "INVALID_LLM_OUTPUT"}),
            }

        return {
            "ok": True,
            "mode": result.get("mode", "gemini"),
            "quiz": public_quiz,
            "private_quiz": None,
            "warning": result.get("warning"),
        }

    # Direct local Python execution
    result = generate_quiz(
        note_text=note_text,
        number_of_questions=int(config["questionCount"]),
        difficulty=config["difficulty"],
        question_type=config["questionType"],
        note_id=note_id,
        note_title=note_title,
        time_limit_seconds=int(config["timeLimitSeconds"]),
        api_key=api_key.strip() or None,
        allow_offline_fallback=allow_offline_fallback,
    )

    if not result.get("ok"):
        return {
            "ok": False,
            "code": result.get("code", "GENERATION_FAILED"),
            "error": format_ui_error(result),
        }

    validation = validate_quiz_data(
        result.get("quiz"),
        note_text,
        {
            "note_id": note_id,
            "question_count": int(config["questionCount"]),
            "difficulty": config["difficulty"],
            "question_type": config["questionType"],
            "time_limit_seconds": int(config["timeLimitSeconds"]),
        },
    )
    if not validation["is_valid"] or validation["quiz"] is None:
        return {
            "ok": False,
            "code": "INVALID_LLM_OUTPUT",
            "error": format_ui_error({"code": "INVALID_LLM_OUTPUT"}),
        }

    full_quiz = validation["quiz"]
    public_quiz = {
        "quiz_id": full_quiz["quiz_id"],
        "note_id": full_quiz["note_id"],
        "settings": dict(full_quiz["settings"]),
        "questions": sanitize_public_questions(full_quiz["questions"]),
    }
    return {
        "ok": True,
        "mode": result.get("mode", "gemini"),
        "quiz": public_quiz,
        "private_quiz": full_quiz,
        "warning": result.get("warning"),
    }
