"""Per-question quiz execution state machine, 30s countdown timer, and edge-case guards."""

from __future__ import annotations

from datetime import datetime, timezone
import math
import time
from typing import Any, Callable


DEFAULT_QUESTION_SECONDS = 30


def _utc_now_iso() -> str:
    return (
        datetime.now(timezone.utc)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


def sanitize_public_questions(questions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Strip answer keys, explanations, and evidence so the runner never sees them."""
    return [
        {
            "question_id": str(q["question_id"]),
            "question": str(q["question"]),
            "question_type": str(q["question_type"]),
            "options": list(q["options"]),
            "topic": str(q["topic"]),
            "difficulty": str(q.get("difficulty", "medium")),
        }
        for q in questions
    ]


def create_quiz_session(
    quiz: dict[str, Any] | None,
    seconds_per_question: int = DEFAULT_QUESTION_SECONDS,
    now: float | None = None,
) -> dict[str, Any]:
    """Initialize a fresh per-question quiz execution session."""
    if not isinstance(quiz, dict) or not quiz.get("questions"):
        raise ValueError("Quiz contains no questions.")

    raw_questions = quiz["questions"]
    if not isinstance(raw_questions, list) or len(raw_questions) == 0:
        raise ValueError("Quiz contains no questions.")

    public_questions = sanitize_public_questions(raw_questions)
    current_time = time.time() if now is None else float(now)
    settings = quiz.get("settings") or {}

    return {
        "quiz_id": str(quiz.get("quiz_id") or "quiz-1"),
        "note_id": str(quiz.get("note_id") or "note-1"),
        "difficulty": str(settings.get("difficulty") or "medium"),
        "question_type": str(settings.get("question_type") or "mcq"),
        "started_at": _utc_now_iso(),
        "questions": public_questions,
        "current_index": 0,
        "answers": {q["question_id"]: "" for q in public_questions},
        "locked_questions": set(),
        "seconds_per_question": max(5, int(seconds_per_question)),
        "question_started_at": current_time,
        "is_finished": False,
        "is_submitting": False,
        "attempt": None,
    }


def get_current_question(session: dict[str, Any]) -> dict[str, Any]:
    """Return the active public question for the current index."""
    return session["questions"][session["current_index"]]


def get_remaining_seconds(session: dict[str, Any], now: float | None = None) -> int:
    """Return whole seconds left on the current question (0 when expired)."""
    if session.get("is_finished"):
        return 0
    current_time = time.time() if now is None else float(now)
    elapsed = max(0.0, current_time - float(session["question_started_at"]))
    remaining = math.ceil(float(session["seconds_per_question"]) - elapsed)
    return max(0, int(remaining))


def select_answer(
    session: dict[str, Any],
    question_id: str,
    selected_answer: str | None,
    now: float | None = None,
) -> dict[str, Any]:
    """Record a student's answer unless the quiz is finished or the question timed out."""
    if session.get("is_finished") or session.get("is_submitting"):
        return {"accepted": False, "reason": "QUIZ_FINISHED"}

    active_q = get_current_question(session)
    if question_id != active_q["question_id"]:
        return {"accepted": False, "reason": "STALE_QUESTION"}

    if question_id in session["locked_questions"] or get_remaining_seconds(session, now) <= 0:
        session["locked_questions"].add(question_id)
        session["answers"][question_id] = ""
        return {"accepted": False, "reason": "TIME_EXPIRED"}

    session["answers"][question_id] = str(selected_answer or "").strip()
    return {"accepted": True}


def advance_question(
    session: dict[str, Any],
    expected_index: int | None = None,
    now: float | None = None,
) -> dict[str, Any]:
    """
    Move to the next question and reset the timer, or finish on the final question.

    Ignores duplicate/double clicks where expected_index != current_index or quiz already finished.
    """
    if session.get("is_finished") or session.get("is_submitting"):
        return {"action": "already_finished"}

    if expected_index is not None and expected_index != session["current_index"]:
        return {"action": "ignored_duplicate_click"}

    current_time = time.time() if now is None else float(now)
    active_q = get_current_question(session)
    q_id = active_q["question_id"]

    # If the timer expired right before the student clicked Next/Submit, mark unanswered.
    if get_remaining_seconds(session, current_time) <= 0:
        session["locked_questions"].add(q_id)
        session["answers"][q_id] = ""

    if session["current_index"] < len(session["questions"]) - 1:
        session["current_index"] += 1
        session["question_started_at"] = current_time
        return {"action": "next", "current_index": session["current_index"]}

    session["is_finished"] = True
    return {"action": "finish"}


def handle_question_timeout(
    session: dict[str, Any],
    now: float | None = None,
) -> dict[str, Any]:
    """When time reaches zero, lock current question as unanswered and auto-advance/finish."""
    if session.get("is_finished") or session.get("is_submitting"):
        return {"action": "already_finished"}

    current_time = time.time() if now is None else float(now)
    if get_remaining_seconds(session, current_time) > 0:
        return {"action": "still_active"}

    active_q = get_current_question(session)
    q_id = active_q["question_id"]
    session["answers"][q_id] = ""
    session["locked_questions"].add(q_id)
    return advance_question(session, expected_index=session["current_index"], now=current_time)


def complete_quiz_session(
    session: dict[str, Any],
    grade_fn: Callable[[dict[str, str]], dict[str, Any]],
) -> dict[str, Any]:
    """Grade the completed session once and prevent duplicate attempt creation."""
    if session.get("attempt") is not None:
        return session["attempt"]

    if session.get("is_submitting"):
        raise RuntimeError("Quiz submission is already in progress.")

    session["is_submitting"] = True
    session["is_finished"] = True
    try:
        attempt = grade_fn(dict(session["answers"]))
        session["attempt"] = attempt
        return attempt
    finally:
        session["is_submitting"] = False
