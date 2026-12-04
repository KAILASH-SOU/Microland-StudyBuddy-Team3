"""Streamlit AppTest integration tests for member-1-notes-library/notes_library.py."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

from streamlit.testing.v1 import AppTest

MODULE_DIR = Path(__file__).resolve().parents[1]
if str(MODULE_DIR) not in sys.path:
    sys.path.insert(0, str(MODULE_DIR))

import database as db  # noqa: E402


def _build_test_app(db_path: Path) -> AppTest:
    script = f"""
import sys
sys.path.insert(0, {str(MODULE_DIR)!r})
from pathlib import Path
from notes_library import render_notes_library

render_notes_library(db_path=Path({str(db_path)!r}))
"""
    return AppTest.from_string(script)


class NotesLibraryUITests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp_dir = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self._tmp_dir.name)

    def tearDown(self) -> None:
        self._tmp_dir.cleanup()

    def test_renders_headings_tabs_and_three_sample_notes(self) -> None:
        db_file = self.tmp_path / "ui_test.db"
        at = _build_test_app(db_file).run()

        self.assertFalse(at.exception)

        markdown_text = "\n".join(el.value for el in at.markdown)
        header_text = "\n".join(el.value for el in at.header)
        subheader_text = "\n".join(el.value for el in at.subheader)

        self.assertIn("StudyBuddy", markdown_text)
        self.assertIn("Notes Library", header_text)
        self.assertIn("Total Notes", markdown_text)
        self.assertIn("Total Subjects", markdown_text)
        self.assertIn("Saved Notes", subheader_text)

        # Three sample notes appear automatically
        self.assertIn("Computer Networks - Transport & IP", markdown_text)
        self.assertIn("DBMS - Normalization & Transactions", markdown_text)
        self.assertIn("Operating Systems - CPU Scheduling & Deadlocks", markdown_text)

        # Both required tabs exist
        tab_labels = [t.label for t in at.tabs]
        self.assertIn("Upload File", tab_labels)
        self.assertIn("Paste Text", tab_labels)

    def test_paste_text_and_delete_persist_via_ui(self) -> None:
        db_file = self.tmp_path / "ui_crud.db"
        at = _build_test_app(db_file).run()
        self.assertFalse(at.exception)

        # Fill Paste Text form inputs
        at.text_input(key="sb_paste_title").set_value("Linear Algebra - Eigenvalues")
        at.text_input(key="sb_paste_subject").set_value("Mathematics")
        at.text_area(key="sb_paste_content").set_value(
            "An eigenvector satisfies Av = lambda v."
        )

        # Submit the Paste Text form button
        paste_submit = [
            btn for btn in at.button if btn.label == "Save Pasted Note"
        ][0]
        paste_submit.click().run()

        self.assertFalse(at.exception)
        notes = db.get_all_notes(db_path=db_file)
        self.assertEqual(len(notes), 4)
        self.assertTrue(any(n["title"] == "Linear Algebra - Eigenvalues" for n in notes))

        # Delete the newly created note using its Delete button
        created_note = next(
            n for n in notes if n["title"] == "Linear Algebra - Eigenvalues"
        )
        delete_btn = [
            btn for btn in at.button if btn.key == f"sb_delete_{created_note['id']}"
        ][0]
        delete_btn.click().run()

        self.assertFalse(at.exception)
        remaining = db.get_all_notes(db_path=db_file)
        self.assertEqual(len(remaining), 3)
        self.assertTrue(all(n["id"] != created_note["id"] for n in remaining))


if __name__ == "__main__":
    unittest.main()
