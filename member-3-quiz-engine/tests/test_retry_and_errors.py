"""Unit tests for Task 5: Safe 1-Retry and Error Handling (Scenarios 1-7)."""

from __future__ import annotations

import json
from pathlib import Path
import sys
import unittest


ENGINE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ENGINE_DIR.parent / "data" / "P3_StudyBuddy_Data"

if str(ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR))

from llm_client import LLMClientError  # noqa: E402
from quiz_generator import generate_quiz  # noqa: E402


CN_NOTE = (DATA_DIR / "notes_computer_networks.md").read_text(encoding="utf-8")


def _valid_cn_mcq_questions() -> list[dict]:
    return [
        {
            "question_id": "q-1",
            "question": "Which protocol guarantees ordered delivery using sequence numbers and acknowledgements?",
            "question_type": "mcq",
            "options": ["UDP", "TCP", "DNS", "IP"],
            "correct_answer": "TCP",
            "explanation": "TCP uses sequence numbers, acknowledgements, and retransmission.",
            "topic": "TCP vs UDP",
            "difficulty": "medium",
            "source_evidence": "TCP is connection-oriented and reliable: sequence numbers, acknowledgements and retransmission guarantee ordered delivery.",
        },
        {
            "question_id": "q-2",
            "question": "Which port is used by HTTPS by default?",
            "question_type": "mcq",
            "options": ["80", "443", "22", "53"],
            "correct_answer": "443",
            "explanation": "Well-known ports list 80 for HTTP and 443 for HTTPS.",
            "topic": "Ports and DNS",
            "difficulty": "medium",
            "source_evidence": "Well-known ports: 80 HTTP, 443 HTTPS, 22 SSH, 53 DNS, 25 SMTP.",
        },
        {
            "question_id": "q-3",
            "question": "Which protocol is connectionless with lower overhead?",
            "question_type": "mcq",
            "options": ["TCP", "UDP", "SMTP", "SSH"],
            "correct_answer": "UDP",
            "explanation": "UDP is connectionless with no delivery guarantee.",
            "topic": "TCP vs UDP",
            "difficulty": "medium",
            "source_evidence": "UDP is connectionless with no delivery guarantee but lower overhead.",
        },
        {
            "question_id": "q-4",
            "question": "How many bits are in an IPv6 address?",
            "question_type": "mcq",
            "options": ["32 bits", "64 bits", "128 bits", "256 bits"],
            "correct_answer": "128 bits",
            "explanation": "IPv6 addresses are 128 bits long compared to 32-bit IPv4 addresses.",
            "topic": "IP addressing",
            "difficulty": "medium",
            "source_evidence": "IPv6 addresses are 128 bits.",
        },
        {
            "question_id": "q-5",
            "question": "What lets many private devices share one public IP address?",
            "question_type": "mcq",
            "options": ["DNS", "NAT", "CIDR", "AIMD"],
            "correct_answer": "NAT",
            "explanation": "NAT maps private ranges onto one public IP address.",
            "topic": "IP addressing",
            "difficulty": "medium",
            "source_evidence": "NAT lets many private devices share one public IP.",
        },
    ]


class _SequenceMockLLM:
    """Mock LLM client recording prompts and returning scripted responses."""

    def __init__(self, responses: list[object]) -> None:
        self._responses = list(responses)
        self.user_prompts: list[str] = []

    def generate(self, _system_prompt: str, user_prompt: str) -> str:
        self.user_prompts.append(user_prompt)
        next_item = self._responses.pop(0)
        if isinstance(next_item, Exception):
            raise next_item
        return str(next_item)


