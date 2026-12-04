"""Unit tests for Member 3: Task 2 QuizSchema & Task 3 AI Quiz Generator."""

from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch


ENGINE_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = ENGINE_DIR.parent
DATA_DIR = REPO_ROOT / "data" / "P3_StudyBuddy_Data"

if str(ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR))

from llm_client import LLMClientError, resolve_gemini_api_key  # noqa: E402
from prompt_builder import build_system_prompt, build_user_prompt, extract_note_topics  # noqa: E402
from quiz_generator import generate_quiz  # noqa: E402
from quiz_grader import build_quiz_attempt, check_student_answer, persist_attempt  # noqa: E402
from quiz_validator import parse_quiz_json, validate_quiz_data  # noqa: E402


def _load_note(note_id: str, title: str, subject: str, filename: str) -> dict:
    return {
        "id": note_id,
        "title": title,
        "subject": subject,
        "content": (DATA_DIR / filename).read_text(encoding="utf-8"),
        "sourceType": "file",
        "createdAt": "2026-12-04T10:00:00.000Z",
    }


def _make_os_questions(count: int = 5, q_type: str = "mcq", difficulty: str = "easy") -> list[dict]:
    """Build valid questions grounded in notes_operating_systems.md."""
    samples = [
        {
            "question_id": "q-1",
            "question": "Which structure tracks a process in execution?",
            "question_type": "mcq",
            "options": ["PCB", "Banker Table", "Page Directory", "FIFO Queue"],
            "correct_answer": "PCB",
            "explanation": "Every process has its own address space and a Process Control Block (PCB).",
            "topic": "Processes and threads",
            "difficulty": difficulty,
            "source_evidence": "A process is a program in execution with its own address space and a Process Control Block (PCB).",
        },
        {
            "question_id": "q-2",
            "question": "Switching threads is cheaper than switching processes.",
            "question_type": "true_false",
            "options": ["True", "False"],
            "correct_answer": "True",
            "explanation": "Threads share memory so switching between them has lower overhead.",
            "topic": "Processes and threads",
            "difficulty": difficulty,
            "source_evidence": "Threads of a process share memory but have their own stack and registers; switching threads is cheaper than switching processes.",
        },
        {
            "question_id": "q-3",
            "question": "Which scheduling algorithm suffers from the convoy effect?",
            "question_type": "mcq",
            "options": ["SJF", "Round Robin", "FCFS", "SRTF"],
            "correct_answer": "FCFS",
            "explanation": "FCFS is non-preemptive and suffers from the convoy effect.",
            "topic": "Algorithms",
            "difficulty": difficulty,
            "source_evidence": "FCFS: simple, non-preemptive, suffers the convoy effect.",
        },
        {
            "question_id": "q-4",
            "question": "Banker's algorithm is used for deadlock avoidance.",
            "question_type": "true_false",
            "options": ["True", "False"],
            "correct_answer": "True",
            "explanation": "The notes list Banker's algorithm under deadlock avoidance.",
            "topic": "Deadlocks",
            "difficulty": difficulty,
            "source_evidence": "Handle by prevention, avoidance (Banker's algorithm), detection and recovery, or ignoring it (ostrich algorithm).",
        },
        {
            "question_id": "q-5",
            "question": "Which technique fixes starvation of low-priority jobs in Priority scheduling?",
            "question_type": "mcq",
            "options": ["Aging", "Context switching", "Preemption", "Convoy effect"],
            "correct_answer": "Aging",
            "explanation": "Priority scheduling can starve low-priority jobs, which is fixed by aging.",
            "topic": "Algorithms",
            "difficulty": difficulty,
            "source_evidence": "Priority: can starve low-priority jobs, fixed by aging.",
        },
    ]
    if q_type == "mcq":
        for i, q in enumerate(samples):
            if q["question_type"] == "true_false":
                q["question_type"] = "mcq"
                if i == 1:
                    q["question"] = "Why is switching threads cheaper than switching processes?"
                    q["options"] = ["Threads share memory", "Threads have no stack", "Threads skip scheduling", "Processes share registers"]
                    q["correct_answer"] = "Threads share memory"
                elif i == 3:
                    q["question"] = "Which algorithm is used for deadlock avoidance?"
                    q["options"] = ["Banker's algorithm", "Round Robin", "FCFS", "Ostrich algorithm"]
                    q["correct_answer"] = "Banker's algorithm"
    return samples[:count]


