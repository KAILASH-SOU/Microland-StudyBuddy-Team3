"""Unit tests for the Progress Dashboard frontend API client and formatting helpers."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import requests

FRONTEND_DIR = Path(__file__).resolve().parents[1]
if str(FRONTEND_DIR) not in sys.path:
    sys.path.insert(0, str(FRONTEND_DIR))

from progress_api import (  # noqa: E402
    ProgressAPIError,
    build_history_rows,
    build_trend_rows,
    extract_subjects,
    fetch_progress,
    get_weakest_topic,
    seed_sample_attempts,
)


class FrontendHelperTests(unittest.TestCase):
    """Tests for API calls, error handling, and Streamlit table/chart formatters."""

    @patch("progress_api.requests.get")
    def test_fetch_progress_raises_clean_error_when_backend_offline(self, mock_get: MagicMock) -> None:
        mock_get.side_effect = requests.exceptions.ConnectionError("Connection refused")
        with self.assertRaises(ProgressAPIError) as ctx:
            fetch_progress("http://localhost:8000")
        self.assertIn("Could not connect", str(ctx.exception))

    @patch("progress_api.requests.post")
    def test_seed_sample_attempts_calls_post_seed(self, mock_post: MagicMock) -> None:
        mock_resp = MagicMock()
        mock_resp.json.return_value = {"seeded_count": 3, "total_attempts": 3}
        mock_post.return_value = mock_resp

        result = seed_sample_attempts("http://localhost:8000")
        mock_post.assert_called_once_with("http://localhost:8000/api/progress/seed", timeout=5.0)
        self.assertEqual(result["seeded_count"], 3)

    def test_get_weakest_topic_returns_lowest_accuracy_topic(self) -> None:
        name, delta = get_weakest_topic(
            [
                {"topic": "ACID Properties", "accuracy_pct": 100.0, "is_weak": False},
                {"topic": "Concurrency & Locking", "accuracy_pct": 33.3, "is_weak": True},
            ]
        )
        self.assertEqual(name, "Concurrency & Locking")
        self.assertEqual(delta, "33.3% (Needs Work)")

        empty_name, empty_delta = get_weakest_topic([])
        self.assertEqual(empty_name, "No topics yet")
        self.assertIsNone(empty_delta)

    def test_build_trend_rows_and_history_rows_with_subject_filter(self) -> None:
        attempts = [
            {
                "attempt_id": "a-1",
                "note_id": "n-1",
                "note_title": "Computer Networks",
                "subject": "Computer Networks",
                "timestamp": "2026-12-01T10:00:00Z",
                "score": 5,
                "total_questions": 8,
                "percentage": 62.5,
            },
            {
                "attempt_id": "a-2",
                "note_id": "n-2",
                "note_title": "DBMS",
                "subject": "DBMS",
                "timestamp": "2026-12-02T10:00:00Z",
                "score": 6,
                "total_questions": 8,
                "percentage": 75.0,
            },
        ]

        trend = build_trend_rows(attempts)
        self.assertEqual(len(trend), 2)
        self.assertEqual(trend[0]["Score (%)"], 62.5)
        self.assertEqual(trend[1]["Score (%)"], 75.0)

        self.assertEqual(extract_subjects(attempts), ["Computer Networks", "DBMS"])

        all_history = build_history_rows(attempts, "All Subjects")
        self.assertEqual(len(all_history), 2)
        self.assertEqual(all_history[0]["Note Title"], "DBMS")  # newest first

        dbms_only = build_history_rows(attempts, "DBMS")
        self.assertEqual(len(dbms_only), 1)
        self.assertEqual(dbms_only[0]["Score"], "6/8")
        self.assertEqual(dbms_only[0]["Percentage"], "75.0%")


if __name__ == "__main__":
    unittest.main()
