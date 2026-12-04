"""Persistent SQLite storage layer for StudyBuddy (Member 1).

Implements CRUD operations matching ``shared/CONTRACTS.md`` for:
- Student Profile (``Profile``)
- Notes (``Note``) with automatic seeding of the 3 sample notes
- Study Materials (``StudyMaterial``)
- Quiz Attempts (``QuizAttempt``)
"""

from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

MODULE_DIR = Path(__file__).resolve().parent
REPO_ROOT = MODULE_DIR.parent
DATA_DIR = REPO_ROOT / "data"
DEFAULT_DB_PATH = MODULE_DIR / "studybuddy.db"

DEFAULT_PROFILE_NAME = "Alex"

SAMPLE_NOTES_SPEC: list[dict[str, str]] = [
    {
        "id": "note-1",
        "filename": "notes_computer_networks.md",
        "title": "Computer Networks - Transport & IP",
        "subject": "Computer Networks",
        "sourceType": "file",
        "createdAt": "2026-12-04T10:00:00.000Z",
        "fallback_content": (
            "# Transport Layer & IP Basics\n\n"
            "## Transport Layer\n"
            "The transport layer provides end-to-end communication between application processes "
            "running on different hosts.\n\n"
            "### TCP (Transmission Control Protocol)\n"
            "- Connection-oriented protocol using a three-way handshake (SYN, SYN-ACK, ACK).\n"
            "- Guarantees reliable, ordered, byte-stream delivery using sequence numbers, ACKs, "
            "and retransmissions.\n"
            "- Provides flow control (sliding window) and congestion control (slow start, "
            "congestion avoidance).\n\n"
            "### UDP (User Datagram Protocol)\n"
            "- Connectionless and lightweight protocol with minimal header overhead.\n"
            "- Does not guarantee delivery, ordering, or duplicate protection.\n"
            "- Ideal for real-time streaming, DNS queries, and online gaming.\n\n"
            "## IP Basics\n"
            "- IPv4 uses 32-bit addresses divided into network and host portions via subnet masks "
            "(CIDR notation, e.g., `/24`).\n"
            "- IP is best-effort and connectionless; routers forward packets independently based on "
            "destination IP addresses and routing tables.\n"
        ),
    },
    {
        "id": "note-2",
        "filename": "notes_dbms.md",
        "title": "DBMS - Normalization & Transactions",
        "subject": "DBMS",
        "sourceType": "file",
        "createdAt": "2026-12-04T10:05:00.000Z",
        "fallback_content": (
            "# Normalization & Transactions\n\n"
            "## Database Normalization\n"
            "Normalization reduces data redundancy and prevents insert, update, and delete anomalies.\n\n"
            "- **1NF (First Normal Form):** Atomic attribute values; no repeating groups.\n"
            "- **2NF (Second Normal Form):** In 1NF and no partial dependency of non-key attributes "
            "on part of a composite primary key.\n"
            "- **3NF (Third Normal Form):** In 2NF and no transitive dependency between non-key attributes.\n"
            "- **BCNF (Boyce-Codd Normal Form):** Every determinant is a candidate key.\n\n"
            "## Transactions & ACID Properties\n"
            "A transaction is a logical unit of work that must preserve database consistency.\n\n"
            "- **Atomicity:** All operations succeed together or none take effect (rollback).\n"
            "- **Consistency:** Moves the database from one valid state to another.\n"
            "- **Isolation:** Concurrent transactions do not interfere with each other.\n"
            "- **Durability:** Committed changes survive system crashes via write-ahead logging.\n"
        ),
    },
    {
        "id": "note-3",
        "filename": "notes_operating_systems.md",
        "title": "Operating Systems - CPU Scheduling & Deadlocks",
        "subject": "Operating Systems",
        "sourceType": "file",
        "createdAt": "2026-12-04T10:10:00.000Z",
        "fallback_content": (
            "# CPU Scheduling & Deadlocks\n\n"
            "## CPU Scheduling Algorithms\n"
            "- **FCFS (First-Come, First-Served):** Non-preemptive; simple FIFO queue, can suffer "
            "from the convoy effect.\n"
            "- **SJF (Shortest Job First):** Optimal average waiting time; may cause starvation for "
            "long processes.\n"
            "- **Round Robin (RR):** Preemptive with a fixed time quantum; fair response time for "
            "time-sharing systems.\n"
            "- **Priority Scheduling:** Runs highest-priority ready process; aging prevents starvation.\n\n"
            "## Deadlocks\n"
            "A deadlock occurs when processes wait indefinitely for resources held by each other.\n\n"
            "### Four Coffman Conditions (all must hold simultaneously)\n"
            "1. **Mutual Exclusion:** Resources cannot be shared simultaneously.\n"
            "2. **Hold and Wait:** A process holds resources while waiting for others.\n"
            "3. **No Preemption:** Resources cannot be forcibly taken away.\n"
            "4. **Circular Wait:** A closed chain of processes each waiting for a resource held by the next.\n"
        ),
    },
]


