"""Prompt construction helpers kept completely separate from the LLM API client."""

from __future__ import annotations

import json
import re


DIFFICULTY_GUIDANCE = {
    "easy": "Focus on direct recall of definitions, terms, and facts explicitly stated in the note.",
    "medium": "Test conceptual understanding, comparisons, and applying rules from the note.",
    "hard": "Test multi-step reasoning, subtle distinctions, edge cases, and worked examples from the note.",
}

QUESTION_TYPE_GUIDANCE = {
    "mcq": 'All questions MUST have "question_type": "mcq" with 4 unique options and 1 correct_answer.',
    "true_false": 'All questions MUST have "question_type": "true_false", "options": ["True", "False"], and "correct_answer" equal to "True" or "False".',
    "mixed": 'Include a balanced mix of "mcq" (4 unique options) and "true_false" (["True", "False"]) questions.',
}


def extract_note_topics(note_text: str) -> list[str]:
    """Extract markdown ## headings from the note to encourage consistent topic tags."""
    topics: list[str] = []
    for line in note_text.splitlines():
        match = re.match(r"^\s*##+\s+(.+?)\s*$", line)
        if match:
            heading = match.group(1).strip()
            if heading and heading not in topics:
                topics.append(heading)
    return topics


def build_system_prompt() -> str:
    """Build the strict system prompt enforcing grounding, internal review, and JSON-only output."""
    return (
        "You are StudyBuddy, a strict academic quiz generator.\n"
        "Follow EVERY rule below without exception:\n"
        "1. Use ONLY the supplied study note. NEVER use external or prior knowledge.\n"
        "2. Generate the EXACT requested number of distinct, non-duplicate questions.\n"
        "3. Match the requested difficulty level and question type.\n"
        "4. Give every question a non-empty 'topic' tag.\n"
        "5. For 'mcq' questions, provide exactly 4 unique, plausible options.\n"
        "6. For 'true_false' questions, 'options' MUST be [\"True\", \"False\"].\n"
        "7. Ensure there is only ONE correct answer, matching an item in 'options' verbatim.\n"
        "8. Include a meaningful 'explanation' grounded in the note.\n"
        "9. Include a short exact supporting quotation (at least 5 characters, e.g. a clause or definition phrase) copied verbatim from the note in 'source_evidence'.\n"
        "10. Ensure every question is directly answerable from the supplied note.\n"
        "11. Internally review every question, option, answer, and source_evidence for factual accuracy before replying.\n"
        "12. Only return INSUFFICIENT_SOURCE if the note truly contains too few distinct concepts to create the requested number of questions. "
        "When the note has enough definitions, bullets, or facts, generate all requested questions; otherwise return ONLY:\n"
        '    {"error": "INSUFFICIENT_SOURCE", "message": "Brief reason why the note is insufficient."}\n'
        "13. OUTPUT FORMAT: Return raw JSON ONLY. Do NOT include Markdown, code fences (```), "
        "introductory explanations, or any extra text outside the single JSON object."
    )


def build_user_prompt(
    note_id: str,
    note_title: str,
    note_text: str,
    number_of_questions: int,
    difficulty: str,
    question_type: str,
    quiz_id: str = "quiz-1",
    time_limit_seconds: int = 300,
) -> str:
    """Build the user prompt containing quiz settings, expected schema, and the study note."""
    diff = difficulty.lower().strip()
    q_type = question_type.lower().strip()
    topics = extract_note_topics(note_text)
    topic_hint = (
        f"Prefer these section headings from the note as topic tags: {', '.join(topics)}."
        if topics
        else "Use short, clear topic tags (2-4 words) based on the note."
    )

    sample_type = "true_false" if q_type == "true_false" else "mcq"
    sample_options = ["True", "False"] if sample_type == "true_false" else ["Option A", "Option B", "Option C", "Option D"]
    sample_answer = "True" if sample_type == "true_false" else "Option A"

    example_schema = {
        "quiz_id": quiz_id,
        "note_id": note_id,
        "settings": {
            "question_count": number_of_questions,
            "difficulty": diff,
            "question_type": q_type,
            "time_limit_seconds": time_limit_seconds,
        },
        "questions": [
            {
                "question_id": "q-1",
                "question": "Question directly answerable from the note?",
                "question_type": sample_type,
                "options": sample_options,
                "correct_answer": sample_answer,
                "explanation": "Clear explanation grounded in the note.",
                "topic": topics[0] if topics else "Core Concepts",
                "difficulty": diff,
                "source_evidence": "Exact short quotation copied verbatim from the note.",
            }
        ],
    }

    return (
        f"Create a quiz from the study note below.\n\n"
        f"Quiz Parameters:\n"
        f"- quiz_id: {quiz_id}\n"
        f"- note_id: {note_id}\n"
        f"- note_title: {note_title}\n"
        f"- number_of_questions: {number_of_questions}\n"
        f"- difficulty: {diff} ({DIFFICULTY_GUIDANCE.get(diff, DIFFICULTY_GUIDANCE['medium'])})\n"
        f"- question_type: {q_type} ({QUESTION_TYPE_GUIDANCE.get(q_type, QUESTION_TYPE_GUIDANCE['mcq'])})\n"
        f"- topic guidance: {topic_hint}\n\n"
        f"Required JSON Schema (return JSON ONLY, no markdown or fences):\n"
        f"{json.dumps(example_schema, indent=2)}\n\n"
        f"STUDY NOTE:\n"
        f"\"\"\"\n{note_text.strip()}\n\"\"\""
    )


def build_repair_prompt(
    previous_output: str,
    validation_errors: list[str],
    number_of_questions: int,
    question_type: str,
) -> str:
    """Build a follow-up repair prompt listing exact validation errors to fix."""
    error_lines = "\n".join(f"- {err}" for err in validation_errors[:10])
    return (
        f"Your previous JSON output failed validation with these errors:\n"
        f"{error_lines}\n\n"
        f"Fix ALL errors and return RAW JSON ONLY (no markdown, no ``` fences, no extra text). "
        f"Ensure exactly {number_of_questions} unique questions matching question_type='{question_type}', "
        f"with unique question_id values, non-empty source_evidence quotes, and correct_answer in options.\n\n"
        f"Previous output:\n{previous_output[:3000]}"
    )
