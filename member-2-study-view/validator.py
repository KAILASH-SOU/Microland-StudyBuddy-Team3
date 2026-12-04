"""Input normalization and strict LLM JSON validation for Study View."""

import hashlib
import json
import re
from typing import Any, Dict, List

try:
    from .models import (
        MAX_NOTE_CHARS,
        MIN_FLASHCARDS,
        EmptyNoteError,
        Flashcard,
        KeyConcept,
        NoteTooLongError,
        ValidationError,
    )
except ImportError:
    from models import (
        MAX_NOTE_CHARS,
        MIN_FLASHCARDS,
        EmptyNoteError,
        Flashcard,
        KeyConcept,
        NoteTooLongError,
        ValidationError,
    )


def compute_content_hash(content: str) -> str:
    """Return a stable SHA-256 hex digest of normalized note text."""
    return hashlib.sha256(content.strip().encode("utf-8")).hexdigest()


def prepare_note_input(
    note: Dict[str, Any],
    max_chars: int = MAX_NOTE_CHARS,
    reject_oversized: bool = False,
) -> Dict[str, Any]:
    """Validate and normalize a Note dict from Member 1 or pasted user input.

    - Rejects empty or whitespace-only content with EmptyNoteError.
    - Handles excessively long input gracefully by truncating on a line/word
      boundary (or raising NoteTooLongError if reject_oversized=True).
    """
    if not isinstance(note, dict):
        raise EmptyNoteError("No note was provided.")

    raw_content = note.get("content")
    if not isinstance(raw_content, str) or not raw_content.strip():
        raise EmptyNoteError("The selected note is empty. Please add or paste study notes first.")

    cleaned_content = raw_content.strip()
    original_length = len(cleaned_content)
    was_truncated = False

    if original_length > max_chars:
        if reject_oversized:
            raise NoteTooLongError(
                f"Note is too long ({original_length} characters). Maximum allowed is {max_chars}."
            )
        truncated = cleaned_content[:max_chars]
        last_newline = truncated.rfind("\n")
        if last_newline > int(max_chars * 0.7):
            truncated = truncated[:last_newline]
        else:
            last_space = truncated.rfind(" ")
            if last_space > int(max_chars * 0.7):
                truncated = truncated[:last_space]
        cleaned_content = truncated.strip()
        was_truncated = True

    content_hash = compute_content_hash(cleaned_content)
    note_id = str(note.get("id") or "").strip() or f"pasted-{content_hash[:10]}"
    title = str(note.get("title") or "").strip() or "Untitled Study Note"
    subject = str(note.get("subject") or "").strip() or "General"
    source_type = str(note.get("sourceType") or "text").strip()
    created_at = str(note.get("createdAt") or "").strip()

    return {
        "id": note_id,
        "title": title,
        "subject": subject,
        "content": cleaned_content,
        "sourceType": source_type,
        "createdAt": created_at,
        "contentHash": content_hash,
        "wasTruncated": was_truncated,
        "originalLength": original_length,
    }


def parse_json_response(raw_text: str) -> Dict[str, Any]:
    """Parse raw LLM output into a JSON dict, stripping optional code fences."""
    if not isinstance(raw_text, str) or not raw_text.strip():
        raise ValidationError("LLM returned an empty response.")

    text = raw_text.strip()

    # Strip ```json ... ``` or ``` ... ``` wrappers if the model added them.
    fence_match = re.match(r"^```(?:json)?\s*(.*?)\s*```$", text, flags=re.DOTALL | re.IGNORECASE)
    if fence_match:
        text = fence_match.group(1).strip()

    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        # Fallback: extract outermost {...} block if extra prose surrounded the JSON.
        start = text.find("{")
        end = text.rfind("}")
        if start == -1 or end == -1 or end <= start:
            raise ValidationError("LLM response was not valid JSON.")
        try:
            parsed = json.loads(text[start : end + 1])
        except json.JSONDecodeError as exc:
            raise ValidationError(f"LLM response contained malformed JSON: {exc}") from exc

    if not isinstance(parsed, dict):
        raise ValidationError("LLM JSON root must be an object.")
    return parsed


def validate_summary_payload(data: Dict[str, Any]) -> Dict[str, Any]:
    """Validate summary and keyConcepts returned by the LLM."""
    if not isinstance(data, dict):
        raise ValidationError("Summary payload must be a JSON object.")

    summary = data.get("summary")
    if not isinstance(summary, str) or not summary.strip():
        raise ValidationError("LLM output is missing a non-empty 'summary' field.")

    raw_concepts = data.get("keyConcepts")
    if not isinstance(raw_concepts, list) or len(raw_concepts) == 0:
        raise ValidationError("LLM output must include a non-empty 'keyConcepts' list.")

    concepts: List[KeyConcept] = []
    seen_terms = set()
    for item in raw_concepts:
        if not isinstance(item, dict):
            continue
        term = str(item.get("term", "")).strip()
        description = str(item.get("description", "")).strip()
        if not term or not description:
            continue
        key = term.lower()
        if key in seen_terms:
            continue
        seen_terms.add(key)
        concepts.append(KeyConcept(term=term, description=description))

    if not concepts:
        raise ValidationError("No valid key concepts with both 'term' and 'description' were found.")

    return {
        "summary": summary.strip(),
        "keyConcepts": [c.to_dict() for c in concepts],
    }


def validate_flashcards_payload(
    data: Dict[str, Any],
    min_cards: int = MIN_FLASHCARDS,
) -> List[Dict[str, str]]:
    """Validate that flashcards are well-formed and meet the minimum count."""
    if not isinstance(data, dict):
        raise ValidationError("Flashcards payload must be a JSON object.")

    raw_cards = data.get("flashcards")
    if not isinstance(raw_cards, list):
        raise ValidationError("LLM output is missing a 'flashcards' list.")

    valid_cards: List[Flashcard] = []
    seen_fronts = set()

    for idx, item in enumerate(raw_cards, start=1):
        if not isinstance(item, dict):
            continue
        front = str(item.get("front", "")).strip()
        back = str(item.get("back", "")).strip()
        topic = str(item.get("topic", "")).strip() or "General"
        if not front or not back:
            continue
        front_key = front.lower()
        if front_key in seen_fronts:
            continue
        seen_fronts.add(front_key)

        card_id = f"fc-{len(valid_cards) + 1}"
        valid_cards.append(Flashcard(id=card_id, front=front, back=back, topic=topic))

    if len(valid_cards) < min_cards:
        raise ValidationError(
            f"Expected at least {min_cards} valid flashcards, but received {len(valid_cards)}."
        )

    return [card.to_dict() for card in valid_cards]