def _resolve_db_path(db_path: str | Path | None = None) -> Path:
    """Resolve the SQLite database file path."""
    if db_path is None:
        return DEFAULT_DB_PATH
    return Path(db_path)


@contextmanager
def _get_connection(db_path: str | Path | None = None) -> Iterator[sqlite3.Connection]:
    """Yield a SQLite connection with row access and guaranteed closure."""
    resolved = _resolve_db_path(db_path)
    resolved.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(resolved))
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _utc_now_iso() -> str:
    """Return current UTC timestamp formatted like ``2026-12-04T10:00:00.000Z``."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def _load_sample_note_content(spec: dict[str, str]) -> str:
    """Load sample note markdown from ``data/`` if present, else use built-in content."""
    candidate = DATA_DIR / spec["filename"]
    if candidate.is_file():
        text = candidate.read_text(encoding="utf-8").strip()
        if text:
            return text
    return spec["fallback_content"]


def init_db(db_path: str | Path | None = None) -> None:
    """Initialize database schema and seed default profile and 3 sample notes once."""
    with _get_connection(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS metadata (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS profile (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                name TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS notes (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                subject TEXT NOT NULL,
                content TEXT NOT NULL,
                source_type TEXT NOT NULL CHECK (source_type IN ('file', 'text')),
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS study_materials (
                note_id TEXT PRIMARY KEY,
                data_json TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS quiz_attempts (
                id TEXT PRIMARY KEY,
                note_id TEXT NOT NULL,
                completed_at TEXT NOT NULL,
                data_json TEXT NOT NULL
            );
            """
        )

        # Seed default student profile if missing
        existing_profile = conn.execute(
            "SELECT name FROM profile WHERE id = 1"
        ).fetchone()
        if existing_profile is None:
            conn.execute(
                "INSERT INTO profile (id, name) VALUES (1, ?)",
                (DEFAULT_PROFILE_NAME,),
            )

        # Seed the 3 sample notes automatically on first initialization
        seeded = conn.execute(
            "SELECT value FROM metadata WHERE key = 'sample_notes_seeded'"
        ).fetchone()
        if seeded is None:
            for spec in SAMPLE_NOTES_SPEC:
                content = _load_sample_note_content(spec)
                conn.execute(
                    """
                    INSERT OR IGNORE INTO notes (id, title, subject, content, source_type, created_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        spec["id"],
                        spec["title"],
                        spec["subject"],
                        content,
                        spec["sourceType"],
                        spec["createdAt"],
                    ),
                )
            conn.execute(
                "INSERT INTO metadata (key, value) VALUES ('sample_notes_seeded', 'true')"
            )

        conn.commit()


def _row_to_note(row: sqlite3.Row) -> dict[str, Any]:
    """Convert a SQLite note row into the shared Note contract dictionary."""
    return {
        "id": row["id"],
        "title": row["title"],
        "subject": row["subject"],
        "content": row["content"],
        "sourceType": row["source_type"],
        "createdAt": row["created_at"],
    }


def get_profile(db_path: str | Path | None = None) -> dict[str, str]:
    """Return the persisted student profile matching ``shared/CONTRACTS.md``."""
    init_db(db_path)
    with _get_connection(db_path) as conn:
        row = conn.execute("SELECT name FROM profile WHERE id = 1").fetchone()
        name = row["name"] if row else DEFAULT_PROFILE_NAME
        return {"name": name}


def save_profile(name: str, db_path: str | Path | None = None) -> dict[str, str]:
    """Persist the student's profile name and return the updated Profile."""
    cleaned = name.strip()
    if not cleaned:
        raise ValueError("Profile name cannot be empty.")

    init_db(db_path)
    with _get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO profile (id, name) VALUES (1, ?)
            ON CONFLICT(id) DO UPDATE SET name = excluded.name
            """,
            (cleaned,),
        )
        conn.commit()
    return {"name": cleaned}


def get_all_notes(db_path: str | Path | None = None) -> list[dict[str, Any]]:
    """Retrieve all saved notes ordered newest-first."""
    init_db(db_path)
    with _get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT id, title, subject, content, source_type, created_at
            FROM notes
            ORDER BY created_at DESC, rowid DESC
            """
        ).fetchall()
    return [_row_to_note(row) for row in rows]


