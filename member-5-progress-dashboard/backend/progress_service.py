"""Persistent storage and analytics logic for StudyBuddy quiz attempts."""

from __future__ import annotations

import json
import os
import tempfile
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

try:
    from .schemas import ProgressResponse, QuizAttemptIn, QuizAttemptOut, TopicStat
except ImportError:  # pragma: no cover - supports running directly inside backend/
    from schemas import ProgressResponse, QuizAttemptIn, QuizAttemptOut, TopicStat

DEFAULT_ATTEMPTS_FILE = Path(__file__).resolve().parent / "attempts.json"
WEAK_TOPIC_THRESHOLD_PCT = 60.0

_FILE_LOCK = threading.Lock()


def get_attempts_file_path(custom_path: Optional[Path] = None) -> Path:
    """Resolve the path to attempts.json, honoring STUDYBUDDY_ATTEMPTS_FILE if set."""
    if custom_path is not None:
        return Path(custom_path)
    env_path = os.getenv("STUDYBUDDY_ATTEMPTS_FILE")
    if env_path:
        return Path(env_path)
    return DEFAULT_ATTEMPTS_FILE


def parse_timestamp(ts: str) -> datetime:
    """Parse an ISO 8601 timestamp string into a timezone-aware datetime."""
    cleaned = ts.strip()
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    dt = datetime.fromisoformat(cleaned)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def compute_percentage(correct: int, total: int) -> float:
    """Compute percentage rounded to 1 decimal place."""
    if total <= 0:
        return 0.0
    return round((correct / total) * 100.0, 1)


def to_attempt_out(attempt: QuizAttemptIn) -> QuizAttemptOut:
    """Attach computed percentage to a validated quiz attempt."""
    data = attempt.model_dump()
    data["percentage"] = compute_percentage(attempt.score, attempt.total_questions)
    return QuizAttemptOut(**data)


def read_attempts_from_disk(file_path: Optional[Path] = None) -> List[QuizAttemptIn]:
    """Load and validate attempts from attempts.json safely."""
    path = get_attempts_file_path(file_path)
    with _FILE_LOCK:
        if not path.exists():
            return []
        try:
            raw_text = path.read_text(encoding="utf-8").strip()
            if not raw_text:
                return []
            raw_data = json.loads(raw_text)
        except (OSError, json.JSONDecodeError):
            return []

    if not isinstance(raw_data, list):
        return []

    attempts: List[QuizAttemptIn] = []
    for item in raw_data:
        try:
            attempts.append(QuizAttemptIn(**item))
        except Exception:
            # Skip malformed entries rather than crashing the dashboard.
            continue
    return attempts


def write_attempts_to_disk(attempts: List[QuizAttemptIn], file_path: Optional[Path] = None) -> None:
    """Atomically persist the attempts list to attempts.json."""
    path = get_attempts_file_path(file_path)
    payload = [attempt.model_dump() for attempt in attempts]

    with _FILE_LOCK:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), prefix=".attempts_", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, indent=2)
                handle.write("\n")
            os.replace(tmp_name, path)
        except Exception:
            if os.path.exists(tmp_name):
                os.remove(tmp_name)
            raise


def append_attempt(attempt: QuizAttemptIn, file_path: Optional[Path] = None) -> QuizAttemptOut:
    """Append a new quiz attempt (or replace an existing one with the same attempt_id) and persist."""
    existing = read_attempts_from_disk(file_path)
    updated = [item for item in existing if item.attempt_id != attempt.attempt_id]
    updated.append(attempt)
    write_attempts_to_disk(updated, file_path)
    return to_attempt_out(attempt)


