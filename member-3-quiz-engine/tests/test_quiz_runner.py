"""Unit tests for Task 7: Per-Question Runner, 30s Timer, Privacy, and Edge Cases."""

from __future__ import annotations

from pathlib import Path
import sys
import unittest


ENGINE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ENGINE_DIR.parent / "data" / "P3_StudyBuddy_Data"

if str(ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR))

from quiz_grader import build_quiz_attempt  # noqa: E402
from quiz_runner import (  # noqa: E402
    advance_question,
    complete_quiz_session,
    create_quiz_session,
    get_current_question,
    get_remaining_seconds,
    handle_question_timeout,
    sanitize_public_questions,
    select_answer,
)


CN_NOTE = {
    "id": "note-1",
    "title": "Computer Networks - Transport & IP",
    "subject": "Computer Networks",
    "content": (DATA_DIR / "notes_computer_networks.md").read_text(encoding="utf-8"),
}


def _sample_full_quiz() -> dict:
    return {
        "quiz_id": "quiz-run-1",
        "note_id": "note-1",
        "settings": {
            "question_count": 3,
            "difficulty": "medium",
            "question_type": "mcq",
            "time_limit_seconds": 90,
        },
        "questions": [
            {
                "question_id": "q-101",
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
                "question_id": "q-102",
                "question": "Which protocol is connectionless?",
                "question_type": "mcq",
                "options": ["TCP", "UDP", "HTTP", "SSH"],
                "correct_answer": "UDP",
                "explanation": "UDP has lower overhead and no delivery guarantee.",
                "topic": "TCP vs UDP",
                "difficulty": "medium",
                "source_evidence": "UDP is connectionless",
            },
            {
                "question_id": "q-103",
                "question": "What lets private devices share one public IP?",
                "question_type": "mcq",
                "options": ["DNS", "NAT", "CIDR", "AIMD"],
                "correct_answer": "NAT",
                "explanation": "NAT maps private addresses onto one public IP.",
                "topic": "IP addressing",
                "difficulty": "medium",
                "source_evidence": "NAT lets many private devices share one public IP.",
            },
        ],
    }


