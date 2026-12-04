"""AI-powered quiz generation pipeline with safe 1-retry and clear error handling."""

from __future__ import annotations

from typing import Any, Callable
from uuid import uuid4

if __package__ in (None, ""):
    from llm_client import LLMClient, LLMClientError, has_llm_api_key
    from models import DEFAULT_SECONDS_PER_QUESTION, MAX_QUESTION_COUNT, MIN_QUESTION_COUNT
    from offline_fallback import generate_offline_quiz
    from prompt_builder import build_repair_prompt, build_system_prompt, build_user_prompt
    from quiz_validator import parse_quiz_json, validate_quiz_data
else:
    from .llm_client import LLMClient, LLMClientError, has_llm_api_key
    from .models import DEFAULT_SECONDS_PER_QUESTION, MAX_QUESTION_COUNT, MIN_QUESTION_COUNT
    from .offline_fallback import generate_offline_quiz
    from .prompt_builder import build_repair_prompt, build_system_prompt, build_user_prompt
    from .quiz_validator import parse_quiz_json, validate_quiz_data


LLMCallable = Callable[[str, str], str]

VALID_DIFFICULTIES = {"easy", "medium", "hard"}
VALID_QUESTION_TYPES = {"mcq", "true_false", "mixed"}
MIN_NOTE_WORDS = 6


def _error_response(
    code: str,
    message: str,
    *,
    can_retry: bool = True,
    details: list[str] | None = None,
) -> dict[str, Any]:
    """Build a consistent, UI-safe error dictionary."""
    payload: dict[str, Any] = {
        "ok": False,
        "code": code,
        "error": message,
        "canRetry": can_retry,
    }
    if details:
        payload["details"] = details[:5]
    return payload


