"""Data schemas and constants aligned with Task 2 QuizSchema and shared/CONTRACTS.md."""

from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field, field_validator


DifficultyLevel = Literal["easy", "medium", "hard"]
QuestionTypeConfig = Literal["mcq", "true_false", "mixed"]
QuestionTypeItem = Literal["mcq", "true_false"]

MIN_QUESTION_COUNT = 5
MAX_QUESTION_COUNT = 10
DEFAULT_SECONDS_PER_QUESTION = 30


class NoteInput(BaseModel):
    """Note structure received from Member 1."""

    id: str = Field(..., min_length=1)
    title: str = Field(..., min_length=1)
    subject: str = Field(default="General")
    content: str = Field(..., min_length=1)
    sourceType: Literal["file", "text"] = "text"
    createdAt: str = ""

    @field_validator("content", "title", "id")
    @classmethod
    def must_not_be_blank(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("Field must not be empty.")
        return value.strip()


class QuizSettings(BaseModel):
    """Quiz configuration settings."""

    question_count: int = Field(default=5, ge=MIN_QUESTION_COUNT, le=MAX_QUESTION_COUNT)
    difficulty: DifficultyLevel = "medium"
    question_type: QuestionTypeConfig = "mcq"
    time_limit_seconds: int = Field(default=300, ge=30, le=3600)


class QuizQuestionSchema(BaseModel):
    """Structured quiz question fields aligned with Task 2 QuizSchema."""

    question_id: str = Field(..., min_length=1)
    question: str = Field(..., min_length=1)
    question_type: QuestionTypeItem
    options: list[str]
    correct_answer: str = Field(..., min_length=1)
    explanation: str = Field(..., min_length=1)
    topic: str = Field(..., min_length=1)
    difficulty: DifficultyLevel = "medium"
    source_evidence: str = Field(..., min_length=1)


class QuizSchema(BaseModel):
    """Complete quiz payload structure (full validation runs in quiz_validator.py)."""

    quiz_id: str = Field(..., min_length=1)
    note_id: str = Field(..., min_length=1)
    settings: QuizSettings
    questions: list[QuizQuestionSchema]


class TopicScore(BaseModel):
    """Topic-level score breakdown for Member 4 & Member 5."""

    correct: int = Field(..., ge=0)
    total: int = Field(..., ge=0)


class AnswerRecord(BaseModel):
    """Per-question student answer review item matching shared/CONTRACTS.md."""

    questionId: str
    question: str
    topic: str
    selectedAnswer: str
    correctAnswer: str
    isCorrect: bool
    explanation: str
    sourceExcerpt: str = ""


class QuizAttempt(BaseModel):
    """Completed quiz attempt passed to Member 4 and persisted via Member 5."""

    id: str
    attemptId: str = ""
    quizId: str = ""
    noteId: str
    noteTitle: str
    subject: str
    difficulty: DifficultyLevel
    questionType: QuestionTypeConfig = "mcq"
    startedAt: str = ""
    completedAt: str
    score: int = Field(..., ge=0)
    totalCorrect: int = Field(default=0, ge=0)
    totalIncorrect: int = Field(default=0, ge=0)
    unansweredCount: int = Field(default=0, ge=0)
    totalQuestions: int = Field(..., ge=1)
    percentage: int = Field(..., ge=0, le=100)
    topicBreakdown: dict[str, TopicScore]
    answers: list[AnswerRecord]


class GenerateQuizRequest(BaseModel):
    """FastAPI request payload for quiz generation."""

    note_id: str = "note-1"
    note_title: str = "Study Note"
    note_text: str = Field(..., min_length=1)
    number_of_questions: int = Field(default=5, ge=MIN_QUESTION_COUNT, le=MAX_QUESTION_COUNT)
    difficulty: DifficultyLevel = "medium"
    question_type: QuestionTypeConfig = "mcq"
    time_limit_seconds: int | None = Field(default=None, ge=30, le=3600)
    apiKey: str | None = None
    provider: str | None = None
    model: str | None = None
    baseUrl: str | None = None
    allowOfflineFallback: bool = False


class PublicQuizQuestion(BaseModel):
    """Sanitized question sent to the browser without answer, explanation, or evidence."""

    question_id: str
    question: str
    question_type: QuestionTypeItem
    options: list[str]
    topic: str
    difficulty: DifficultyLevel = "medium"


class PublicQuizSchema(BaseModel):
    """Sanitized quiz returned by FastAPI while keeping the answer key server-side."""

    quiz_id: str = Field(..., min_length=1)
    note_id: str = Field(..., min_length=1)
    settings: QuizSettings
    questions: list[PublicQuizQuestion]


class GradeQuizRequest(BaseModel):
    """FastAPI request payload for grading a completed quiz (by quiz_id or full quiz)."""

    note: NoteInput
    quiz_id: str | None = None
    quiz: QuizSchema | None = None
    userAnswers: dict[str, str] = Field(default_factory=dict)
    startedAt: str | None = None
    persist: bool = True
    progressApiUrl: str | None = None