class TestRetryAndErrors(unittest.TestCase):
    def test_scenario_1_valid_json_displays_quiz(self) -> None:
        valid_json = json.dumps({"questions": _valid_cn_mcq_questions()})
        mock = _SequenceMockLLM([valid_json])

        res = generate_quiz(CN_NOTE, 5, "medium", "mcq", llm_client=mock)

        self.assertTrue(res["ok"])
        self.assertEqual(len(mock.user_prompts), 1)
        self.assertEqual(len(res["quiz"]["questions"]), 5)

    def test_scenario_2_invalid_json_retries_once_and_succeeds(self) -> None:
        valid_json = json.dumps({"questions": _valid_cn_mcq_questions()})
        mock = _SequenceMockLLM(["{not valid json", valid_json])

        res = generate_quiz(CN_NOTE, 5, "medium", "mcq", llm_client=mock)

        self.assertTrue(res["ok"])
        self.assertEqual(len(mock.user_prompts), 2)
        self.assertIn("Invalid JSON response", mock.user_prompts[1])

    def test_scenario_3_retry_also_invalid_json_shows_clear_error(self) -> None:
        mock = _SequenceMockLLM(["bad json 1", "bad json 2", "should never be called"])

        res = generate_quiz(CN_NOTE, 5, "medium", "mcq", llm_client=mock)

        self.assertFalse(res["ok"])
        self.assertEqual(res["code"], "INVALID_LLM_OUTPUT")
        self.assertTrue(res["canRetry"])
        self.assertEqual(len(mock.user_prompts), 2)  # Stopped after 1 retry.

    def test_scenario_4_fewer_questions_rejects_and_retries_once(self) -> None:
        too_few = json.dumps({"questions": _valid_cn_mcq_questions()[:2]})
        valid_json = json.dumps({"questions": _valid_cn_mcq_questions()})
        mock = _SequenceMockLLM([too_few, valid_json])

        res = generate_quiz(CN_NOTE, 5, "medium", "mcq", llm_client=mock)

        self.assertTrue(res["ok"])
        self.assertEqual(len(mock.user_prompts), 2)
        self.assertIn("Incorrect number of questions", mock.user_prompts[1])

    def test_scenario_5_missing_note_evidence_rejects_and_retries_once(self) -> None:
        bad_questions = _valid_cn_mcq_questions()
        bad_questions[0]["source_evidence"] = "Totally fabricated quote not in the note."
        bad_json = json.dumps({"questions": bad_questions})
        valid_json = json.dumps({"questions": _valid_cn_mcq_questions()})
        mock = _SequenceMockLLM([bad_json, valid_json])

        res = generate_quiz(CN_NOTE, 5, "medium", "mcq", llm_client=mock)

        self.assertTrue(res["ok"])
        self.assertEqual(len(mock.user_prompts), 2)
        self.assertIn("supporting evidence not found", mock.user_prompts[1].lower())

    def test_scenario_6_llm_api_unavailable_returns_friendly_error(self) -> None:
        mock = _SequenceMockLLM(
            [LLMClientError("Could not reach the Gemini API.", code="NETWORK_ERROR")]
        )

        res = generate_quiz(CN_NOTE, 5, "medium", "mcq", llm_client=mock)

        self.assertFalse(res["ok"])
        self.assertEqual(res["code"], "NETWORK_ERROR")
        self.assertTrue(res["canRetry"])
        self.assertEqual(len(mock.user_prompts), 1)

    def test_scenario_7_insufficient_source_explains_without_retrying(self) -> None:
        # Case A: Tiny note stopped before calling LLM
        tiny_mock = _SequenceMockLLM(["should not be reached"])
        tiny_res = generate_quiz("Short note.", 5, "easy", "mcq", llm_client=tiny_mock)
        self.assertFalse(tiny_res["ok"])
        self.assertEqual(tiny_res["code"], "INSUFFICIENT_SOURCE")
        self.assertEqual(len(tiny_mock.user_prompts), 0)

        # Case B: LLM reports INSUFFICIENT_SOURCE -> returns immediately without retry
        short_note = (
            "The transport layer provides process-to-process communication. "
            "TCP is connection-oriented, while UDP is connectionless."
        )
        insuff_mock = _SequenceMockLLM(
            ['{"error": "INSUFFICIENT_SOURCE", "message": "Only 2 facts in note; need more content for 5 questions."}']
        )
        res = generate_quiz(short_note, 5, "easy", "mcq", llm_client=insuff_mock)

        self.assertFalse(res["ok"])
        self.assertEqual(res["code"], "INSUFFICIENT_SOURCE")
        self.assertFalse(res["canRetry"])
        self.assertIn("Only 2 facts in note", res["error"])
        self.assertEqual(len(insuff_mock.user_prompts), 1)


if __name__ == "__main__":
    unittest.main()
