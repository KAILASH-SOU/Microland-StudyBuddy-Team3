"""Unit and persistence tests for member-1-notes-library/database.py."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

MODULE_DIR = Path(__file__).resolve().parents[1]
if str(MODULE_DIR) not in sys.path:
    sys.path.insert(0, str(MODULE_DIR))

import database as db  # noqa: E402


class DatabaseTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp_dir = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self._tmp_dir.name)

    def tearDown(self) -> None:
        self._tmp_dir.cleanup()

    def test_init_seeds_three_sample_notes_and_default_profile(self) -> None:
        db_file = self.tmp_path / "test_studybuddy.db"
        db.init_db(db_path=db_file)

        profile = db.get_profile(db_path=db_file)
        self.assertEqual(profile, {"name": "Alex"})

        notes = db.get_all_notes(db_path=db_file)
        self.assertEqual(len(notes), 3)

        expected_keys = {"id", "title", "subject", "content", "sourceType", "createdAt"}
        for note in notes:
            self.assertTrue(expected_keys.issubset(note.keys()))
            self.assertIn(note["sourceType"], ("file", "text"))
            self.assertTrue(note["createdAt"].endswith("Z"))
            self.assertGreater(len(note["content"].strip()), 0)

        titles = {n["title"] for n in notes}
        self.assertIn("Computer Networks - Transport & IP", titles)
        self.assertIn("DBMS - Normalization & Transactions", titles)
        self.assertIn("Operating Systems - CPU Scheduling & Deadlocks", titles)

    def test_add_text_and_file_notes_persist_across_reinit(self) -> None:
        db_file = self.tmp_path / "persist.db"
        db.init_db(db_path=db_file)

        text_note = db.add_note(
            title="Algorithms - Dynamic Programming",
            subject="Algorithms",
            content="Memoization and tabulation solve overlapping subproblems.",
            source_type="text",
            db_path=db_file,
        )
        file_note = db.add_note(
            title="Software Engineering - SOLID",
            subject="Software Engineering",
            content="Single Responsibility Principle.",
            source_type="file",
            db_path=db_file,
        )

        # Re-initialize to simulate a page refresh / new app session
        db.init_db(db_path=db_file)
        notes = db.get_all_notes(db_path=db_file)
        ids = {n["id"] for n in notes}

        self.assertIn(text_note["id"], ids)
        self.assertIn(file_note["id"], ids)
        self.assertEqual(len(notes), 5)

        fetched = db.get_note_by_id(text_note["id"], db_path=db_file)
        self.assertIsNotNone(fetched)
        assert fetched is not None
        self.assertEqual(fetched["sourceType"], "text")
        self.assertEqual(fetched["subject"], "Algorithms")

    def test_delete_note_persists_and_does_not_reseed(self) -> None:
        db_file = self.tmp_path / "delete.db"
        db.init_db(db_path=db_file)

        self.assertTrue(db.delete_note("note-1", db_path=db_file))
        self.assertFalse(db.delete_note("note-1", db_path=db_file))

        # Re-initializing must not silently bring back a deleted sample note
        db.init_db(db_path=db_file)
        notes = db.get_all_notes(db_path=db_file)
        self.assertEqual(len(notes), 2)
        self.assertTrue(all(n["id"] != "note-1" for n in notes))

        # Explicit restore brings missing sample note back
        restored = db.restore_sample_notes(db_path=db_file)
        self.assertEqual(restored, 1)
        self.assertEqual(len(db.get_all_notes(db_path=db_file)), 3)

    def test_notes_summary_counts(self) -> None:
        db_file = self.tmp_path / "summary.db"
        db.init_db(db_path=db_file)

        summary = db.get_notes_summary(db_path=db_file)
        self.assertEqual(summary["total_notes"], 3)
        self.assertEqual(summary["total_subjects"], 3)

        db.add_note(
            title="TCP Congestion Control",
            subject="Computer Networks",
            content="AIMD and slow start details.",
            source_type="text",
            db_path=db_file,
        )
        updated_summary = db.get_notes_summary(db_path=db_file)
        self.assertEqual(updated_summary["total_notes"], 4)
        self.assertEqual(updated_summary["total_subjects"], 3)

    def test_validation_errors(self) -> None:
        db_file = self.tmp_path / "validation.db"
        with self.assertRaises(ValueError):
            db.add_note("", "Subject", "Content", db_path=db_file)
        with self.assertRaises(ValueError):
            db.add_note("Title", "", "Content", db_path=db_file)
        with self.assertRaises(ValueError):
            db.add_note("Title", "Subject", "   ", db_path=db_file)
        with self.assertRaises(ValueError):
            db.add_note("Title", "Subject", "Content", source_type="pdf", db_path=db_file)
        with self.assertRaises(ValueError):
            db.save_profile("   ", db_path=db_file)

    def test_profile_study_material_and_attempts_persistence(self) -> None:
        db_file = self.tmp_path / "contracts.db"
        saved_profile = db.save_profile("Sam", db_path=db_file)
        self.assertEqual(saved_profile, {"name": "Sam"})
        self.assertEqual(db.get_profile(db_path=db_file), {"name": "Sam"})

        material = {
            "noteId": "note-1",
            "summary": "Summary text",
            "keyConcepts": [{"term": "TCP", "description": "Reliable transport"}],
            "flashcards": [],
        }
        db.save_study_material("note-1", material, db_path=db_file)
        self.assertEqual(db.get_study_material("note-1", db_path=db_file), material)

        attempt = {
            "id": "attempt-1",
            "noteId": "note-1",
            "noteTitle": "Computer Networks - Transport & IP",
            "subject": "Computer Networks",
            "difficulty": "medium",
            "completedAt": "2026-12-04T10:15:00.000Z",
            "score": 4,
            "totalQuestions": 5,
            "percentage": 80,
            "topicBreakdown": {"Transport Layer": {"correct": 4, "total": 5}},
            "answers": [],
        }
        db.save_quiz_attempt(attempt, db_path=db_file)
        attempts = db.get_all_quiz_attempts(db_path=db_file)
        self.assertEqual(len(attempts), 1)
        self.assertEqual(attempts[0]["id"], "attempt-1")


if __name__ == "__main__":
    unittest.main()
