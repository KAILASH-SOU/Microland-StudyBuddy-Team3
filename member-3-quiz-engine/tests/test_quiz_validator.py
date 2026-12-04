"""Unit tests for Task 4: Strict Quiz Output Validation (quiz_validator.py)."""

from __future__ import annotations

import json
from pathlib import Path
import sys
import unittest


ENGINE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ENGINE_DIR.parent / "data" / "P3_StudyBuddy_Data"

if str(ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR))

from quiz_validator import QuizValidationError, validate_quiz_data, validate_quiz_or_raise  # noqa: E402


CN_NOTE = (DATA_DIR / "notes_computer_networks.md").read_text(encoding="utf-8")


def _valid_cn_quiz(question_type: str = "mixed", difficulty: str = "medium") -> dict:
    questions = [
        {
            "question_id": "q-1",
            "question": "Which protocol guarantees ordered delivery using sequence numbers and acknowledgements?",
            "question_type": "mcq" if question_type != "true_false" else "true_false",
            "options": ["UDP", "TCP", "DNS", "IP"] if question_type != "true_false" else ["True", "False"],
            "correct_answer": "TCP" if question_type != "true_false" else "True",
            "explanation": "TCP uses sequence numbers, acknowledgements, and retransmission.",
            "topic": "TCP vs UDP",
            "difficulty": difficulty,
            "source_evidence": "TCP is connection-oriented and reliable: sequence numbers, acknowledgements and retransmission guarantee ordered delivery.",
        },
        {
            "question_id": "q-2",
            "question": "HTTPS uses port 443 by default.",
            "question_type": "true_false" if question_type != "mcq" else "mcq",
            "options": ["True", "False"] if question_type != "mcq" else ["80", "443", "22", "53"],
            "correct_answer": "True" if question_type != "mcq" else "443",
            "explanation": "Port 80 is HTTP and port 443 is HTTPS.",
            "topic": "Ports and DNS",
            "difficulty": difficulty,
            "source_evidence": "Well-known ports: 80 HTTP, 443 HTTPS, 22 SSH, 53 DNS, 25 SMTP.",
        },
        {
            "question_id": "q-3",
            "question": "Which protocol is connectionless with lower overhead?",
            "question_type": "mcq" if question_type != "true_false" else "true_false",
            "options": ["TCP", "UDP", "SMTP", "SSH"] if question_type != "true_false" else ["True", "False"],
            "correct_answer": "UDP" if question_type != "true_false" else "True",
            "explanation": "UDP is connectionless and trades guarantees for lower overhead.",
            "topic": "TCP vs UDP",
            "difficulty": difficulty,
            "source_evidence": "UDP is connectionless with no delivery guarantee but lower overhead.",
        },
        {
            "question_id": "q-4",
            "question": "IPv6 addresses are 128 bits long.",
            "question_type": "true_false" if question_type != "mcq" else "mcq",
            "options": ["True", "False"] if question_type != "mcq" else ["32 bits", "64 bits", "128 bits", "256 bits"],
            "correct_answer": "True" if question_type != "mcq" else "128 bits",
            "explanation": "IPv4 is 32 bits whereas IPv6 addresses are 128 bits.",
            "topic": "IP addressing",
            "difficulty": difficulty,
            "source_evidence": "IPv6 addresses are 128 bits.",
        },
        {
            "question_id": "q-5",
            "question": "Which mechanism lets private devices share a single public IP address?",
            "question_type": "mcq" if question_type != "true_false" else "true_false",
            "options": ["DNS", "NAT", "CIDR", "AIMD"] if question_type != "true_false" else ["True", "False"],
            "correct_answer": "NAT" if question_type != "true_false" else "True",
            "explanation": "NAT translates private addresses so many devices share one public IP.",
            "topic": "IP addressing",
            "difficulty": difficulty,
            "source_evidence": "NAT lets many private devices share one public IP.",
        },
    ]
    return {
        "quiz_id": "quiz-valid-1",
        "note_id": "note-1",
        "settings": {
            "question_count": 5,
            "difficulty": difficulty,
            "question_type": question_type,
        },
        "questions": questions,
    }


