"""Unit tests for backend persistence, schemas, analytics, and FastAPI endpoints."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from pydantic import ValidationError

# Allow running tests from either repo root or member-5-progress-dashboard/
MODULE_ROOT = Path(__file__).resolve().parents[2]
if str(MODULE_ROOT) not in sys.path:
    sys.path.insert(0, str(MODULE_ROOT))

from backend.progress_service import (
    append_attempt,
    build_progress_summary,
    read_attempts_from_disk,
    seed_demo_attempts,
)
from backend.schemas import QuizAttemptIn

try:
    from fastapi.testclient import TestClient
    from backend.main import app

    HAS_FASTAPI = True
except ImportError:
    HAS_FASTAPI = False


class ProgressServiceTests(unittest.TestCase):
    """Verify persistent attempts.json storage and progress analytics."""

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.attempts_file = Path(self.temp_dir.name) / "attempts.json"

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_empty_or_missing_attempts_file_returns_zero_progress(self) -> None:
        attempts = read_attempts_from_disk(self.attempts_file)
        self.assertEqual(attempts, [])

        summary = build_progress_summary(attempts)
        self.assertEqual(summary.attempts, [])
        self.assertEqual(summary.total_attempts, 0)
        self.assertEqual(summary.overall_avg_pct, 0.0)
        self.assertEqual(summary.topic_stats, [])

    def test_append_attempt_persists_and_sorts_chronologically(self) -> None:
        later = QuizAttemptIn(
            attempt_id="att-2",
            note_id="note-dbms",
            note_title="DBMS",
            subject="DBMS",
            timestamp="2026-12-04T12:00:00Z",
            score=4,
            total_questions=5,
            topic_breakdown=[{"topic": "Normalization", "correct": 4, "total": 5}],
        )
        earlier = QuizAttemptIn(
            attempt_id="att-1",
            note_id="note-cn",
            note_title="Networks",
            subject="Computer Networks",
            timestamp="2026-12-03T09:30:00Z",
            score=2,
            total_questions=5,
            topic_breakdown=[{"topic": "TCP", "correct": 2, "total": 5}],
        )

        append_attempt(later, self.attempts_file)
        append_attempt(earlier, self.attempts_file)

        loaded = read_attempts_from_disk(self.attempts_file)
        self.assertEqual(len(loaded), 2)

        progress = build_progress_summary(loaded)
        self.assertEqual([a.attempt_id for a in progress.attempts], ["att-1", "att-2"])
        self.assertEqual(progress.total_attempts, 2)
        self.assertEqual(progress.overall_avg_pct, 60.0)  # (40.0 + 80.0) / 2

        # Lowest accuracy first; TCP is 40.0% (< 60 -> is_weak=True)
        self.assertEqual(progress.topic_stats[0].topic, "TCP")
        self.assertEqual(progress.topic_stats[0].accuracy_pct, 40.0)
        self.assertTrue(progress.topic_stats[0].is_weak)
        self.assertEqual(progress.topic_stats[1].topic, "Normalization")
        self.assertEqual(progress.topic_stats[1].accuracy_pct, 80.0)
        self.assertFalse(progress.topic_stats[1].is_weak)

    def test_weak_threshold_boundary_at_60_percent(self) -> None:
        attempt = QuizAttemptIn(
            attempt_id="att-boundary",
            note_id="note-1",
            note_title="Boundary Test",
            subject="OS",
            timestamp="2026-12-04T10:00:00Z",
            score=6,
            total_questions=10,
            topic_breakdown=[
                {"topic": "Exact60", "correct": 3, "total": 5},   # 60.0% -> NOT weak
                {"topic": "Below60", "correct": 2, "total": 5},   # 40.0% -> weak
            ],
        )
        progress = build_progress_summary([attempt])
        by_topic = {stat.topic: stat for stat in progress.topic_stats}
        self.assertFalse(by_topic["Exact60"].is_weak)
        self.assertTrue(by_topic["Below60"].is_weak)

    def test_seed_demo_attempts_populates_three_subjects_idempotently(self) -> None:
        ref_time = datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc)
        seeded = seed_demo_attempts(self.attempts_file, now=ref_time)
        self.assertEqual(len(seeded), 3)
        self.assertEqual(
            [item.subject for item in seeded],
            ["Computer Networks", "DBMS", "Operating Systems"],
        )

        # Re-seeding does not duplicate
        second = seed_demo_attempts(self.attempts_file, now=ref_time)
        self.assertEqual(len(second), 0)

        progress = build_progress_summary(read_attempts_from_disk(self.attempts_file))
        self.assertEqual(progress.total_attempts, 3)
        self.assertEqual(progress.overall_avg_pct, 75.8)  # (62.5 + 75.0 + 90.0) / 3
        weak = [t for t in progress.topic_stats if t.is_weak]
        self.assertEqual(len(weak), 2)
        self.assertLess(weak[0].accuracy_pct, 60.0)

    def test_schema_validation_rejects_invalid_scores_and_timestamps(self) -> None:
        with self.assertRaises(ValidationError):
            QuizAttemptIn(
                attempt_id="bad-1",
                note_id="n1",
                note_title="Bad",
                subject="DBMS",
                timestamp="not-a-timestamp",
                score=1,
                total_questions=2,
                topic_breakdown=[],
            )

        with self.assertRaises(ValidationError):
            QuizAttemptIn(
                attempt_id="bad-2",
                note_id="n1",
                note_title="Bad",
                subject="DBMS",
                timestamp="2026-12-04T10:00:00Z",
                score=5,
                total_questions=3,
                topic_breakdown=[],
            )


@unittest.skipUnless(HAS_FASTAPI, "FastAPI is not installed in this Python environment")
class FastAPIEndpointsTests(unittest.TestCase):
    """End-to-end HTTP tests against FastAPI TestClient."""

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.attempts_file = Path(self.temp_dir.name) / "attempts.json"
        self.prev_env = os.environ.get("STUDYBUDDY_ATTEMPTS_FILE")
        os.environ["STUDYBUDDY_ATTEMPTS_FILE"] = str(self.attempts_file)
        self.client = TestClient(app)

    def tearDown(self) -> None:
        if self.prev_env is None:
            os.environ.pop("STUDYBUDDY_ATTEMPTS_FILE", None)
        else:
            os.environ["STUDYBUDDY_ATTEMPTS_FILE"] = self.prev_env
        self.temp_dir.cleanup()

    def test_seed_post_and_get_progress_endpoints(self) -> None:
        seed_resp = self.client.post("/api/progress/seed")
        self.assertEqual(seed_resp.status_code, 201)
        self.assertEqual(seed_resp.json()["total_attempts"], 3)

        post_resp = self.client.post(
            "/api/attempts",
            json={
                "attempt_id": "live-attempt-1",
                "note_id": "note-os",
                "note_title": "OS Memory",
                "subject": "Operating Systems",
                "timestamp": "2026-12-05T08:00:00Z",
                "score": 4,
                "total_questions": 5,
                "topic_breakdown": [{"topic": "Paging", "correct": 4, "total": 5}],
            },
        )
        self.assertEqual(post_resp.status_code, 201)

        prog_resp = self.client.get("/api/progress")
        self.assertEqual(prog_resp.status_code, 200)
        data = prog_resp.json()
        self.assertEqual(data["total_attempts"], 4)
        self.assertEqual(data["attempts"][-1]["attempt_id"], "live-attempt-1")


if __name__ == "__main__":
    unittest.main()
