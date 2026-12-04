"""Data schemas and constants aligned with Task 2 QuizSchema and shared/CONTRACTS.md."""

from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field, field_validator, model_validator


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
    """Validated quiz question with strict grounding and evidence fields."""

    question_id: str
    question: str
    question_type: QuestionTypeItem
    options: list[str]
    correct_answer: str
    explanation: str
    topic: str
    difficulty: DifficultyLevel = "medium"
    source_evidence: str

    @field_validator(
        "question_id",
        "question",
        "correct_answer",
        "topic",
        "source_evidence",
    )
    @classmethod
    def must_not_be_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be empty.")
        return cleaned

    @field_validator("explanation")
    @classmethod
    def explanation_must_be_meaningful(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 10:
            raise ValueError("Explanation must be at least 10 characters long.")
        return cleaned

    @model_validator(mode="after")
    def validate_options_and_answer(self) -> "QuizQuestionSchema":
        cleaned_options: list[str] = []
        for opt in self.options:
            item = opt.strip()
            if item:
                cleaned_options.append(item)

        if self.question_type == "mcq":
            if len(cleaned_options) != 4:
                raise ValueError("MCQ questions must have exactly 4 non-empty options.")
            if len({opt.lower() for opt in cleaned_options}) != 4:
                raise ValueError("MCQ options must all be unique.")
            self.options = cleaned_options
            if self.correct_answer not in cleaned_options:
                ci_matches = [o for o in cleaned_options if o.lower() == self.correct_answer.lower()]
                if len(ci_matches) == 1:
                    self.correct_answer = ci_matches[0]
                else:
                    raise ValueError("correct_answer must match one of the options.")

        elif self.question_type == "true_false":
            normalized_lower = [opt.lower() for opt in cleaned_options]
            if normalized_lower not in (["true", "false"], ["false", "true"]):
                raise ValueError('True/False options must be ["True", "False"].')
            self.options = ["True", "False"]
            if self.correct_answer.lower() == "true":
                self.correct_answer = "True"
            elif self.correct_answer.lower() == "false":
                self.correct_answer = "False"
            else:
                raise ValueError('True/False correct_answer must be "True" or "False".')

        return self


class QuizSchema(BaseModel):
    """Complete quiz payload with quiz metadata, settings, and validated questions."""

    quiz_id: str = Field(..., min_length=1)
    note_id: str = Field(..., min_length=1)
    settings: QuizSettings
    questions: list[QuizQuestionSchema]

    @model_validator(mode="after")
    def validate_quiz_rules(self) -> "QuizSchema":
        expected = self.settings.question_count
        if len(self.questions) != expected:
            raise ValueError(f"Expected {expected} questions, got {len(self.questions)}.")

        ids = [q.question_id for q in self.questions]
        if len(set(ids)) != len(ids):
            raise ValueError("All question_id values must be unique.")

        prompts = [q.question.lower() for q in self.questions]
        if len(set(prompts)) != len(prompts):
            raise ValueError("Duplicate questions are not allowed.")

        if self.settings.question_type != "mixed":
            for q in self.questions:
                if q.question_type != self.settings.question_type:
                    raise ValueError(
                        f"Question {q.question_id} has type '{q.question_type}', "
                        f"expected '{self.settings.question_type}'."
                    )
        elif expected >= 2:
            types_present = {q.question_type for q in self.questions}
            if len(types_present) < 2:
                raise ValueError('Mixed quiz must include both "mcq" and "true_false" questions.')

        return self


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
    """Completed quiz attempt passed to Member 4 and saved for Member 5."""

    id: str
    noteId: str
    noteTitle: str
    subject: str
    difficulty: DifficultyLevel
    completedAt: str
    score: int = Field(..., ge=0)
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
    model: str | None = None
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