def get_note_by_id(
    note_id: str, db_path: str | Path | None = None
) -> dict[str, Any] | None:
    """Retrieve a single note by ID, or ``None`` if not found."""
    init_db(db_path)
    with _get_connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT id, title, subject, content, source_type, created_at
            FROM notes
            WHERE id = ?
            """,
            (note_id,),
        ).fetchone()
    return _row_to_note(row) if row else None


def add_note(
    title: str,
    subject: str,
    content: str,
    source_type: str = "text",
    db_path: str | Path | None = None,
    note_id: str | None = None,
    created_at: str | None = None,
) -> dict[str, Any]:
    """Validate and persist a new note, returning its contract dictionary."""
    clean_title = title.strip()
    clean_subject = subject.strip()
    clean_content = content.strip()

    if not clean_title:
        raise ValueError("Note title cannot be empty.")
    if not clean_subject:
        raise ValueError("Note subject cannot be empty.")
    if not clean_content:
        raise ValueError("Note content cannot be empty.")
    if source_type not in ("file", "text"):
        raise ValueError("sourceType must be 'file' or 'text'.")

    resolved_id = note_id or f"note-{uuid.uuid4().hex[:8]}"
    resolved_created_at = created_at or _utc_now_iso()

    init_db(db_path)
    with _get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO notes (id, title, subject, content, source_type, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                resolved_id,
                clean_title,
                clean_subject,
                clean_content,
                source_type,
                resolved_created_at,
            ),
        )
        conn.commit()

    return {
        "id": resolved_id,
        "title": clean_title,
        "subject": clean_subject,
        "content": clean_content,
        "sourceType": source_type,
        "createdAt": resolved_created_at,
    }


def delete_note(note_id: str, db_path: str | Path | None = None) -> bool:
    """Delete a note (and its cached study material) by ID. Returns True if deleted."""
    init_db(db_path)
    with _get_connection(db_path) as conn:
        cursor = conn.execute("DELETE FROM notes WHERE id = ?", (note_id,))
        conn.execute("DELETE FROM study_materials WHERE note_id = ?", (note_id,))
        conn.commit()
        return cursor.rowcount > 0


def restore_sample_notes(db_path: str | Path | None = None) -> int:
    """Restore any missing sample notes without overwriting existing ones."""
    init_db(db_path)
    restored = 0
    with _get_connection(db_path) as conn:
        for spec in SAMPLE_NOTES_SPEC:
            content = _load_sample_note_content(spec)
            cursor = conn.execute(
                """
                INSERT OR IGNORE INTO notes (id, title, subject, content, source_type, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    spec["id"],
                    spec["title"],
                    spec["subject"],
                    content,
                    spec["sourceType"],
                    spec["createdAt"],
                ),
            )
            restored += cursor.rowcount
        conn.commit()
    return restored


def get_notes_summary(db_path: str | Path | None = None) -> dict[str, Any]:
    """Return total notes count, unique subject count, and sorted subject list."""
    notes = get_all_notes(db_path)
    subjects = sorted({note["subject"].strip() for note in notes if note["subject"].strip()})
    return {
        "total_notes": len(notes),
        "total_subjects": len(subjects),
        "subjects": subjects,
    }


def save_study_material(
    note_id: str,
    material: dict[str, Any],
    db_path: str | Path | None = None,
) -> dict[str, Any]:
    """Persist generated ``StudyMaterial`` JSON for a note."""
    init_db(db_path)
    payload = dict(material)
    payload.setdefault("noteId", note_id)
    now = _utc_now_iso()
    with _get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO study_materials (note_id, data_json, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(note_id) DO UPDATE SET
                data_json = excluded.data_json,
                updated_at = excluded.updated_at
            """,
            (note_id, json.dumps(payload), now),
        )
        conn.commit()
    return payload


def get_study_material(
    note_id: str, db_path: str | Path | None = None
) -> dict[str, Any] | None:
    """Retrieve persisted ``StudyMaterial`` JSON for a note, if cached."""
    init_db(db_path)
    with _get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT data_json FROM study_materials WHERE note_id = ?",
            (note_id,),
        ).fetchone()
    return json.loads(row["data_json"]) if row else None


def save_quiz_attempt(
    attempt: dict[str, Any], db_path: str | Path | None = None
) -> dict[str, Any]:
    """Persist a ``QuizAttempt`` matching ``shared/CONTRACTS.md``."""
    init_db(db_path)
    payload = dict(attempt)
    attempt_id = payload.get("id") or f"attempt-{uuid.uuid4().hex[:8]}"
    payload["id"] = attempt_id
    note_id = payload.get("noteId", "")
    completed_at = payload.get("completedAt") or _utc_now_iso()
    payload["completedAt"] = completed_at

    with _get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO quiz_attempts (id, note_id, completed_at, data_json)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                note_id = excluded.note_id,
                completed_at = excluded.completed_at,
                data_json = excluded.data_json
            """,
            (attempt_id, note_id, completed_at, json.dumps(payload)),
        )
        conn.commit()
    return payload


def get_all_quiz_attempts(db_path: str | Path | None = None) -> list[dict[str, Any]]:
    """Retrieve all persisted quiz attempts ordered newest-first."""
    init_db(db_path)
    with _get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT data_json FROM quiz_attempts ORDER BY completed_at DESC, rowid DESC"
        ).fetchall()
    return [json.loads(row["data_json"]) for row in rows]
