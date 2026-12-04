"""FastAPI application for StudyBuddy quiz attempt persistence and progress analytics."""

from __future__ import annotations

from typing import Optional

from fastapi import FastAPI, Query, status
from fastapi.middleware.cors import CORSMiddleware

try:
    from .progress_service import (
        append_attempt,
        build_progress_summary,
        read_attempts_from_disk,
        seed_demo_attempts,
    )
    from .schemas import ProgressResponse, QuizAttemptIn, QuizAttemptOut, SeedResponse
except ImportError:  # pragma: no cover - supports `uvicorn main:app` inside backend/
    from progress_service import (
        append_attempt,
        build_progress_summary,
        read_attempts_from_disk,
        seed_demo_attempts,
    )
    from schemas import ProgressResponse, QuizAttemptIn, QuizAttemptOut, SeedResponse

app = FastAPI(
    title="StudyBuddy Progress API",
    description="Backend API for persisting quiz attempts and computing progress analytics.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health_check() -> dict:
    """Simple health probe for frontend connectivity checks."""
    return {"status": "ok"}


@app.post(
    "/api/attempts",
    response_model=QuizAttemptOut,
    status_code=status.HTTP_201_CREATED,
)
def create_attempt(attempt: QuizAttemptIn) -> QuizAttemptOut:
    """Persist a completed quiz attempt to attempts.json."""
    return append_attempt(attempt)


@app.get("/api/progress", response_model=ProgressResponse)
def get_progress(
    subject: Optional[str] = Query(
        default=None,
        description="Optional subject filter (e.g., 'Computer Networks', 'DBMS', 'Operating Systems').",
    ),
) -> ProgressResponse:
    """Read attempts.json and return chronological attempts and topic-level analytics."""
    attempts = read_attempts_from_disk()
    if subject and subject.strip() and subject.strip().lower() != "all":
        target = subject.strip().lower()
        attempts = [item for item in attempts if item.subject.strip().lower() == target]
    return build_progress_summary(attempts)


@app.post(
    "/api/progress/seed",
    response_model=SeedResponse,
    status_code=status.HTTP_201_CREATED,
)
def seed_progress(
    replace: bool = Query(
        default=False,
        description="If true, replace existing attempts.json with the 3 demo attempts.",
    ),
) -> SeedResponse:
    """Populate attempts.json with 3 sample attempts across CN, DBMS, and OS."""
    seeded = seed_demo_attempts(replace=replace)
    all_attempts = build_progress_summary(read_attempts_from_disk()).attempts
    return SeedResponse(
        message=f"Seeded {len(seeded)} sample attempt(s).",
        seeded_count=len(seeded),
        total_attempts=len(all_attempts),
        attempts=all_attempts,
    )
