"""Strict, beginner-friendly validation for AI-generated quiz JSON."""

from __future__ import annotations

import json
import re
from typing import Any


REQUIRED_QUESTION_FIELDS = (
    "question_id",
    "question",
    "question_type",
    "options",
    "correct_answer",
    "explanation",
    "topic",
    "difficulty",
    "source_evidence",
)

VALID_DIFFICULTIES = {"easy", "medium", "hard"}
VALID_QUESTION_TYPES = {"mcq", "true_false"}


class QuizValidationError(Exception):
    """Raised when quiz data fails one or more validation rules."""

    def __init__(self, errors: list[str]) -> None:
        self.errors = errors
        summary = "; ".join(errors[:3])
        super().__init__(f"Quiz validation failed: {summary}")


def _strip_code_fences(raw_text: str) -> str:
    """Remove accidental markdown code fences if present."""
    text = raw_text.strip()
    match = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", text, flags=re.IGNORECASE)
    if match:
        return match.group(1).strip()
    return text


def _normalize_spaces(text: str) -> str:
    """Collapse repeated whitespace into single spaces for safe comparison."""
    return " ".join(text.split())


def _normalize_for_similarity(text: str) -> str:
    """Lowercase and remove punctuation to detect substantially repeated questions."""
    lowered = text.lower()
    no_punct = re.sub(r"[^a-z0-9\s]", " ", lowered)
    return _normalize_spaces(no_punct)


def _are_questions_too_similar(first: str, second: str) -> bool:
    """Return True if two questions are exact duplicates or share >= 85% of their words."""
    norm_a = _normalize_for_similarity(first)
    norm_b = _normalize_for_similarity(second)
    if not norm_a or not norm_b:
        return False
    if norm_a == norm_b:
        return True

    words_a = set(norm_a.split())
    words_b = set(norm_b.split())
    if len(words_a) < 5 or len(words_b) < 5:
        return False

    overlap = len(words_a & words_b)
    union = len(words_a | words_b)
    return (overlap / union) >= 0.85


def _strip_markdown_markers(text: str) -> str:
    """Remove simple inline markdown markers (** __ `) for resilient quote matching."""
    cleaned = text.replace("**", "").replace("__", "").replace("`", "")
    return _normalize_spaces(cleaned)


def _evidence_exists_in_note(source_evidence: str, note_text: str) -> bool:
    """Check that source_evidence is an exact quotation from note_text."""
    evidence = source_evidence.strip()
    if len(evidence) < 5 or not note_text.strip():
        return False
    if evidence in note_text:
        return True
    if _normalize_spaces(evidence) in _normalize_spaces(note_text):
        return True
    stripped_evidence = _strip_markdown_markers(evidence)
    return len(stripped_evidence) >= 5 and stripped_evidence in _strip_markdown_markers(note_text)


def parse_quiz_json(quiz_data: Any) -> tuple[dict[str, Any] | None, str | None]:
    """Safely parse raw LLM output (str or dict) into a quiz dictionary."""
    if quiz_data is None:
        return None, "Invalid JSON response: received None."

    if isinstance(quiz_data, dict):
        return quiz_data, None

    if not isinstance(quiz_data, str):
        return None, "Invalid JSON response: expected a JSON string or dictionary."

    cleaned = _strip_code_fences(quiz_data)
    if not cleaned:
        return None, "Invalid JSON response: output is empty."

    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        return None, f"Invalid JSON response: {exc.msg}."

    if not isinstance(parsed, dict):
        return None, "Invalid JSON response: top-level JSON must be an object."

    return parsed, None