class _MockLLMClient:
    """Simple mock object with `.generate(system_prompt, user_prompt)` for testing."""

    def __init__(self, responses: list[str]) -> None:
        self._responses = list(responses)
        self.calls = 0

    def generate(self, _system_prompt: str, _user_prompt: str) -> str:
        self.calls += 1
        return self._responses.pop(0)


class TestQuizEngine(unittest.TestCase):
    def test_prompts_enforce_grounding_and_json_only(self) -> None:
        note = _load_note(
            "note-1",
            "Computer Networks - Transport & IP",
            "Computer Networks",
            "notes_computer_networks.md",
        )
        topics = extract_note_topics(note["content"])
        self.assertIn("TCP vs UDP", topics)
        self.assertIn("Three-way handshake", topics)

        sys_prompt = build_system_prompt()
        self.assertIn("Use ONLY the supplied study note", sys_prompt)
        self.assertIn("INSUFFICIENT_SOURCE", sys_prompt)
        self.assertIn("raw JSON ONLY", sys_prompt)

        user_prompt = build_user_prompt(
            note_id=note["id"],
            note_title=note["title"],
            note_text=note["content"],
            number_of_questions=5,
            difficulty="easy",
            question_type="mcq",
        )
        self.assertIn("TCP vs UDP", user_prompt)
        self.assertIn("number_of_questions: 5", user_prompt)
        self.assertIn("source_evidence", user_prompt)

    def test_parse_handles_insufficient_source_and_malformed_json(self) -> None:
        parsed_insuff, err_insuff = parse_quiz_json(
            '{"error": "INSUFFICIENT_SOURCE", "message": "Note too short."}'
        )
        self.assertIsNone(err_insuff)
        self.assertEqual(parsed_insuff["error"], "INSUFFICIENT_SOURCE")

        for bad in ("", "not json at all", None):
            parsed_bad, err_bad = parse_quiz_json(bad)
            self.assertIsNone(parsed_bad)
            self.assertIsNotNone(err_bad)

    def test_validation_rejects_bad_answer_empty_topic_and_duplicate_questions(self) -> None:
        note_text = (DATA_DIR / "notes_operating_systems.md").read_text(encoding="utf-8")
        bad_questions = _make_os_questions(5, "mcq", "medium")
        bad_questions[0]["correct_answer"] = "NonExistentOption"
        bad_questions[1]["topic"] = "   "
        bad_questions[2]["source_evidence"] = ""

        res = validate_quiz_data(
            {"questions": bad_questions},
            note_text,
            {
                "question_count": 5,
                "difficulty": "medium",
                "question_type": "mcq",
                "time_limit_seconds": 300,
            },
        )
        self.assertFalse(res["is_valid"])
        self.assertIsNone(res["quiz"])
        self.assertTrue(any("correct answer" in err.lower() for err in res["errors"]))
        self.assertTrue(any("topic" in err.lower() for err in res["errors"]))
        self.assertTrue(any("source_evidence" in err.lower() for err in res["errors"]))

        dup_questions = _make_os_questions(5, "mcq", "medium")
        dup_questions[4]["question"] = dup_questions[3]["question"]
        res_dup = validate_quiz_data(
            {"questions": dup_questions},
            note_text,
            {
                "question_count": 5,
                "difficulty": "medium",
                "question_type": "mcq",
                "time_limit_seconds": 300,
            },
        )
        self.assertFalse(res_dup["is_valid"])
        self.assertIsNone(res_dup["quiz"])
        self.assertTrue(any("duplicate or substantially repeated" in err.lower() for err in res_dup["errors"]))

    def test_api_key_resolution_prefers_ui_input(self) -> None:
        with patch.dict(os.environ, {"GEMINI_API_KEY": "env-key-123"}, clear=False):
            self.assertEqual(resolve_gemini_api_key(None), "env-key-123")
            self.assertEqual(resolve_gemini_api_key("  ui-key-999  "), "ui-key-999")

    def test_generate_quiz_with_mock_client_and_retries(self) -> None:
        note = _load_note("note-3", "OS", "Operating Systems", "notes_operating_systems.md")
        valid_json = json.dumps({"questions": _make_os_questions(5, "mcq", "easy")})
        mock_client = _MockLLMClient(["{broken json", valid_json])

        res = generate_quiz(
            note["content"],
            5,
            "easy",
            "mcq",
            note_id=note["id"],
            note_title=note["title"],
            llm_client=mock_client,
            max_retries=2,
        )
        self.assertTrue(res["ok"], res)
        self.assertEqual(mock_client.calls, 2)
        self.assertEqual(res["quiz"]["note_id"], "note-3")
        self.assertEqual(len(res["quiz"]["questions"]), 5)
        self.assertEqual(res["quiz"]["questions"][0]["question_id"], "q-1")

    def test_generate_quiz_insufficient_source_from_llm_and_offline(self) -> None:
        short_note = (
            "The transport layer provides process-to-process communication. "
            "TCP is connection-oriented, while UDP is connectionless."
        )
        mock_client = _MockLLMClient(
            ['{"error": "INSUFFICIENT_SOURCE", "message": "Only 2 facts in note; cannot build 5 distinct questions."}']
        )
        llm_res = generate_quiz(short_note, 5, "easy", "mcq", llm_client=mock_client)
        self.assertFalse(llm_res["ok"])
        self.assertEqual(llm_res["code"], "INSUFFICIENT_SOURCE")
        self.assertEqual(mock_client.calls, 1)  # Do not waste retries on INSUFFICIENT_SOURCE.

        with patch.dict(os.environ, {"GEMINI_API_KEY": "", "GOOGLE_API_KEY": ""}, clear=False):
            offline_short = generate_quiz(short_note, 5, "easy", "mcq", allow_offline_fallback=True)
            self.assertFalse(offline_short["ok"])
            self.assertEqual(offline_short["code"], "INSUFFICIENT_SOURCE")

    def test_generate_quiz_true_false_and_hard_difficulty_with_mock_client(self) -> None:
        note = _load_note("note-3", "OS", "Operating Systems", "notes_operating_systems.md")
        tf_questions = [
            {
                "question_id": f"q-{i + 1}",
                "question": q["question"],
                "question_type": "true_false",
                "options": ["True", "False"],
                "correct_answer": "True",
                "explanation": q["explanation"],
                "topic": q["topic"],
                "difficulty": "hard",
                "source_evidence": q["source_evidence"],
            }
            for i, q in enumerate(_make_os_questions(5, "mixed", "hard"))
        ]
        # Ensure each statement reads naturally as a True/False assertion
        tf_questions[0]["question"] = "A process has its own address space and a PCB."
        tf_questions[2]["question"] = "FCFS is non-preemptive and suffers the convoy effect."
        tf_questions[4]["question"] = "Aging fixes starvation of low-priority jobs in Priority scheduling."

        mock_client = _MockLLMClient([json.dumps({"questions": tf_questions})])
        res = generate_quiz(
            note["content"],
            5,
            "hard",
            "true_false",
            note_id=note["id"],
            note_title=note["title"],
            llm_client=mock_client,
        )
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["quiz"]["settings"]["difficulty"], "hard")
        self.assertEqual(res["quiz"]["settings"]["question_type"], "true_false")
        self.assertTrue(all(q["options"] == ["True", "False"] for q in res["quiz"]["questions"]))

    def test_generate_quiz_offline_all_three_sample_notes(self) -> None:
        with patch.dict(os.environ, {"GEMINI_API_KEY": "", "GOOGLE_API_KEY": ""}, clear=False):
            for fn, nid in [
                ("notes_computer_networks.md", "note-1"),
                ("notes_dbms.md", "note-2"),
                ("notes_operating_systems.md", "note-3"),
            ]:
                sample_note = _load_note(nid, fn, "CS", fn)
                for q_type in ("mcq", "true_false", "mixed"):
                    res = generate_quiz(
                        sample_note["content"],
                        5,
                        "medium",
                        q_type,
                        note_id=nid,
                        note_title=fn,
                        allow_offline_fallback=True,
                    )
                    self.assertTrue(res["ok"], f"Failed offline for {fn} ({q_type}): {res}")
                    self.assertEqual(res["mode"], "offline")
                    self.assertEqual(len(res["quiz"]["questions"]), 5)

                res_10 = generate_quiz(
                    sample_note["content"],
                    10,
                    "hard",
                    "mcq",
                    note_id=nid,
                    note_title=fn,
                    allow_offline_fallback=True,
                )
                self.assertTrue(res_10["ok"], f"Failed 10-question offline for {fn}: {res_10}")
                self.assertEqual(len(res_10["quiz"]["questions"]), 10)

    def test_api_error_never_crashes_or_exposes_key(self) -> None:
        secret_key = "AIzaSecretTestKey12345"

        def failing_llm(_sys: str, _usr: str) -> str:
            raise LLMClientError("Gemini rejected the API key.", code="INVALID_API_KEY")

        res = generate_quiz(
            "Valid study note content with plenty of text.",
            5,
            "easy",
            "mcq",
            api_key=secret_key,
            llm_callable=failing_llm,
        )
        self.assertFalse(res["ok"])
        self.assertEqual(res["code"], "INVALID_API_KEY")
        self.assertNotIn(secret_key, json.dumps(res))

    def test_grading_and_attempt_invariants(self) -> None:
        note = _load_note(
            "note-1",
            "Computer Networks - Transport & IP",
            "Computer Networks",
            "notes_computer_networks.md",
        )
        questions = _make_os_questions(5, "mixed", "medium")
        config = {"difficulty": "medium"}
        user_answers = {
            "q-1": "PCB",
            "q-2": "False",
            "q-4": "True",
            "q-5": "Aging",
        }

        single = check_student_answer(questions[2], None)
        self.assertFalse(single["isCorrect"])
        self.assertEqual(single["selectedAnswer"], "")

        attempt = build_quiz_attempt(note, config, questions, user_answers, attempt_id="attempt-test")
        self.assertEqual(attempt["score"], 3)
        self.assertEqual(attempt["totalQuestions"], 5)
        self.assertEqual(attempt["percentage"], 60)

        breakdown = attempt["topicBreakdown"]
        self.assertEqual(breakdown["Processes and threads"], {"correct": 1, "total": 2})
        self.assertEqual(breakdown["Algorithms"], {"correct": 1, "total": 2})
        self.assertEqual(breakdown["Deadlocks"], {"correct": 1, "total": 1})
        self.assertEqual(sum(v["correct"] for v in breakdown.values()), attempt["score"])
        self.assertEqual(sum(v["total"] for v in breakdown.values()), attempt["totalQuestions"])

        if (REPO_ROOT / "member-5-progress-dashboard" / "backend" / "progress_service.py").exists():
            with tempfile.TemporaryDirectory() as tmpdir:
                store_file = Path(tmpdir) / "attempts.json"
                save_res = persist_attempt(attempt, attempts_file=store_file)
                self.assertTrue(save_res["saved"], save_res)
                saved_rows = json.loads(store_file.read_text(encoding="utf-8"))
                self.assertEqual(len(saved_rows), 1)
                self.assertEqual(saved_rows[0]["attempt_id"], "attempt-test")


if __name__ == "__main__":
    unittest.main()