class TestQuizRunner(unittest.TestCase):
    def test_empty_quiz_is_rejected_cleanly(self) -> None:
        with self.assertRaises(ValueError):
            create_quiz_session(None)
        with self.assertRaises(ValueError):
            create_quiz_session({"quiz_id": "q1", "questions": []})

    def test_sanitize_hides_answers_explanations_and_evidence(self) -> None:
        full = _sample_full_quiz()
        public = sanitize_public_questions(full["questions"])
        self.assertEqual(len(public), 3)
        for q in public:
            self.assertNotIn("correct_answer", q)
            self.assertNotIn("explanation", q)
            self.assertNotIn("source_evidence", q)

    def test_normal_navigation_and_timer_reset(self) -> None:
        full = _sample_full_quiz()
        session = create_quiz_session(full, seconds_per_question=30, now=1000.0)

        self.assertEqual(get_remaining_seconds(session, now=1000.0), 30)
        self.assertEqual(get_remaining_seconds(session, now=1012.0), 18)
        self.assertEqual(get_current_question(session)["question_id"], "q-101")

        # Select answer and advance -> timer resets to 30s on next question
        res_sel = select_answer(session, "q-101", "TCP", now=1012.0)
        self.assertTrue(res_sel["accepted"])

        step1 = advance_question(session, expected_index=0, now=1015.0)
        self.assertEqual(step1["action"], "next")
        self.assertEqual(session["current_index"], 1)
        self.assertEqual(get_remaining_seconds(session, now=1015.0), 30)
        self.assertEqual(get_current_question(session)["question_id"], "q-102")

    def test_double_click_next_only_advances_once(self) -> None:
        session = create_quiz_session(_sample_full_quiz(), seconds_per_question=30, now=1000.0)
        first = advance_question(session, expected_index=0, now=1005.0)
        second = advance_question(session, expected_index=0, now=1005.1)

        self.assertEqual(first["action"], "next")
        self.assertEqual(second["action"], "ignored_duplicate_click")
        self.assertEqual(session["current_index"], 1)

    def test_timeout_locks_question_unanswered_and_auto_advances_then_finishes(self) -> None:
        full = _sample_full_quiz()
        session = create_quiz_session(full, seconds_per_question=30, now=1000.0)

        # Student picked an option at t=1010, wait—no, suppose they didn't submit before t=1030,
        # OR suppose timer hits zero and locks q-101 as unanswered.
        select_answer(session, "q-101", "TCP", now=1010.0)
        self.assertEqual(get_remaining_seconds(session, now=1030.0), 0)

        timeout1 = handle_question_timeout(session, now=1030.0)
        self.assertEqual(timeout1["action"], "next")
        self.assertEqual(session["answers"]["q-101"], "")  # Marked unanswered on timeout!
        self.assertIn("q-101", session["locked_questions"])
        self.assertEqual(session["current_index"], 1)
        self.assertEqual(get_remaining_seconds(session, now=1030.0), 30)

        # Late answer attempt for locked/timed-out question must be rejected.
        late = select_answer(session, "q-101", "TCP", now=1031.0)
        self.assertFalse(late["accepted"])
        self.assertEqual(session["answers"]["q-101"], "")

        # Answer Q2 normally, advance to Q3, then let Q3 time out -> quiz finishes automatically!
        select_answer(session, "q-102", "UDP", now=1035.0)
        advance_question(session, expected_index=1, now=1040.0)
        self.assertEqual(session["current_index"], 2)

        timeout_final = handle_question_timeout(session, now=1070.0)
        self.assertEqual(timeout_final["action"], "finish")
        self.assertTrue(session["is_finished"])
        self.assertEqual(session["answers"]["q-103"], "")

    def test_prevents_late_answers_and_duplicate_submissions_after_finish(self) -> None:
        full = _sample_full_quiz()
        session = create_quiz_session(full, seconds_per_question=30, now=1000.0)

        select_answer(session, "q-101", "TCP", now=1002.0)
        advance_question(session, expected_index=0, now=1003.0)
        # Skip Q2 without selecting any answer
        advance_question(session, expected_index=1, now=1004.0)
        select_answer(session, "q-103", "NAT", now=1005.0)
        finish_step = advance_question(session, expected_index=2, now=1006.0)
        self.assertEqual(finish_step["action"], "finish")

        # Trying to advance or answer after finishing must be blocked.
        self.assertEqual(advance_question(session, expected_index=2, now=1007.0)["action"], "already_finished")
        self.assertFalse(select_answer(session, "q-103", "DNS", now=1007.0)["accepted"])

        grade_calls = {"count": 0}

        def grade_once(user_answers: dict[str, str]) -> dict:
            grade_calls["count"] += 1
            return build_quiz_attempt(
                note=CN_NOTE,
                config=full["settings"],
                questions=full["questions"],
                user_answers=user_answers,
                attempt_id="attempt-once",
            )

        attempt1 = complete_quiz_session(session, grade_once)
        attempt2 = complete_quiz_session(session, grade_once)

        self.assertEqual(grade_calls["count"], 1)  # Never creates duplicate attempts!
        self.assertEqual(attempt1["id"], "attempt-once")
        self.assertEqual(attempt2["id"], "attempt-once")
        self.assertEqual(attempt1["score"], 2)
        self.assertEqual(attempt1["totalQuestions"], 3)
        self.assertEqual([a["questionId"] for a in attempt1["answers"]], ["q-101", "q-102", "q-103"])
        self.assertEqual(attempt1["topicBreakdown"]["TCP vs UDP"], {"correct": 1, "total": 2})
        self.assertEqual(attempt1["topicBreakdown"]["IP addressing"], {"correct": 1, "total": 1})


if __name__ == "__main__":
    unittest.main()
