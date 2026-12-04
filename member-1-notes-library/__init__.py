"""Member 1: Notes Library and Persistent Storage module for StudyBuddy."""

from .database import (
    DEFAULT_DB_PATH,
    add_note,
    delete_note,
    get_all_notes,
    get_all_quiz_attempts,
    get_note_by_id,
    get_notes_summary,
    get_profile,
    get_study_material,
    init_db,
    restore_sample_notes,
    save_profile,
    save_quiz_attempt,
    save_study_material,
)
from .notes_library import render_notes_library

__all__ = [
    "DEFAULT_DB_PATH",
    "add_note",
    "delete_note",
    "get_all_notes",
    "get_all_quiz_attempts",
    "get_note_by_id",
    "get_notes_summary",
    "get_profile",
    "get_study_material",
    "init_db",
    "render_notes_library",
    "restore_sample_notes",
    "save_profile",
    "save_quiz_attempt",
    "save_study_material",
]
