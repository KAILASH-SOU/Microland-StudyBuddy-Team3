"""Helpers to load the 3 supplied Markdown sample notes or user-pasted text."""

import os
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

SAMPLE_NOTE_METADATA = {
    "notes_computer_networks.md": {
        "id": "note-cn",
        "title": "Computer Networks - Transport Layer and IP Basics",
        "subject": "Computer Networks",
    },
    "notes_dbms.md": {
        "id": "note-dbms",
        "title": "DBMS - Normalization and Transactions",
        "subject": "DBMS",
    },
    "notes_operating_systems.md": {
        "id": "note-os",
        "title": "Operating Systems - CPU Scheduling and Deadlocks",
        "subject": "Operating Systems",
    },
}


def _repo_root() -> Path:
    return Path(__file__).resolve().parent.parent


def _extract_title_from_markdown(content: str, fallback: str) -> str:
    for line in content.splitlines():
        stripped = line.strip()
        if stripped.startswith("# "):
            return stripped[2:].strip() or fallback
    return fallback


def _build_sample_note(filename: str, content: str) -> Dict[str, Any]:
    meta = SAMPLE_NOTE_METADATA[filename]
    return {
        "id": meta["id"],
        "title": _extract_title_from_markdown(content, meta["title"]),
        "subject": meta["subject"],
        "content": content.strip(),
        "sourceType": "file",
        "createdAt": datetime.now(timezone.utc).isoformat(),
    }


def _find_zip_fallback() -> Path | None:
    env_zip = os.environ.get("STUDYBUDDY_DATA_ZIP", "").strip()
    candidates = []
    if env_zip:
        candidates.append(Path(env_zip))
    candidates.extend(
        [
            _repo_root() / "data" / "P3_StudyBuddy_Data.zip",
            Path.home()
            / "Downloads"
            / "Hackathon_Problem Statement & Data"
            / "Hackathon_Problem Statement & Data"
            / "P3_StudyBuddy_Data.zip",
        ]
    )
    for path in candidates:
        if path.is_file():
            return path
    return None


def load_sample_notes() -> List[Dict[str, Any]]:
    """Load the 3 sample Markdown notes from `data/` or `P3_StudyBuddy_Data.zip`.

    Looks in `<repo>/data/` first (standard project location), and falls back to
    `P3_StudyBuddy_Data.zip` if the archive hasn't been unzipped into `data/` yet.
    """
    data_dir = _repo_root() / "data"
    notes: List[Dict[str, Any]] = []

    # 1. Preferred: unzipped files inside <repo>/data/
    if data_dir.is_dir():
        for filename in SAMPLE_NOTE_METADATA:
            file_path = data_dir / filename
            if file_path.is_file():
                content = file_path.read_text(encoding="utf-8")
                notes.append(_build_sample_note(filename, content))

    if len(notes) == len(SAMPLE_NOTE_METADATA):
        return notes

    # 2. Fallback: read directly from P3_StudyBuddy_Data.zip without modifying data/
    zip_path = _find_zip_fallback()
    if zip_path is not None:
        loaded_names = {
            fname
            for fname, meta in SAMPLE_NOTE_METADATA.items()
            if any(n["id"] == meta["id"] for n in notes)
        }
        with zipfile.ZipFile(zip_path, "r") as zf:
            names_in_zip = set(zf.namelist())
            for filename in SAMPLE_NOTE_METADATA:
                if filename in loaded_names or filename not in names_in_zip:
                    continue
                content = zf.read(filename).decode("utf-8", errors="replace")
                notes.append(_build_sample_note(filename, content))

    return notes


def create_pasted_note(title: str, subject: str, content: str) -> Dict[str, Any]:
    """Create a Note dictionary from user-pasted study text."""
    return {
        "id": "",  # validator.prepare_note_input assigns a stable hash-based id
        "title": (title or "").strip() or "Pasted Study Notes",
        "subject": (subject or "").strip() or "Custom Notes",
        "content": content or "",
        "sourceType": "text",
        "createdAt": datetime.now(timezone.utc).isoformat(),
    }
