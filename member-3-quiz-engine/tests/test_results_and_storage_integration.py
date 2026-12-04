"""Integration tests for Task 8: Member 4 Results compatibility & Member 5 persistence."""

from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
import unittest

import requests


ENGINE_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = ENGINE_DIR.parent
DATA_DIR = REPO_ROOT / "data" / "P3_StudyBuddy_Data"
M5_DIR = REPO_ROOT / "member-5-progress-dashboard"

if str(ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR))

HAS_M5_BACKEND = (M5_DIR / "backend" / "progress_service.py").exists()
if HAS_M5_BACKEND and str(M5_DIR) not in sys.path:
    sys.path.insert(0, str(M5_DIR))
    from backend.progress_service import build_progress_summary, read_attempts_from_disk  # noqa: E402

from quiz_grader import build_quiz_attempt, persist_attempt, to_progress_attempt_payload  # noqa: E402


CN_NOTE = {
    "id": "note-1",
    "title": "Computer Networks - Transport & IP",
    "subject": "Computer Networks",
    "content": (DATA_DIR / "notes_computer_networks.md").read_text(encoding="utf-8"),
}


def _sample_questions() -> list[dict]:
    return [
        {
            "question_id": "q-1",
            "question": "Which protocol guarantees ordered delivery?",
            "question_type": "mcq",
            "options": ["UDP", "TCP", "DNS", "IP"],
            "correct_answer": "TCP",
            "explanation": "TCP uses sequence numbers and acknowledgements.",
            "topic": "TCP vs UDP",
            "difficulty": "medium",
            "source_evidence": "TCP is connection-oriented and reliable",
        },
        {
            "question_id": "q-2",
            "question": "Which protocol is connectionless?",
            "question_type": "mcq",
            "options": ["TCP", "UDP", "HTTP", "SSH"],
            "correct_answer": "UDP",
            "explanation": "UDP sends datagrams without a connection.",
            "topic": "TCP vs UDP",
            "difficulty": "medium",
            "source_evidence": "UDP is connectionless",
        },
        {
            "question_id": "q-3",
            "question": "What lets private devices share one public IP?",
            "question_type": "mcq",
            "options": ["DNS", "NAT", "CIDR", "AIMD"],
            "correct_answer": "NAT",
            "explanation": "NAT translates private ranges to a public IP.",
            "topic": "IP addressing",
            "difficulty": "medium",
            "source_evidence": "NAT lets many private devices share one public IP.",
        },
    ]