def _validate_request_inputs(
    note_text: str,
    number_of_questions: int,
    difficulty: str,
    question_type: str,
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """Validate note text and quiz settings before contacting the LLM."""
    cleaned_note = str(note_text or "").strip()
    if not cleaned_note or len(cleaned_note.split()) < MIN_NOTE_WORDS:
        return None, _error_response(
            "INSUFFICIENT_SOURCE",
            "The selected note does not contain enough information to generate a quiz.",
            can_retry=False,
        )

    try:
        q_count = int(number_of_questions)
    except (TypeError, ValueError):
        return None, _error_response(
            "INVALID_CONFIG",
            "number_of_questions must be an integer between 5 and 10.",
            can_retry=False,
        )

    if not (MIN_QUESTION_COUNT <= q_count <= MAX_QUESTION_COUNT):
        return None, _error_response(
            "INVALID_CONFIG",
            f"number_of_questions must be between {MIN_QUESTION_COUNT} and {MAX_QUESTION_COUNT}.",
            can_retry=False,
        )

    diff = str(difficulty or "medium").lower().strip()
    if diff not in VALID_DIFFICULTIES:
        return None, _error_response(
            "INVALID_CONFIG",
            "difficulty must be 'easy', 'medium', or 'hard'.",
            can_retry=False,
        )

    q_type = str(question_type or "mcq").lower().strip()
    if q_type not in VALID_QUESTION_TYPES:
        return None, _error_response(
            "INVALID_CONFIG",
            "question_type must be 'mcq', 'true_false', or 'mixed'.",
            can_retry=False,
        )

    return {
        "note_text": cleaned_note,
        "question_count": q_count,
        "difficulty": diff,
        "question_type": q_type,
    }, None


def _resolve_llm_callable(
    llm_callable: LLMCallable | None,
    llm_client: Any,
    api_key: str | None,
    provider: str | None,
    model: str | None,
    base_url: str | None,
) -> LLMCallable:
    if llm_callable is not None:
        return llm_callable
    if llm_client is not None:
        return llm_client.generate
    return LLMClient(
        api_key=api_key,
        provider=provider,
        model=model,
        base_url=base_url,
    ).generate


def _call_llm_safely(
    caller: LLMCallable,
    system_prompt: str,
    user_prompt: str,
) -> tuple[str | None, dict[str, Any] | None]:
    """Call the LLM once and convert any API/network exception into a safe error."""
    try:
        raw_output = caller(system_prompt, user_prompt)
    except LLMClientError as exc:
        return None, _error_response(
            exc.code,
            exc.message,
            can_retry=exc.code != "INVALID_API_KEY",
        )
    except Exception:
        return None, _error_response(
            "LLM_UNAVAILABLE",
            "The AI service is currently unavailable. Please try again in a moment.",
            can_retry=True,
        )

    if raw_output is None or not str(raw_output).strip():
        return "", None
    return str(raw_output), None


def _run_one_generation_step(
    caller: LLMCallable,
    system_prompt: str,
    user_prompt: str,
    note_text: str,
    requested_settings: dict[str, Any],
    quiz_id: str,
    note_id: str,
) -> dict[str, Any]:
    """Execute one LLM call -> parse -> validate cycle without nested try/except blocks."""
    raw_output, api_error = _call_llm_safely(caller, system_prompt, user_prompt)
    if api_error is not None:
        return {"status": "fatal", "response": api_error}

    assert raw_output is not None
    parsed, _ = parse_quiz_json(raw_output)
    if parsed and parsed.get("error") == "INSUFFICIENT_SOURCE":
        msg = str(
            parsed.get(
                "message",
                "The selected note does not contain enough information for the requested quiz.",
            )
        ).strip()
        return {
            "status": "fatal",
            "response": _error_response("INSUFFICIENT_SOURCE", msg, can_retry=False),
        }

    validation = validate_quiz_data(raw_output, note_text, requested_settings)
    if validation["is_valid"] and validation["quiz"] is not None:
        validated_quiz = validation["quiz"]
        validated_quiz["quiz_id"] = quiz_id
        validated_quiz["note_id"] = note_id
        return {
            "status": "success",
            "response": {"ok": True, "mode": "llm", "quiz": validated_quiz},
        }

    return {
        "status": "validation_failed",
        "raw_output": raw_output,
        "errors": validation["errors"],
    }


def _run_offline_fallback(
    note_id: str,
    note_text: str,
    requested_settings: dict[str, Any],
    quiz_id: str,
) -> dict[str, Any]:
    """Generate and validate a deterministic quiz when no Gemini key is configured."""
    offline_payload = generate_offline_quiz(
        note_id=note_id,
        note_text=note_text,
        number_of_questions=requested_settings["question_count"],
        difficulty=requested_settings["difficulty"],
        question_type=requested_settings["question_type"],
        quiz_id=quiz_id,
        time_limit_seconds=requested_settings["time_limit_seconds"],
    )
    if offline_payload.get("insufficient_source"):
        return _error_response(
            "INSUFFICIENT_SOURCE",
            offline_payload["message"],
            can_retry=False,
        )

    validation = validate_quiz_data(offline_payload, note_text, requested_settings)
    if validation["is_valid"] and validation["quiz"] is not None:
        return {
            "ok": True,
            "mode": "offline",
            "quiz": validation["quiz"],
            "warning": "Generated in Offline Demo Mode (no AI API key provided).",
        }

    return _error_response(
        "OFFLINE_FALLBACK_FAILED",
        "Could not build an offline quiz from this note.",
        can_retry=False,
        details=validation["errors"],
    )


def generate_quiz(
    note_text: str,
    number_of_questions: int = 5,
    difficulty: str = "medium",
    question_type: str = "mcq",
    *,
    note_id: str = "note-1",
    note_title: str = "Study Note",
    time_limit_seconds: int | None = None,
    api_key: str | None = None,
    provider: str | None = None,
    model: str | None = None,
    base_url: str | None = None,
    llm_client: Any = None,
    llm_callable: LLMCallable | None = None,
    allow_offline_fallback: bool = False,
    max_retries: int = 1,
) -> dict[str, Any]:
    """
    Safe quiz generation pipeline:
    1. Validate note & settings
    2. Call LLM
    3. Parse & validate output
    4. If invalid, attempt one bounded repair retry with previous errors
    5. Return validated quiz or a clear, non-crashing error
    """
    cleaned_inputs, input_error = _validate_request_inputs(
        note_text, number_of_questions, difficulty, question_type
    )
    if input_error is not None:
        return input_error

    assert cleaned_inputs is not None
    cleaned_note = cleaned_inputs["note_text"]
    q_count = cleaned_inputs["question_count"]
    diff = cleaned_inputs["difficulty"]
    q_type = cleaned_inputs["question_type"]

    quiz_id = f"quiz-{uuid4().hex[:8]}"
    effective_time = time_limit_seconds or (q_count * DEFAULT_SECONDS_PER_QUESTION)
    requested_settings = {
        "note_id": note_id,
        "question_count": q_count,
        "difficulty": diff,
        "question_type": q_type,
        "time_limit_seconds": effective_time,
    }

    has_mock = llm_callable is not None or llm_client is not None
    if not has_mock and not has_llm_api_key(api_key, provider=provider):
        if allow_offline_fallback:
            return _run_offline_fallback(note_id, cleaned_note, requested_settings, quiz_id)
        return _error_response(
            "MISSING_API_KEY",
            (
                "No AI API key entered. Paste your API key (Groq, OpenAI, Gemini, etc.) "
                "and model name, or enable Offline Demo Mode."
            ),
            can_retry=True,
        )

    caller = _resolve_llm_callable(
        llm_callable, llm_client, api_key, provider, model, base_url
    )
    system_prompt = build_system_prompt()
    user_prompt = build_user_prompt(
        note_id=note_id,
        note_title=note_title,
        note_text=cleaned_note,
        number_of_questions=q_count,
        difficulty=diff,
        question_type=q_type,
        quiz_id=quiz_id,
        time_limit_seconds=effective_time,
    )

    total_attempts = 1 + max(0, int(max_retries))
    last_errors: list[str] = []

    for attempt_idx in range(total_attempts):
        step = _run_one_generation_step(
            caller=caller,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            note_text=cleaned_note,
            requested_settings=requested_settings,
            quiz_id=quiz_id,
            note_id=note_id,
        )
        if step["status"] in ("success", "fatal"):
            return step["response"]

        last_errors = step["errors"]
        if attempt_idx + 1 < total_attempts:
            user_prompt = build_repair_prompt(
                step["raw_output"], last_errors, q_count, q_type
            )

    return _error_response(
        "INVALID_LLM_OUTPUT",
        (
            "The AI returned quiz data that failed validation even after retrying. "
            "Please try again."
        ),
        can_retry=True,
        details=last_errors,
    )
