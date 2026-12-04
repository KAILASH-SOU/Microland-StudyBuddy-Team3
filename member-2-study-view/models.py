"""Data models, constants, and custom exceptions for Member 2 – Study View."""

from dataclasses import dataclass, field
from typing import Any, Dict, List

MIN_FLASHCARDS = 8
MAX_NOTE_CHARS = 20000


class StudyViewError(Exception):
    """Base exception for all Study View errors."""


class EmptyNoteError(StudyViewError):
    """Raised when the provided note content is empty or whitespace-only."""


class NoteTooLongError(StudyViewError):
    """Raised when a note exceeds the allowed character limit in strict mode."""


class LLMServiceError(StudyViewError):
    """Raised when the LLM API call fails (missing key, timeout, rate limit, HTTP error)."""


class ValidationError(StudyViewError):
    """Raised when LLM output is malformed JSON, missing fields, or fails rules."""


@dataclass
class KeyConcept:
    """Single key concept extracted from a note."""

    term: str
    description: str

    def to_dict(self) -> Dict[str, str]:
        return {"term": self.term, "description": self.description}


@dataclass
class Flashcard:
    """Single study flashcard grounded in the selected note."""

    id: str
    front: str
    back: str
    topic: str

    def to_dict(self) -> Dict[str, str]:
        return {
            "id": self.id,
            "front": self.front,
            "back": self.back,
            "topic": self.topic,
        }


@dataclass
class StudyMaterial:
    """Contract-aligned output owned by Member 2 (see shared/CONTRACTS.md)."""

    note_id: str
    summary: str = ""
    key_concepts: List[KeyConcept] = field(default_factory=list)
    flashcards: List[Flashcard] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "noteId": self.note_id,
            "summary": self.summary,
            "keyConcepts": [c.to_dict() for c in self.key_concepts],
            "flashcards": [f.to_dict() for f in self.flashcards],
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "StudyMaterial":
        concepts = [
            KeyConcept(
                term=str(c.get("term", "")).strip(),
                description=str(c.get("description", "")).strip(),
            )
            for c in data.get("keyConcepts", [])
            if isinstance(c, dict)
        ]
        cards = [
            Flashcard(
                id=str(f.get("id", "")).strip(),
                front=str(f.get("front", "")).strip(),
                back=str(f.get("back", "")).strip(),
                topic=str(f.get("topic", "")).strip(),
            )
            for f in data.get("flashcards", [])
            if isinstance(f, dict)
        ]
        return cls(
            note_id=str(data.get("noteId", "")).strip(),
            summary=str(data.get("summary", "")).strip(),
            key_concepts=concepts,
            flashcards=cards,
        )