def build_progress_summary(
    attempts: List[QuizAttemptIn],
    weak_threshold_pct: float = WEAK_TOPIC_THRESHOLD_PCT,
) -> ProgressResponse:
    """Sort attempts chronologically and aggregate overall + topic-level metrics."""
    sorted_attempts = sorted(attempts, key=lambda item: parse_timestamp(item.timestamp))
    attempt_outs = [to_attempt_out(item) for item in sorted_attempts]
    total_attempts = len(attempt_outs)

    if total_attempts == 0:
        return ProgressResponse(
            attempts=[],
            total_attempts=0,
            overall_avg_pct=0.0,
            topic_stats=[],
        )

    overall_avg_pct = round(
        sum(item.percentage for item in attempt_outs) / total_attempts,
        1,
    )

    topic_buckets: Dict[str, Dict[str, Any]] = {}
    for attempt in sorted_attempts:
        for breakdown in attempt.topic_breakdown:
            key = breakdown.topic.strip().lower()
            if key not in topic_buckets:
                topic_buckets[key] = {
                    "topic": breakdown.topic.strip(),
                    "correct": 0,
                    "total": 0,
                }
            topic_buckets[key]["correct"] += breakdown.correct
            topic_buckets[key]["total"] += breakdown.total

    topic_stats: List[TopicStat] = []
    for bucket in topic_buckets.values():
        accuracy_pct = compute_percentage(bucket["correct"], bucket["total"])
        topic_stats.append(
            TopicStat(
                topic=bucket["topic"],
                correct=bucket["correct"],
                total=bucket["total"],
                accuracy_pct=accuracy_pct,
                is_weak=accuracy_pct < weak_threshold_pct,
            )
        )

    # Lowest accuracy first so weak topics appear at the top.
    topic_stats.sort(key=lambda stat: (stat.accuracy_pct, -stat.total, stat.topic.lower()))

    return ProgressResponse(
        attempts=attempt_outs,
        total_attempts=total_attempts,
        overall_avg_pct=overall_avg_pct,
        topic_stats=topic_stats,
    )


def create_demo_attempts(now: Optional[datetime] = None) -> List[QuizAttemptIn]:
    """Build 3 realistic sample attempts across Computer Networks, DBMS, and Operating Systems."""
    ref = now or datetime.now(timezone.utc)
    return [
        QuizAttemptIn(
            attempt_id="demo-attempt-cn-1",
            note_id="note-computer-networks",
            note_title="Computer Networks - Transport Layer & IP Basics",
            subject="Computer Networks",
            timestamp=(ref - timedelta(days=3)).isoformat().replace("+00:00", "Z"),
            score=5,
            total_questions=8,
            topic_breakdown=[
                {"topic": "Transport Layer (TCP/UDP)", "correct": 3, "total": 4},
                {"topic": "IP Addressing & Subnetting", "correct": 1, "total": 3},
                {"topic": "Congestion Control", "correct": 1, "total": 1},
            ],
        ),
        QuizAttemptIn(
            attempt_id="demo-attempt-dbms-2",
            note_id="note-dbms",
            note_title="DBMS - Normalization & Transactions",
            subject="DBMS",
            timestamp=(ref - timedelta(days=1, hours=12)).isoformat().replace("+00:00", "Z"),
            score=6,
            total_questions=8,
            topic_breakdown=[
                {"topic": "Normal Forms (1NF-BCNF)", "correct": 3, "total": 3},
                {"topic": "ACID Properties", "correct": 2, "total": 2},
                {"topic": "Concurrency & Locking", "correct": 1, "total": 3},
            ],
        ),
        QuizAttemptIn(
            attempt_id="demo-attempt-os-3",
            note_id="note-operating-systems",
            note_title="Operating Systems - CPU Scheduling & Deadlocks",
            subject="Operating Systems",
            timestamp=(ref - timedelta(hours=4)).isoformat().replace("+00:00", "Z"),
            score=9,
            total_questions=10,
            topic_breakdown=[
                {"topic": "CPU Scheduling Algorithms", "correct": 4, "total": 4},
                {"topic": "Deadlock Conditions & Prevention", "correct": 3, "total": 4},
                {"topic": "Banker's Algorithm", "correct": 2, "total": 2},
            ],
        ),
    ]


def seed_demo_attempts(
    file_path: Optional[Path] = None,
    replace: bool = False,
    now: Optional[datetime] = None,
) -> List[QuizAttemptOut]:
    """Populate attempts.json with 3 demo attempts without duplicating demo IDs."""
    demo_attempts = create_demo_attempts(now=now)
    if replace:
        write_attempts_to_disk(demo_attempts, file_path)
        return [to_attempt_out(item) for item in demo_attempts]

    existing = read_attempts_from_disk(file_path)
    existing_ids = {item.attempt_id for item in existing}
    new_items = [item for item in demo_attempts if item.attempt_id not in existing_ids]
    combined = existing + new_items
    write_attempts_to_disk(combined, file_path)
    return [to_attempt_out(item) for item in new_items]