def _check_single_question(
    raw_q: Any,
    index: int,
    note_text: str,
    requested_type: str,
    requested_difficulty: str,
) -> tuple[dict[str, Any] | None, list[str]]:
    """Validate and clean one question dictionary against all question-level rules."""
    label = f"Question {index + 1}"
    errors: list[str] = []

    if not isinstance(raw_q, dict):
        return None, [f"{label}: expected a question object."]

    missing = [field for field in REQUIRED_QUESTION_FIELDS if field not in raw_q]
    if missing:
        return None, [f"{label}: missing required field(s): {', '.join(missing)}."]

    q_id = str(raw_q.get("question_id") or "").strip()
    if not q_id:
        errors.append(f"{label}: missing question_id.")

    question_text = str(raw_q.get("question") or "").strip()
    if not question_text:
        errors.append(f"{label}: question text cannot be empty.")

    q_type = str(raw_q.get("question_type") or "").strip().lower()
    if q_type not in VALID_QUESTION_TYPES:
        errors.append(f"{label}: invalid question type '{q_type}'.")
    elif requested_type != "mixed" and q_type != requested_type:
        errors.append(
            f"{label}: invalid question type '{q_type}' (expected '{requested_type}')."
        )

    q_difficulty = str(raw_q.get("difficulty") or "").strip().lower()
    if q_difficulty not in VALID_DIFFICULTIES:
        errors.append(f"{label}: invalid difficulty '{q_difficulty}'.")
    elif q_difficulty != requested_difficulty:
        errors.append(
            f"{label}: difficulty '{q_difficulty}' does not match requested '{requested_difficulty}'."
        )

    topic = str(raw_q.get("topic") or "").strip()
    if not topic:
        errors.append(f"{label}: missing topic tag.")

    explanation = str(raw_q.get("explanation") or "").strip()
    if not explanation:
        errors.append(f"{label}: missing explanation.")

    source_evidence = str(raw_q.get("source_evidence") or "").strip()
    if not source_evidence:
        errors.append(f"{label}: missing source_evidence.")
    elif not _evidence_exists_in_note(source_evidence, note_text):
        errors.append(f"{label}: supporting evidence not found in selected notes.")

    raw_options = raw_q.get("options")
    clean_options: list[str] = []
    if not isinstance(raw_options, list):
        errors.append(f"{label}: options must be a list.")
    else:
        for opt in raw_options:
            if isinstance(opt, str) and opt.strip():
                clean_options.append(opt.strip())
            elif opt is not None and not isinstance(opt, (dict, list)):
                text_opt = str(opt).strip()
                if text_opt:
                    clean_options.append(text_opt)

        if q_type == "mcq":
            if len(clean_options) != 4:
                errors.append(f"{label}: MCQ must contain exactly four options.")
            elif len({opt.lower() for opt in clean_options}) != 4:
                errors.append(f"{label}: MCQ options must be unique.")
        elif q_type == "true_false":
            lowered = [opt.lower() for opt in clean_options]
            if lowered not in (["true", "false"], ["false", "true"]):
                errors.append(
                    f"{label}: True/False questions must contain exactly two options: True and False."
                )
            else:
                clean_options = ["True", "False"]

    correct_answer = str(raw_q.get("correct_answer") or "").strip()
    if not correct_answer:
        errors.append(f"{label}: missing correct_answer.")
    elif clean_options:
        if q_type == "true_false" and correct_answer.lower() in ("true", "false"):
            correct_answer = "True" if correct_answer.lower() == "true" else "False"
        if correct_answer not in clean_options:
            errors.append(f"{label}: correct answer is not among the options.")

    if errors:
        return None, errors

    cleaned_question = {
        "question_id": q_id,
        "question": question_text,
        "question_type": q_type,
        "options": clean_options,
        "correct_answer": correct_answer,
        "explanation": explanation,
        "topic": topic,
        "difficulty": q_difficulty,
        "source_evidence": source_evidence,
    }
    return cleaned_question, []


