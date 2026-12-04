"""Helpers for student profile setup (name + target no. of notes) and batch note creation."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def get_extended_profile(m1_db: Any, db_path: str | Path | None = None) -> dict[str, Any]:
    """Read student name and target_notes from Member 1's SQLite database."""
    m1_db.init_db(db_path=db_path)
    base_profile = m1_db.get_profile(db_path=db_path)

    target_notes = 3
    profile_created = False

    with m1_db._get_connection(db_path=db_path) as conn:
        rows = conn.execute(
            "SELECT key, value FROM metadata WHERE key IN ('target_notes', 'profile_created')"
        ).fetchall()
        meta = {row["key"]: row["value"] for row in rows}
        if "target_notes" in meta:
            try:
                target_notes = max(1, int(meta["target_notes"]))
            except ValueError:
                target_notes = 3
        profile_created = meta.get("profile_created") == "true"

    return {
        "name": base_profile["name"],
        "target_notes": target_notes,
        "profile_created": profile_created,
    }


def save_extended_profile(
    m1_db: Any,
    name: str,
    target_notes: int,
    db_path: str | Path | None = None,
) -> dict[str, Any]:
    """Save student profile name and target number of notes into Member 1's SQLite DB."""
    saved_base = m1_db.save_profile(name, db_path=db_path)
    try:
        cleaned_target = int(target_notes)
    except (TypeError, ValueError) as exc:
        raise ValueError("Number of notes must be a valid integer.") from exc

    if not (1 <= cleaned_target <= 50):
        raise ValueError("Target number of notes must be between 1 and 50.")

    with m1_db._get_connection(db_path=db_path) as conn:
        conn.execute(
            """
            INSERT INTO metadata (key, value) VALUES ('target_notes', ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value
            """,
            (str(cleaned_target),),
        )
        conn.execute(
            """
            INSERT INTO metadata (key, value) VALUES ('profile_created', 'true')
            ON CONFLICT(key) DO UPDATE SET value = excluded.value
            """,
            (),
        )
        conn.commit()

    return {
        "name": saved_base["name"],
        "target_notes": cleaned_target,
        "profile_created": True,
    }


def add_multiple_notes(
    m1_db: Any,
    notes_inputs: list[dict[str, str]],
    db_path: str | Path | None = None,
) -> list[dict[str, Any]]:
    """Validate and save multiple pasted notes via Member 1's database."""
    if not notes_inputs:
        raise ValueError("Please enter at least one note.")

    for idx, item in enumerate(notes_inputs, start=1):
        if not str(item.get("title") or "").strip():
            raise ValueError(f"Note {idx} is missing a title.")
        if not str(item.get("subject") or "").strip():
            raise ValueError(f"Note {idx} is missing a subject.")
        if not str(item.get("content") or "").strip():
            raise ValueError(f"Note {idx} has empty content.")

    created: list[dict[str, Any]] = []
    for item in notes_inputs:
        note = m1_db.add_note(
            title=item["title"],
            subject=item["subject"],
            content=item["content"],
            source_type="text",
            db_path=db_path,
        )
        created.append(note)
    return created
