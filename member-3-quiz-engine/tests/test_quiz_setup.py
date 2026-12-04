"""Unit tests for Task 6: Quiz Setup validation, FastAPI client, and UI error states."""

from __future__ import annotations

import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import requests


ENGINE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ENGINE_DIR.parent / "data" / "P3_StudyBuddy_Data"

if str(ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR))

from quiz_setup_client import format_ui_error, request_quiz_generation, validate_quiz_setup  # noqa: E402


CN_NOTE = {
    "id": "note-1",
    "title": "Computer Networks - Transport & IP",
    "subject": "Computer Networks",
    "content": (DATA_DIR / "notes_computer_networks.md").read_text(encoding="utf-8"),
}


class _FakeHTTPResponse:
    def __init__(self, status_code: int, body: dict) -> None:
        self.status_code = status_code
        self._body = body

    def json(self) -> dict:
        return self._body


class TestQuizSetup(unittest.TestCase):
    def test_validate_quiz_setup_rejects_missing_note_and_bad_settings(self) -> None:
        cfg, err = validate_quiz_setup(None, 5, "medium", "mcq")
        self.assertIsNone(cfg)
        self.assertIn("No study note is selected", err or "")

        cfg_empty, err_empty = validate_quiz_setup({"id": "n1", "content": "   "}, 5, "medium", "mcq")
        self.assertIsNone(cfg_empty)
        self.assertIn("no text content", err_empty or "")

        cfg_low, err_low = validate_quiz_setup(CN_NOTE, 4, "medium", "mcq")
        self.assertIsNone(cfg_low)
        self.assertIn("5 and 10", err_low or "")

        cfg_high, err_high = validate_quiz_setup(CN_NOTE, 11, "medium", "mcq")
        self.assertIsNone(cfg_high)
        self.assertIn("5 and 10", err_high or "")

        cfg_diff, err_diff = validate_quiz_setup(CN_NOTE, 5, "expert", "mcq")
        self.assertIsNone(cfg_diff)
        self.assertIn("Easy, Medium, or Hard", err_diff or "")

        cfg_type, err_type = validate_quiz_setup(CN_NOTE, 5, "easy", "essay")
        self.assertIsNone(cfg_type)
        self.assertIn("MCQ or True/False", err_type or "")

    def test_validate_quiz_setup_accepts_all_valid_combinations(self) -> None:
        for count in (5, 7, 10):
            for diff in ("easy", "medium", "hard"):
                for q_type in ("mcq", "true_false"):
                    cfg, err = validate_quiz_setup(CN_NOTE, count, diff, q_type, 300)
                    self.assertIsNone(err)
                    self.assertIsNotNone(cfg)
                    self.assertEqual(cfg["questionCount"], count)
                    self.assertEqual(cfg["difficulty"], diff)
                    self.assertEqual(cfg["questionType"], q_type)

    def test_backend_unavailable_returns_friendly_error(self) -> None:
        cfg, _ = validate_quiz_setup(CN_NOTE, 5, "medium", "mcq")

        def broken_post(*_args, **_kwargs):
            raise requests.ConnectionError("Connection refused")

        res = request_quiz_generation(
            CN_NOTE,
            cfg,
            api_base_url="http://127.0.0.1:8000",
            http_post=broken_post,
        )
        self.assertFalse(res["ok"])
        self.assertEqual(res["code"], "BACKEND_UNAVAILABLE")
        self.assertIn("backend is unavailable", res["error"].lower())

    def test_error_formatting_for_insufficient_and_invalid_llm_output(self) -> None:
        cfg, _ = validate_quiz_setup(CN_NOTE, 5, "medium", "mcq")

        def insuff_post(*_args, **_kwargs):
            return _FakeHTTPResponse(
                422,
                {"ok": False, "code": "INSUFFICIENT_SOURCE", "error": "Note has too few facts."},
            )

        res_insuff = request_quiz_generation(
            CN_NOTE, cfg, api_base_url="http://127.0.0.1:8000", http_post=insuff_post
        )
        self.assertFalse(res_insuff["ok"])
        self.assertEqual(res_insuff["code"], "INSUFFICIENT_SOURCE")
        self.assertIn("too few facts", res_insuff["error"])

        def invalid_llm_post(*_args, **_kwargs):
            return _FakeHTTPResponse(
                502,
                {"ok": False, "code": "INVALID_LLM_OUTPUT", "error": "raw"},
            )

        res_bad = request_quiz_generation(
            CN_NOTE, cfg, api_base_url="http://127.0.0.1:8000", http_post=invalid_llm_post
        )
        self.assertFalse(res_bad["ok"])
        self.assertEqual(res_bad["code"], "INVALID_LLM_OUTPUT")
        self.assertIn("invalid quiz data", res_bad["error"].lower())
        self.assertIn("try again", format_ui_error({"code": "OTHER"}).lower())

    def test_client_blocks_unvalidated_quiz_from_backend(self) -> None:
        cfg, _ = validate_quiz_setup(CN_NOTE, 5, "medium", "mcq")

        def unvalidated_post(*_args, **_kwargs):
            return _FakeHTTPResponse(
                200,
                {"ok": True, "mode": "gemini", "quiz": {"questions": []}},
            )

        res = request_quiz_generation(
            CN_NOTE, cfg, api_base_url="http://127.0.0.1:8000", http_post=unvalidated_post
        )
        self.assertFalse(res["ok"])
        self.assertEqual(res["code"], "INVALID_LLM_OUTPUT")

    def test_local_offline_generation_passes_setup_and_validation(self) -> None:
        cfg, err = validate_quiz_setup(CN_NOTE, 5, "easy", "true_false")
        self.assertIsNone(err)
        with patch.dict(os.environ, {"GEMINI_API_KEY": "", "GOOGLE_API_KEY": ""}, clear=False):
            res = request_quiz_generation(
                CN_NOTE,
                cfg,
                allow_offline_fallback=True,
                api_base_url=None,
            )
        self.assertTrue(res["ok"], res)
        self.assertEqual(len(res["quiz"]["questions"]), 5)
        # Public quiz passed to UI runner must never contain correct_answer or explanation.
        for q in res["quiz"]["questions"]:
            self.assertNotIn("correct_answer", q)
            self.assertNotIn("explanation", q)
            self.assertNotIn("source_evidence", q)
        self.assertIsNotNone(res["private_quiz"])


if __name__ == "__main__":
    unittest.main()
