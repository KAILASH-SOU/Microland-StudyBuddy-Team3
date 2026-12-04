"""Pydantic schemas for quiz attempts and progress analytics endpoints."""

from __future__ import annotations

from datetime import datetime
from typing import List

from pydantic import BaseModel, Field, field_validator, model_validator


class TopicBreakdownItem(BaseModel):
    """Per-topic score breakdown within a single quiz attempt."""

    topic: str = Field(..., min_length=1, description="Topic tag name")
    correct: int = Field(..., ge=0, description="Correct answers for this topic")
    total: int = Field(..., gt=0, description="Total questions for this topic")

    @field_validator("topic")
    @classmethod
    def strip_topic(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("topic must not be blank")
        return cleaned

    @model_validator(mode="after")
    def validate_correct_lte_total(self) -> "TopicBreakdownItem":
        if self.correct > self.total:
            raise ValueError("topic correct count cannot exceed topic total")
        return self


class QuizAttemptIn(BaseModel):
    """Payload accepted by POST /api/attempts."""

    attempt_id: str = Field(..., min_length=1)
    note_id: str = Field(..., min_length=1)
    note_title: str = Field(..., min_length=1)
    subject: str = Field(..., min_length=1)
    timestamp: str = Field(..., min_length=1, description="ISO 8601 timestamp")
    score: int = Field(..., ge=0)
    total_questions: int = Field(..., gt=0)
    topic_breakdown: List[TopicBreakdownItem] = Field(default_factory=list)

    @field_validator("attempt_id", "note_id", "note_title", "subject")
    @classmethod
    def strip_non_empty(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("field must not be blank")
        return cleaned

    @field_validator("timestamp")
    @classmethod
    def validate_iso_timestamp(cls, value: str) -> str:
        cleaned = value.strip()
        normalized = cleaned[:-1] + "+00:00" if cleaned.endswith("Z") else cleaned
        try:
            datetime.fromisoformat(normalized)
        except ValueError as exc:
            raise ValueError("timestamp must be a valid ISO 8601 datetime string") from exc
        return cleaned

    @model_validator(mode="after")
    def validate_score_bounds(self) -> "QuizAttemptIn":
        if self.score > self.total_questions:
            raise ValueError("score cannot exceed total_questions")
        return self


class QuizAttemptOut(QuizAttemptIn):
    """Serialized quiz attempt returned in progress responses."""

    percentage: float = Field(..., ge=0.0, le=100.0)


class TopicStat(BaseModel):
    """Aggregated topic performance across all saved attempts."""

    topic: str
    correct: int = Field(..., ge=0)
    total: int = Field(..., gt=0)
    accuracy_pct: float = Field(..., ge=0.0, le=100.0)
    is_weak: bool


class ProgressResponse(BaseModel):
    """Response payload for GET /api/progress."""

    attempts: List[QuizAttemptOut]
    total_attempts: int = Field(..., ge=0)
    overall_avg_pct: float = Field(..., ge=0.0, le=100.0)
    topic_stats: List[TopicStat]


class SeedResponse(BaseModel):
    """Response payload for POST /api/progress/seed."""

    message: str
    seeded_count: int = Field(..., ge=0)
    total_attempts: int = Field(..., ge=0)
    attempts: List[QuizAttemptOut]