class TestQuizValidator(unittest.TestCase):
    def test_valid_quiz_dict_and_json_string_pass(self) -> None:
        settings = {"question_count": 5, "difficulty": "medium", "question_type": "mixed"}
        quiz_dict = _valid_cn_quiz("mixed", "medium")

        res_dict = validate_quiz_data(quiz_dict, CN_NOTE, settings)
        self.assertTrue(res_dict["is_valid"], res_dict["errors"])
        self.assertEqual(len(res_dict["quiz"]["questions"]), 5)

        res_str = validate_quiz_data(json.dumps(quiz_dict), CN_NOTE, settings)
        self.assertTrue(res_str["is_valid"], res_str["errors"])

        quiz_obj = validate_quiz_or_raise(quiz_dict, CN_NOTE, settings)
        self.assertEqual(quiz_obj["quiz_id"], "quiz-valid-1")

    def test_handles_none_empty_and_unexpected_types_without_crashing(self) -> None:
        settings = {"question_count": 5, "difficulty": "medium", "question_type": "mcq"}
        for bad_input in (None, "", "   ", "{broken", 12345, ["a", "b"], {"no_questions": []}):
            res = validate_quiz_data(bad_input, CN_NOTE, settings)
            self.assertFalse(res["is_valid"])
            self.assertIsNone(res["quiz"])
            self.assertTrue(any("Invalid JSON response" in err for err in res["errors"]))

    def test_rejects_wrong_question_count(self) -> None:
        settings = {"question_count": 5, "difficulty": "medium", "question_type": "mcq"}
        quiz = _valid_cn_quiz("mcq", "medium")
        quiz["questions"] = quiz["questions"][:3]

        res = validate_quiz_data(quiz, CN_NOTE, settings)
        self.assertFalse(res["is_valid"])
        self.assertTrue(any("Incorrect number of questions" in err for err in res["errors"]))

    def test_rejects_missing_fields_and_duplicate_ids(self) -> None:
        settings = {"question_count": 5, "difficulty": "medium", "question_type": "mcq"}
        quiz = _valid_cn_quiz("mcq", "medium")
        del quiz["questions"][0]["explanation"]
        quiz["questions"][2]["question_id"] = quiz["questions"][1]["question_id"]

        res = validate_quiz_data(quiz, CN_NOTE, settings)
        self.assertFalse(res["is_valid"])
        self.assertTrue(any("missing required field(s): explanation" in err for err in res["errors"]))
        self.assertTrue(any("duplicate question_id" in err for err in res["errors"]))

    def test_rejects_wrong_type_wrong_difficulty_and_bad_options(self) -> None:
        settings = {"question_count": 5, "difficulty": "easy", "question_type": "mcq"}
        quiz = _valid_cn_quiz("mcq", "easy")
        quiz["questions"][0]["question_type"] = "true_false"
        quiz["questions"][0]["options"] = ["True", "False"]
        quiz["questions"][0]["correct_answer"] = "True"
        quiz["questions"][1]["difficulty"] = "hard"
        quiz["questions"][2]["options"] = ["TCP", "UDP", "UDP", "FTP"]
        quiz["questions"][3]["correct_answer"] = "ICMP"

        res = validate_quiz_data(quiz, CN_NOTE, settings)
        self.assertFalse(res["is_valid"])
        self.assertTrue(any("invalid question type" in err for err in res["errors"]))
        self.assertTrue(any("does not match requested 'easy'" in err for err in res["errors"]))
        self.assertTrue(any("MCQ options must be unique" in err for err in res["errors"]))
        self.assertTrue(any("correct answer is not among the options" in err.lower() for err in res["errors"]))

    def test_rejects_invalid_true_false_options(self) -> None:
        settings = {"question_count": 5, "difficulty": "easy", "question_type": "true_false"}
        quiz = _valid_cn_quiz("true_false", "easy")
        quiz["questions"][0]["options"] = ["Yes", "No"]
        quiz["questions"][0]["correct_answer"] = "Yes"

        res = validate_quiz_data(quiz, CN_NOTE, settings)
        self.assertFalse(res["is_valid"])
        self.assertTrue(any("True and False" in err for err in res["errors"]))

    def test_rejects_missing_topic_explanation_and_hallucinated_evidence(self) -> None:
        settings = {"question_count": 5, "difficulty": "medium", "question_type": "mcq"}
        quiz = _valid_cn_quiz("mcq", "medium")
        quiz["questions"][0]["topic"] = ""
        quiz["questions"][1]["explanation"] = "  "
        quiz["questions"][2]["source_evidence"] = "This sentence does not exist anywhere in the computer networks note."

        res = validate_quiz_data(quiz, CN_NOTE, settings)
        self.assertFalse(res["is_valid"])
        self.assertTrue(any("Missing topic tag" in err or "missing topic tag" in err for err in res["errors"]))
        self.assertTrue(any("missing explanation" in err.lower() for err in res["errors"]))
        self.assertTrue(any("Supporting evidence not found" in err or "supporting evidence not found" in err for err in res["errors"]))

    def test_rejects_duplicate_and_substantially_repeated_questions(self) -> None:
        settings = {"question_count": 5, "difficulty": "medium", "question_type": "mcq"}
        quiz = _valid_cn_quiz("mcq", "medium")
        quiz["questions"][4]["question"] = (
            "Which protocol guarantees ordered delivery using sequence numbers and the acknowledgements?"
        )

        with self.assertRaises(QuizValidationError) as ctx:
            validate_quiz_or_raise(quiz, CN_NOTE, settings)
        self.assertTrue(any("duplicate or substantially repeated" in err for err in ctx.exception.errors))

    def test_rejects_empty_question_and_unexpected_field_types_without_crashing(self) -> None:
        settings = {"question_count": 5, "difficulty": "medium", "question_type": "mcq"}
        quiz = _valid_cn_quiz("mcq", "medium")
        quiz["questions"][0]["question"] = "   "
        quiz["questions"][1]["options"] = "not a list"
        quiz["questions"][2] = "not a dict"

        res = validate_quiz_data(quiz, CN_NOTE, settings)
        self.assertFalse(res["is_valid"])
        self.assertTrue(any("question text cannot be empty" in err for err in res["errors"]))
        self.assertTrue(any("options must be a list" in err for err in res["errors"]))
        self.assertTrue(any("expected a question object" in err for err in res["errors"]))


if __name__ == "__main__":
    unittest.main()