def validate_quiz_data(
    quiz_data: Any,
    note_text: str,
    quiz_settings: dict[str, Any],
) -> dict[str, Any]:
    """
    Parse and strictly validate AI-generated quiz data against all 16 rules.

    Returns:
        {"is_valid": True, "quiz": <cleaned quiz dict>, "errors": []}
        or
        {"is_valid": False, "quiz": None, "errors": [<readable error messages>]}
    """
    if not isinstance(note_text, str) or not note_text.strip():
        return {
            "is_valid": False,
            "quiz": None,
            "errors": ["Selected note text cannot be empty."],
        }

    if not isinstance(quiz_settings, dict):
        return {
            "is_valid": False,
            "quiz": None,
            "errors": ["Quiz settings must be a dictionary."],
        }

    parsed, parse_error = parse_quiz_json(quiz_data)
    if parse_error or parsed is None:
        return {
            "is_valid": False,
            "quiz": None,
            "errors": [parse_error or "Invalid JSON response."],
        }

    if "questions" not in parsed or not isinstance(parsed["questions"], list):
        return {
            "is_valid": False,
            "quiz": None,
            "errors": ["Invalid JSON response: 'questions' field must exist and be a list."],
        }

    raw_questions = parsed["questions"]
    errors: list[str] = []

    try:
        expected_count = int(
            quiz_settings.get("question_count")
            or quiz_settings.get("number_of_questions")
            or 5
        )
        time_limit = int(quiz_settings.get("time_limit_seconds") or (expected_count * 60))
    except (TypeError, ValueError):
        return {
            "is_valid": False,
            "quiz": None,
            "errors": ["Quiz settings contain an invalid question count or time limit."],
        }

    requested_type = str(quiz_settings.get("question_type", "mcq")).strip().lower()
    requested_difficulty = str(quiz_settings.get("difficulty", "medium")).strip().lower()

    if len(raw_questions) != expected_count:
        errors.append(
            f"Incorrect number of questions: expected {expected_count}, got {len(raw_questions)}."
        )

    cleaned_questions: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    for idx, raw_q in enumerate(raw_questions):
        cleaned_q, q_errors = _check_single_question(
            raw_q=raw_q,
            index=idx,
            note_text=note_text,
            requested_type=requested_type,
            requested_difficulty=requested_difficulty,
        )
        if q_errors:
            errors.extend(q_errors)
            continue

        assert cleaned_q is not None
        q_id = cleaned_q["question_id"]
        if q_id in seen_ids:
            errors.append(f"Question {idx + 1}: duplicate question_id '{q_id}'.")
            continue
        seen_ids.add(q_id)

        for prev_idx, prev_q in enumerate(cleaned_questions):
            if _are_questions_too_similar(cleaned_q["question"], prev_q["question"]):
                errors.append(
                    f"Question {idx + 1}: duplicate or substantially repeated question (matches Question {prev_idx + 1})."
                )
                break
        else:
            cleaned_questions.append(cleaned_q)

    if errors or len(cleaned_questions) != expected_count:
        return {
            "is_valid": False,
            "quiz": None,
            "errors": errors,
        }

    validated_quiz = {
        "quiz_id": str(parsed.get("quiz_id") or "quiz-1").strip() or "quiz-1",
        "note_id": str(parsed.get("note_id") or quiz_settings.get("note_id") or "note-1").strip() or "note-1",
        "settings": {
            "question_count": expected_count,
            "difficulty": requested_difficulty,
            "question_type": requested_type,
            "time_limit_seconds": time_limit,
        },
        "questions": cleaned_questions,
    }

    return {
        "is_valid": True,
        "quiz": validated_quiz,
        "errors": [],
    }


def validate_public_quiz_data(
    quiz_payload: Any,
    expected_count: int,
    expected_type: str,
) -> dict[str, Any] | None:
    """Validate sanitized public questions returned by FastAPI without duplicating option rules."""
    if not isinstance(quiz_payload, dict):
        return None
    raw_questions = quiz_payload.get("questions")
    if not isinstance(raw_questions, list) or len(raw_questions) != expected_count or len(raw_questions) == 0:
        return None

    seen_ids: set[str] = set()
    cleaned_questions: list[dict[str, Any]] = []
    for raw_q in raw_questions:
        if not isinstance(raw_q, dict):
            return None
        q_id = str(raw_q.get("question_id") or "").strip()
        q_text = str(raw_q.get("question") or "").strip()
        topic = str(raw_q.get("topic") or "").strip()
        q_type = str(raw_q.get("question_type") or "").strip().lower()
        options = raw_q.get("options")
        if not q_id or q_id in seen_ids or not q_text or not topic:
            return None
        if q_type not in VALID_QUESTION_TYPES:
            return None
        if expected_type != "mixed" and q_type != expected_type:
            return None
        if not isinstance(options, list):
            return None
        clean_opts = [str(o).strip() for o in options if str(o).strip()]
        if q_type == "mcq" and (len(clean_opts) != 4 or len({o.lower() for o in clean_opts}) != 4):
            return None
        if q_type == "true_false" and clean_opts != ["True", "False"]:
            return None
        seen_ids.add(q_id)
        cleaned_questions.append(
            {
                "question_id": q_id,
                "question": q_text,
                "question_type": q_type,
                "options": clean_opts,
                "topic": topic,
                "difficulty": str(raw_q.get("difficulty") or "medium").strip().lower(),
            }
        )

    return {
        "quiz_id": str(quiz_payload.get("quiz_id") or "quiz-1"),
        "note_id": str(quiz_payload.get("note_id") or "note-1"),
        "settings": dict(quiz_payload.get("settings") or {}),
        "questions": cleaned_questions,
    }


def validate_quiz_or_raise(
    quiz_data: Any,
    note_text: str,
    quiz_settings: dict[str, Any],
) -> dict[str, Any]:
    """Validate quiz data and return the cleaned quiz dict, or raise QuizValidationError."""
    result = validate_quiz_data(quiz_data, note_text, quiz_settings)
    if not result["is_valid"] or result["quiz"] is None:
        raise QuizValidationError(result["errors"])
    return result["quiz"]
