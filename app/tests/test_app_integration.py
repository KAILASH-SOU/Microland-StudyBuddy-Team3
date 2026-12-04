"""End-to-end integration test across Member 1, Member 2, Member 3, Member 4, and Member 5."""

from __future__ import annotations

import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch


REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.module_loader import (  # noqa: E402
    load_member1_db,
    load_member2_study_service,
    load_member5_service,
)
from app.profile_helpers import (  # noqa: E402
    add_multiple_notes,
    get_extended_profile,
    save_extended_profile,
)


class TestStudyBuddyEndToEnd(unittest.TestCase):
    def test_no_module_collision_between_member2_and_member3(self) -> None:
        # Load Member 2 models/study_service and Member 3 isolated package in the same process.
        m2_dir = REPO_ROOT / "member-2-study-view"
        if str(m2_dir) not in sys.path:
            sys.path.insert(0, str(m2_dir))
        import models as m2_models  # noqa: E402

        from app.module_loader import _load_package  # noqa: E402
        import importlib

        _load_package("member3_quiz_engine", REPO_ROOT / "member-3-quiz-engine")
        m3_models = importlib.import_module("member3_quiz_engine.models")

        self.assertTrue(hasattr(m2_models, "EmptyNoteError"))
        self.assertTrue(hasattr(m3_models, "QuizSchema"))
        self.assertIsNot(m2_models, m3_models)

    def test_full_flow_member1_to_member3_to_member4_to_member5(self) -> None:
        from app.module_loader import _load_package  # noqa: E402
        import importlib

        m1_db = load_member1_db()
        m5_service, _ = load_member5_service()
        _load_package("member3_quiz_engine", REPO_ROOT / "member-3-quiz-engine")
        m3_gen = importlib.import_module("member3_quiz_engine.quiz_generator")
        m3_runner = importlib.import_module("member3_quiz_engine.quiz_runner")
        m3_grader = importlib.import_module("member3_quiz_engine.quiz_grader")

        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "studybuddy.db"
            attempts_path = Path(tmpdir) / "attempts.json"

            # 1. Member 1: Initialize SQLite DB and get seeded sample notes
            m1_db.init_db(db_path=db_path)
            notes = m1_db.get_all_notes(db_path=db_path)
            self.assertEqual(len(notes), 3)

            # 2. Member 3: Take two quizzes across 2 different notes (no API key -> Offline Demo Mode)
            with patch.dict(os.environ, {"GEMINI_API_KEY": "", "GOOGLE_API_KEY": ""}, clear=False):
                for note_idx in (0, 1):
                    selected_note = notes[note_idx]
                    gen_res = m3_gen.generate_quiz(
                        note_text=selected_note["content"],
                        number_of_questions=5,
                        difficulty="medium",
                        question_type="mcq",
                        note_id=selected_note["id"],
                        note_title=selected_note["title"],
                        allow_offline_fallback=True,
                    )
                    self.assertTrue(gen_res["ok"], gen_res)

                    full_quiz = gen_res["quiz"]
                    session = m3_runner.create_quiz_session(full_quiz, seconds_per_question=30, now=1000.0)

                    # Answer first 3 correctly, skip 4th, answer 5th wrong
                    for q_idx, q in enumerate(full_quiz["questions"]):
                        if q_idx < 3:
                            m3_runner.select_answer(session, q["question_id"], q["correct_answer"], now=1005.0)
                        elif q_idx == 4:
                            wrong_opt = next(o for o in q["options"] if o != q["correct_answer"])
                            m3_runner.select_answer(session, q["question_id"], wrong_opt, now=1005.0)
                        m3_runner.advance_question(session, expected_index=q_idx, now=1006.0)

                    attempt = m3_runner.complete_quiz_session(
                        session,
                        lambda ans: m3_grader.build_quiz_attempt(
                            note=selected_note,
                            config=full_quiz["settings"],
                            questions=full_quiz["questions"],
                            user_answers=ans,
                            quiz_id=full_quiz["quiz_id"],
                            started_at=session["started_at"],
                        ),
                    )

                    # Verify Member 4 Results contract invariants
                    self.assertEqual(attempt["score"], 3)
                    self.assertEqual(attempt["totalQuestions"], 5)
                    self.assertEqual(attempt["unansweredCount"], 1)
                    self.assertEqual(attempt["totalIncorrect"], 1)
                    breakdown = attempt["topicBreakdown"]
                    self.assertEqual(sum(v["correct"] for v in breakdown.values()), attempt["score"])
                    self.assertEqual(sum(v["total"] for v in breakdown.values()), attempt["totalQuestions"])

                    # 3. Member 5: Persist attempt into attempts.json
                    save_res = m3_grader.persist_attempt(attempt, attempts_file=attempts_path)
                    self.assertTrue(save_res["saved"], save_res)

            # 4. Member 5: Reload from disk and verify trend + weak topics
            loaded = m5_service.read_attempts_from_disk(attempts_path)
            self.assertEqual(len(loaded), 2)
            summary = m5_service.build_progress_summary(loaded)
            self.assertEqual(summary.total_attempts, 2)
            self.assertEqual(summary.overall_avg_pct, 60.0)
            self.assertGreater(len(summary.topic_stats), 0)

    def test_student_profile_target_notes_and_batch_add(self) -> None:
        m1_db = load_member1_db()
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "studybuddy.db"

            initial = get_extended_profile(m1_db, db_path=db_path)
            self.assertFalse(initial["profile_created"])
            self.assertEqual(initial["target_notes"], 3)

            saved = save_extended_profile(m1_db, "Kailash", 7, db_path=db_path)
            self.assertEqual(saved["name"], "Kailash")
            self.assertEqual(saved["target_notes"], 7)
            self.assertTrue(saved["profile_created"])

            reloaded = get_extended_profile(m1_db, db_path=db_path)
            self.assertEqual(reloaded, saved)

            with self.assertRaises(ValueError):
                save_extended_profile(m1_db, "Kailash", 0, db_path=db_path)

            created = add_multiple_notes(
                m1_db,
                [
                    {
                        "title": "Graph Algorithms",
                        "subject": "Algorithms",
                        "content": "BFS explores neighbors level by level using a queue.",
                    },
                    {
                        "title": "Dynamic Programming",
                        "subject": "Algorithms",
                        "content": "Memoization caches overlapping subproblem answers.",
                    },
                ],
                db_path=db_path,
            )
            self.assertEqual(len(created), 2)
            all_notes = m1_db.get_all_notes(db_path=db_path)
            self.assertEqual(len(all_notes), 5)  # 3 seeded + 2 added

    def test_ui_api_key_resolves_for_both_summary_and_quiz(self) -> None:
        from app.module_loader import _load_package  # noqa: E402
        import importlib

        load_member2_study_service()
        import llm_adapter as m2_llm  # noqa: E402

        _load_package("member3_quiz_engine", REPO_ROOT / "member-3-quiz-engine")
        m3_llm = importlib.import_module("member3_quiz_engine.llm_client")

        # 1. Groq key + user-provided model works across Member 2 & Member 3
        with patch.dict(
            os.environ,
            {
                "LLM_PROVIDER": "groq",
                "LLM_API_KEY": "gsk_test_groq_key",
                "LLM_MODEL": "mixtral-8x7b-32768",
                "LLM_BASE_URL": "",
                "GEMINI_API_KEY": "",
            },
            clear=False,
        ):
            m3_cfg = m3_llm.resolve_llm_config()
            self.assertEqual(m3_cfg["provider"], "groq")
            self.assertEqual(m3_cfg["api_key"], "gsk_test_groq_key")
            self.assertEqual(m3_cfg["model"], "mixtral-8x7b-32768")
            self.assertIn("api.groq.com", m3_cfg["base_url"])

            m2_prov, m2_key, m2_model, m2_url = m2_llm._resolve_provider_and_key()
            self.assertEqual(m2_prov, "groq")
            self.assertEqual(m2_key, "gsk_test_groq_key")
            self.assertEqual(m2_model, "mixtral-8x7b-32768")
            self.assertIn("api.groq.com", m2_url)

        # 2. Auto-detect OpenAI and Gemini from key prefix + custom model override
        cfg_openai = m3_llm.resolve_llm_config(api_key="sk-test-openai", model="gpt-4o")
        self.assertEqual(cfg_openai["provider"], "openai")
        self.assertEqual(cfg_openai["model"], "gpt-4o")

        cfg_custom = m3_llm.resolve_llm_config(
            api_key="custom-key",
            provider="custom",
            model="meta-llama/llama-3.1-8b-instruct",
            base_url="https://openrouter.ai/api/v1/chat/completions",
        )
        self.assertEqual(cfg_custom["provider"], "custom")
        self.assertEqual(cfg_custom["model"], "meta-llama/llama-3.1-8b-instruct")
        self.assertEqual(cfg_custom["base_url"], "https://openrouter.ai/api/v1/chat/completions")

        # 3. Verify Groq HTTP call sends Bearer auth and user-selected model
        class _FakeGroqResp:
            status_code = 200

            def json(self) -> dict:
                return {"choices": [{"message": {"content": '{"questions": []}'}}]}

        captured: dict = {}

        def _fake_post(url: str, headers: dict, json: dict, timeout: int):
            captured["url"] = url
            captured["headers"] = headers
            captured["json"] = json
            return _FakeGroqResp()

        with patch.object(m3_llm.requests, "post", side_effect=_fake_post):
            raw = m3_llm.call_llm(
                "sys",
                "usr",
                api_key="gsk_test_groq_key",
                provider="groq",
                model="llama-3.1-8b-instant",
            )
        self.assertEqual(raw, '{"questions": []}')
        self.assertEqual(captured["url"], "https://api.groq.com/openai/v1/chat/completions")
        self.assertEqual(captured["headers"]["Authorization"], "Bearer gsk_test_groq_key")
        self.assertEqual(captured["json"]["model"], "llama-3.1-8b-instant")

    def test_404_model_not_found_auto_recovers_via_models_endpoint(self) -> None:
        from app.module_loader import _load_package  # noqa: E402
        import importlib

        _load_package("member3_quiz_engine", REPO_ROOT / "member-3-quiz-engine")
        m3_llm = importlib.import_module("member3_quiz_engine.llm_client")

        class _Resp:
            def __init__(self, status_code: int, body: dict) -> None:
                self.status_code = status_code
                self._body = body

            def json(self) -> dict:
                return self._body

        post_models: list[str] = []

        def _fake_post(url: str, headers: dict, json: dict, timeout: int):
            post_models.append(json["model"])
            if len(post_models) == 1:
                return _Resp(404, {"error": {"message": "The model does not exist"}})
            return _Resp(200, {"choices": [{"message": {"content": '{"questions": []}'}}]})

        def _fake_get(url: str, headers: dict, timeout: int):
            return _Resp(
                200,
                {
                    "data": [
                        {"id": "whisper-large-v3"},
                        {"id": "llama-3.1-8b-instant"},
                    ]
                },
            )

        with (
            patch.dict(os.environ, {"LLM_MODEL": "", "GEMINI_MODEL": ""}, clear=False),
            patch.object(m3_llm.requests, "post", side_effect=_fake_post),
            patch.object(m3_llm.requests, "get", side_effect=_fake_get),
        ):
            raw = m3_llm.call_llm("sys", "usr", api_key="gsk_test_groq_key", provider="groq")

        self.assertEqual(raw, '{"questions": []}')
        self.assertEqual(post_models, ["llama-3.3-70b-versatile", "llama-3.1-8b-instant"])

        # When user explicitly enters a wrong model name, list real available models in error
        with (
            patch.object(
                m3_llm.requests,
                "post",
                return_value=_Resp(404, {"error": {"message": "Model not found"}}),
            ),
            patch.object(m3_llm.requests, "get", side_effect=_fake_get),
        ):
            with self.assertRaises(m3_llm.LLMClientError) as ctx:
                m3_llm.call_llm(
                    "sys",
                    "usr",
                    api_key="gsk_test_groq_key",
                    provider="groq",
                    model="nonexistent-model",
                )
            self.assertIn("llama-3.1-8b-instant", ctx.exception.message)

    def test_markdown_evidence_match_and_single_ai_settings_signature(self) -> None:
        from app.module_loader import _load_package  # noqa: E402
        import ast
        import importlib

        _load_package("member3_quiz_engine", REPO_ROOT / "member-3-quiz-engine")
        validator = importlib.import_module("member3_quiz_engine.quiz_validator")

        note_text = "- **1NF (First Normal Form):** Atomic attribute values; no repeating groups."
        self.assertTrue(
            validator._evidence_exists_in_note(
                "1NF (First Normal Form): Atomic attribute values; no repeating groups.",
                note_text,
            )
        )
        self.assertFalse(
            validator._evidence_exists_in_note(
                "Completely invented statement not in the note.",
                note_text,
            )
        )

        quiz_ui_src = (REPO_ROOT / "member-3-quiz-engine" / "quiz_ui.py").read_text(encoding="utf-8")
        tree = ast.parse(quiz_ui_src)
        render_fn = next(
            node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "render_quiz_screen"
        )
        kw_names = [arg.arg for arg in render_fn.args.kwonlyargs]
        self.assertIn("show_ai_settings", kw_names)

        app_src = (REPO_ROOT / "app" / "main.py").read_text(encoding="utf-8")
        self.assertIn('"show_ai_settings": False', app_src)


if __name__ == "__main__":
    unittest.main()