class TestResultsAndStorageIntegration(unittest.TestCase):
    def test_completed_attempt_matches_task8_and_member4_contract(self) -> None:
        questions = _sample_questions()
        config = {"difficulty": "medium", "question_type": "mcq"}
        # q-1 correct, q-2 incorrect, q-3 unanswered
        user_answers = {"q-1": "TCP", "q-2": "HTTP", "q-3": ""}

        attempt = build_quiz_attempt(
            note=CN_NOTE,
            config=config,
            questions=questions,
            user_answers=user_answers,
            quiz_id="quiz-abc123",
            started_at="2026-12-04T12:00:00.000Z",
        )

        # Task 8 fields + project contract alignment
        self.assertEqual(attempt["id"], "attempt-quiz-abc123")
        self.assertEqual(attempt["attemptId"], "attempt-quiz-abc123")
        self.assertEqual(attempt["quizId"], "quiz-abc123")
        self.assertEqual(attempt["noteId"], "note-1")
        self.assertEqual(attempt["noteTitle"], "Computer Networks - Transport & IP")
        self.assertEqual(attempt["difficulty"], "medium")
        self.assertEqual(attempt["questionType"], "mcq")
        self.assertEqual(attempt["startedAt"], "2026-12-04T12:00:00.000Z")
        self.assertTrue(attempt["completedAt"].endswith("Z"))
        self.assertEqual(attempt["totalQuestions"], 3)
        self.assertEqual(attempt["totalCorrect"], 1)
        self.assertEqual(attempt["totalIncorrect"], 1)
        self.assertEqual(attempt["unansweredCount"], 1)
        self.assertEqual(attempt["score"], 1)

        # Member 4 Results invariants (must add up exactly)
        breakdown = attempt["topicBreakdown"]
        self.assertEqual(sum(v["correct"] for v in breakdown.values()), attempt["score"])
        self.assertEqual(sum(v["total"] for v in breakdown.values()), attempt["totalQuestions"])

        # Every answer has questionId, topic, correctAnswer, explanation, sourceExcerpt
        for ans in attempt["answers"]:
            self.assertTrue(ans["questionId"])
            self.assertTrue(ans["topic"])
            self.assertTrue(ans["correctAnswer"])
            self.assertTrue(ans["explanation"])
            self.assertTrue(ans["sourceExcerpt"])

    @unittest.skipUnless(HAS_M5_BACKEND, "Member 5 backend not present on this branch")
    def test_persists_to_member5_storage_and_prevents_duplicates(self) -> None:
        attempt = build_quiz_attempt(
            note=CN_NOTE,
            config={"difficulty": "medium", "question_type": "mcq"},
            questions=_sample_questions(),
            user_answers={"q-1": "TCP", "q-2": "UDP", "q-3": ""},
            quiz_id="quiz-dedup-1",
            started_at="2026-12-04T12:10:00.000Z",
        )

        with tempfile.TemporaryDirectory() as tmpdir:
            attempts_file = Path(tmpdir) / "attempts.json"

            # Save twice with the same quiz_id -> Member 5 must store only 1 record
            res1 = persist_attempt(attempt, attempts_file=attempts_file)
            res2 = persist_attempt(attempt, attempts_file=attempts_file)
            self.assertTrue(res1["saved"], res1)
            self.assertTrue(res2["saved"], res2)

            # Simulate page refresh: reload from disk using Member 5's service
            reloaded = read_attempts_from_disk(attempts_file)
            self.assertEqual(len(reloaded), 1)
            self.assertEqual(reloaded[0].attempt_id, "attempt-quiz-dedup-1")
            self.assertEqual(reloaded[0].score, 2)

            summary = build_progress_summary(reloaded)
            self.assertEqual(summary.total_attempts, 1)
            self.assertEqual(summary.overall_avg_pct, 66.7)

    def test_failed_save_never_pretends_success(self) -> None:
        attempt = build_quiz_attempt(
            note=CN_NOTE,
            config={"difficulty": "easy", "question_type": "mcq"},
            questions=_sample_questions(),
            user_answers={"q-1": "TCP"},
            quiz_id="quiz-fail-1",
        )

        # Case 1: Progress HTTP API unavailable
        def broken_post(*_args, **_kwargs):
            raise requests.ConnectionError("Connection refused")

        http_fail = persist_attempt(
            attempt,
            progress_api_url="http://127.0.0.1:8001",
            http_post=broken_post,
        )
        self.assertFalse(http_fail["saved"])
        self.assertIn("Could not save attempt", http_fail["error"])

        # Case 2: Progress HTTP API returns 500
        class _FailResp:
            status_code = 500

        server_fail = persist_attempt(
            attempt,
            progress_api_url="http://127.0.0.1:8001",
            http_post=lambda *_a, **_k: _FailResp(),
        )
        self.assertFalse(server_fail["saved"])
        self.assertIn("HTTP 500", server_fail["error"])

        # Case 3: Disk write failure (path points to a directory, not a file)
        with tempfile.TemporaryDirectory() as tmpdir:
            bad_path = Path(tmpdir)
            disk_fail = persist_attempt(attempt, attempts_file=bad_path)
            self.assertFalse(disk_fail["saved"])
            self.assertIn("Failed to save quiz attempt", disk_fail["error"])

        # Verify adapter shape matches Member 5 payload keys
        m5_payload = to_progress_attempt_payload(attempt)
        self.assertEqual(m5_payload["attempt_id"], "attempt-quiz-fail-1")
        self.assertIsInstance(m5_payload["topic_breakdown"], list)


if __name__ == "__main__":
    unittest.main()
