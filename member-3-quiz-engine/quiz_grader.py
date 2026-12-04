"""Answer grading, QuizAttempt assembly, and integration with Member 5 persistence."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import sys
from typing import Any
from uuid import uuid4

import requests


def _utc_now_iso() -> str:
    return (
        datetime.now(timezone.utc)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


def check_student_answer(
    question: dict[str, Any],
    selected_answer: str | None,
) -> dict[str, Any]:
    """Grade one question and return an AnswerRecord matching shared/CONTRACTS.md & Member 4."""
    selected = str(selected_answer).strip() if selected_answer is not None else ""
    correct = str(
        question.get("correct_answer") or question.get("answer", "")
    ).strip()
    is_correct = bool(selected) and (selected == correct)

    return {
        "questionId": str(question.get("question_id") or question.get("id", "")),
        "question": str(question["question"]),
        "topic": str(question["topic"]),
        "selectedAnswer": selected,
        "correctAnswer": correct,
        "isCorrect": is_correct,
        "explanation": str(question["explanation"]),
        "sourceExcerpt": str(
            question.get("source_evidence") or question.get("sourceExcerpt") or ""
        ),
    }


def build_quiz_attempt(
    note: dict[str, Any],
    config: dict[str, Any],
    questions: list[dict[str, Any]],
    user_answers: dict[str, str | None],
    attempt_id: str | None = None,
    quiz_id: str | None = None,
    started_at: str | None = None,
) -> dict[str, Any]:
    """
    Build a complete QuizAttempt payload compatible with Member 4 (Results)
    and Task 8 completion metadata, with deterministic IDs to prevent duplicates.
    """
    if not questions:
        raise ValueError("Cannot build QuizAttempt from an empty question list.")

    answers: list[dict[str, Any]] = []
    topic_breakdown: dict[str, dict[str, int]] = {}
    total_correct = 0
    unanswered_count = 0

    for question in questions:
        q_id = str(question.get("question_id") or question.get("id", ""))
        selected = user_answers.get(q_id)
        record = check_student_answer(question, selected)
        answers.append(record)

        if not record["selectedAnswer"]:
            unanswered_count += 1

        topic = record["topic"]
        if topic not in topic_breakdown:
            topic_breakdown[topic] = {"correct": 0, "total": 0}
        topic_breakdown[topic]["total"] += 1

        if record["isCorrect"]:
            total_correct += 1
            topic_breakdown[topic]["correct"] += 1

    total_questions = len(questions)
    total_incorrect = total_questions - total_correct - unanswered_count
    percentage = round((total_correct / total_questions) * 100)

    # Enforce shared/CONTRACTS.md & Member 4 topic-sum invariant.
    topic_correct_sum = sum(item["correct"] for item in topic_breakdown.values())
    topic_total_sum = sum(item["total"] for item in topic_breakdown.values())
    if topic_correct_sum != total_correct or topic_total_sum != total_questions:
        raise RuntimeError("Topic breakdown sums do not match overall score.")

    resolved_quiz_id = str(quiz_id or config.get("quiz_id") or config.get("quizId") or "").strip()
    resolved_attempt_id = attempt_id or (
        f"attempt-{resolved_quiz_id}" if resolved_quiz_id else f"attempt-{uuid4().hex[:8]}"
    )
    completed_at = _utc_now_iso()
    resolved_started_at = str(started_at or config.get("started_at") or completed_at)

    return {
        "id": resolved_attempt_id,
        "attemptId": resolved_attempt_id,
        "quizId": resolved_quiz_id or "quiz-1",
        "noteId": str(note.get("id", config.get("noteId", ""))),
        "noteTitle": str(note.get("title", "Untitled Note")),
        "subject": str(note.get("subject", "General")),
        "difficulty": str(config.get("difficulty", "medium")),
        "questionType": str(config.get("question_type") or config.get("questionType") or "mcq"),
        "startedAt": resolved_started_at,
        "completedAt": completed_at,
        "score": total_correct,
        "totalCorrect": total_correct,
        "totalIncorrect": total_incorrect,
        "unansweredCount": unanswered_count,
        "totalQuestions": total_questions,
        "percentage": percentage,
        "topicBreakdown": topic_breakdown,
        "answers": answers,
    }


def to_progress_attempt_payload(attempt: dict[str, Any]) -> dict[str, Any]:
    """Adapt a QuizAttempt into Member 5's QuizAttemptIn schema for /api/attempts."""
    topic_list = [
        {
            "topic": topic_name,
            "correct": int(counts["correct"]),
            "total": int(counts["total"]),
        }
        for topic_name, counts in attempt["topicBreakdown"].items()
    ]
    return {
        "attempt_id": str(attempt["id"]),
        "note_id": str(attempt["noteId"]),
        "note_title": str(attempt["noteTitle"]),
        "subject": str(attempt["subject"]),
        "timestamp": str(attempt["completedAt"]),
        "score": int(attempt["score"]),
        "total_questions": int(attempt["totalQuestions"]),
        "topic_breakdown": topic_list,
    }


def _load_member5_progress_backend() -> tuple[Any, Any]:
    """Import Member 5's existing progress_service and schemas without duplicating storage logic."""
    repo_root = Path(__file__).resolve().parent.parent
    m5_dir = repo_root / "member-5-progress-dashboard"
    if not (m5_dir / "backend" / "progress_service.py").exists():
        raise FileNotFoundError(
            "Member 5 persistence module (member-5-progress-dashboard/backend/progress_service.py) was not found."
        )
    if str(m5_dir) not in sys.path:
        sys.path.insert(0, str(m5_dir))

    from backend.progress_service import append_attempt  # type: ignore
    from backend.schemas import QuizAttemptIn  # type: ignore

    return append_attempt, QuizAttemptIn


def persist_attempt(
    attempt: dict[str, Any],
    *,
    progress_api_url: str | None = None,
    http_post: Any = None,
    attempts_file: str | Path | None = None,
) -> dict[str, Any]:
    """
    Save a completed QuizAttempt using Member 5's existing persistence system.

    Never fakes success: returns {"saved": False, "error": "..."} on any failure.
    """
    payload = to_progress_attempt_payload(attempt)

    if progress_api_url:
        post_fn = http_post or requests.post
        endpoint = f"{progress_api_url.rstrip('/')}/api/attempts"
        try:
            response = post_fn(endpoint, json=payload, timeout=15)
        except requests.RequestException as exc:
            return {
                "saved": False,
                "error": f"Could not save attempt to Progress API: {exc}",
            }

        if response.status_code not in (200, 201):
            return {
                "saved": False,
                "error": f"Progress API rejected attempt save (HTTP {response.status_code}).",
            }

        try:
            saved_record = response.json()
        except ValueError:
            saved_record = payload
        return {"saved": True, "record": saved_record}

    try:
        append_attempt, QuizAttemptIn = _load_member5_progress_backend()
        attempt_in = QuizAttemptIn(**payload)
        target_path = Path(attempts_file) if attempts_file is not None else None
        saved_out = append_attempt(attempt_in, file_path=target_path)
        return {"saved": True, "record": saved_out.model_dump()}
    except Exception as exc:
        return {
            "saved": False,
            "error": f"Failed to save quiz attempt: {exc}",
        }
