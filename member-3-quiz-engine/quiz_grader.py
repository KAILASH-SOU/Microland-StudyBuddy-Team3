"""Answer grading and QuizAttempt assembly aligned with shared/CONTRACTS.md."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any
from uuid import uuid4


def check_student_answer(
    question: dict[str, Any],
    selected_answer: str | None,
) -> dict[str, Any]:
    """Grade one question and return an AnswerRecord dictionary."""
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
) -> dict[str, Any]:
    """Build a complete QuizAttempt payload with verified topicBreakdown totals."""
    if not questions:
        raise ValueError("Cannot build QuizAttempt from an empty question list.")

    answers: list[dict[str, Any]] = []
    topic_breakdown: dict[str, dict[str, int]] = {}
    score = 0

    for question in questions:
        q_id = str(question.get("question_id") or question.get("id", ""))
        selected = user_answers.get(q_id)
        record = check_student_answer(question, selected)
        answers.append(record)

        topic = record["topic"]
        if topic not in topic_breakdown:
            topic_breakdown[topic] = {"correct": 0, "total": 0}
        topic_breakdown[topic]["total"] += 1

        if record["isCorrect"]:
            score += 1
            topic_breakdown[topic]["correct"] += 1

    total_questions = len(questions)
    percentage = round((score / total_questions) * 100)

    # Enforce shared/CONTRACTS.md invariant.
    topic_correct_sum = sum(item["correct"] for item in topic_breakdown.values())
    topic_total_sum = sum(item["total"] for item in topic_breakdown.values())
    if topic_correct_sum != score or topic_total_sum != total_questions:
        raise RuntimeError("Topic breakdown sums do not match overall score.")

    completed_at = (
        datetime.now(timezone.utc)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )

    return {
        "id": attempt_id or f"attempt-{uuid4().hex[:8]}",
        "noteId": str(note.get("id", config.get("noteId", ""))),
        "noteTitle": str(note.get("title", "Untitled Note")),
        "subject": str(note.get("subject", "General")),
        "difficulty": str(config.get("difficulty", "medium")),
        "completedAt": completed_at,
        "score": score,
        "totalQuestions": total_questions,
        "percentage": percentage,
        "topicBreakdown": topic_breakdown,
        "answers": answers,
    }


def save_attempt_local(attempt: dict[str, Any], storage_path: str | Path) -> list[dict[str, Any]]:
    """Append a QuizAttempt to a local JSON file (for standalone or file-backed runs)."""
    path = Path(storage_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    existing: list[dict[str, Any]] = []
    if path.exists():
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(loaded, list):
                existing = loaded
        except (ValueError, OSError):
            existing = []
    existing.append(attempt)
    path.write_text(json.dumps(existing, indent=2), encoding="utf-8")
    return existing
