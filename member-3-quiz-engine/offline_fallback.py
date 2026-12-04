"""Deterministic note-grounded quiz fallback when no Gemini API key is supplied."""

from __future__ import annotations

import re
from typing import Any

if __package__ in (None, ""):
    from prompt_builder import extract_note_topics
else:
    from .prompt_builder import extract_note_topics


def _extract_note_facts(note_text: str, fallback_topic: str = "General") -> list[dict[str, str]]:
    """Extract distinct (topic, sentence) facts from markdown notes."""
    facts: list[dict[str, str]] = []
    seen_sentences: set[str] = set()
    current_topic = fallback_topic

    for raw_line in note_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        heading_match = re.match(r"^##+\s+(.+?)\s*$", line)
        if heading_match:
            current_topic = heading_match.group(1).strip()
            continue
        if line.startswith("#"):
            continue

        for sentence in re.split(r"(?<=[.!?])\s+", line):
            cleaned = sentence.strip()
            if len(cleaned) >= 18 and cleaned.lower() not in seen_sentences:
                seen_sentences.add(cleaned.lower())
                facts.append({"topic": current_topic, "sentence": cleaned})

    return facts


def _extract_term_definition_pairs(facts: list[dict[str, str]]) -> list[dict[str, str]]:
    """Find 'Term: definition' or 'Term is ...' statements inside extracted facts."""
    pairs: list[dict[str, str]] = []
    for fact in facts:
        sentence = fact["sentence"]
        colon_match = re.match(r"^([A-Za-z0-9 +/\-()]{2,40}):\s+(.+)$", sentence)
        if colon_match:
            pairs.append(
                {
                    "topic": fact["topic"],
                    "term": colon_match.group(1).strip(),
                    "definition": colon_match.group(2).strip().rstrip("."),
                    "excerpt": sentence,
                }
            )
            continue

        is_match = re.match(r"^([A-Za-z0-9 +/\-()]{2,40})\s+(?:is|are)\s+(.+)$", sentence)
        if is_match:
            pairs.append(
                {
                    "topic": fact["topic"],
                    "term": is_match.group(1).strip(),
                    "definition": is_match.group(2).strip().rstrip("."),
                    "excerpt": sentence,
                }
            )
    return pairs


def generate_offline_quiz(
    note_id: str,
    note_text: str,
    number_of_questions: int,
    difficulty: str,
    question_type: str,
    quiz_id: str = "quiz-offline-1",
    time_limit_seconds: int = 300,
) -> dict[str, Any]:
    """Generate a Task 2 QuizSchema payload offline, or return INSUFFICIENT_SOURCE if too short."""
    topics = extract_note_topics(note_text)
    default_topic = topics[0] if topics else "General"
    facts = _extract_note_facts(note_text, default_topic)

    if len(facts) < number_of_questions:
        return {
            "insufficient_source": True,
            "message": (
                f"The selected note only has {len(facts)} distinct factual statements, "
                f"which is not enough to build {number_of_questions} unique questions."
            ),
        }

    term_pairs = _extract_term_definition_pairs(facts)
    all_terms = [pair["term"] for pair in term_pairs]
    generic_distractors = [
        "Round Robin Scheduling",
        "Write-Ahead Logging",
        "Three-Way Handshake",
        "Lossless Decomposition",
        "Sliding Window Protocol",
        "Banker's Algorithm",
    ]

    questions: list[dict[str, Any]] = []
    used_pair_indices: set[int] = set()

    for idx in range(number_of_questions):
        item_type = (
            ("mcq" if idx % 2 == 0 else "true_false")
            if question_type == "mixed"
            else question_type
        )
        fact = facts[idx]

        if item_type == "true_false":
            questions.append(
                {
                    "question_id": f"q-{idx + 1}",
                    "question": f"According to the notes on {fact['topic']}: {fact['sentence']}",
                    "question_type": "true_false",
                    "options": ["True", "False"],
                    "correct_answer": "True",
                    "explanation": f"This statement appears directly under '{fact['topic']}' in the note.",
                    "topic": fact["topic"],
                    "difficulty": difficulty,
                    "source_evidence": fact["sentence"],
                }
            )
            continue

        # Pick an unused term pair if available; otherwise build a statement-based MCQ.
        chosen_pair_idx = next(
            (i for i in range(len(term_pairs)) if i not in used_pair_indices),
            None,
        )
        if chosen_pair_idx is not None:
            used_pair_indices.add(chosen_pair_idx)
            pair = term_pairs[chosen_pair_idx]
            answer = pair["term"]
            pool = [t for t in all_terms if t.lower() != answer.lower()]
            for fallback in generic_distractors:
                if len(pool) >= 3:
                    break
                if fallback.lower() != answer.lower() and fallback.lower() not in {p.lower() for p in pool}:
                    pool.append(fallback)
            options = [answer] + pool[:3]
            shift = idx % 4
            options = options[shift:] + options[:shift]
            questions.append(
                {
                    "question_id": f"q-{idx + 1}",
                    "question": f"Which concept in '{pair['topic']}' is described as: {pair['definition']}?",
                    "question_type": "mcq",
                    "options": options,
                    "correct_answer": answer,
                    "explanation": f"Directly supported by the note: \"{pair['excerpt']}\"",
                    "topic": pair["topic"],
                    "difficulty": difficulty,
                    "source_evidence": pair["excerpt"],
                }
            )
        else:
            other_sentences = [f["sentence"] for f in facts if f["sentence"] != fact["sentence"]]
            distractors = []
            for candidate in other_sentences + generic_distractors:
                if len(distractors) >= 3:
                    break
                if candidate.lower() != fact["sentence"].lower() and candidate.lower() not in {
                    d.lower() for d in distractors
                }:
                    distractors.append(candidate)
            options = [fact["sentence"]] + distractors[:3]
            shift = idx % 4
            options = options[shift:] + options[:shift]
            snippet_words = " ".join(fact["sentence"].split()[:4]).rstrip(".,;:")
            questions.append(
                {
                    "question_id": f"q-{idx + 1}",
                    "question": (
                        f"Which statement in '{fact['topic']}' accurately completes the note "
                        f"starting with \"{snippet_words}...\"?"
                    ),
                    "question_type": "mcq",
                    "options": options,
                    "correct_answer": fact["sentence"],
                    "explanation": f"This exact fact is stated under '{fact['topic']}'.",
                    "topic": fact["topic"],
                    "difficulty": difficulty,
                    "source_evidence": fact["sentence"],
                }
            )

    return {
        "quiz_id": quiz_id,
        "note_id": note_id,
        "settings": {
            "question_count": number_of_questions,
            "difficulty": difficulty,
            "question_type": question_type,
            "time_limit_seconds": time_limit_seconds,
        },
        "questions": questions,
    }
