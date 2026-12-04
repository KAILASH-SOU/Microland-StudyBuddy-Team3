"""Persistence/caching adapter for StudyMaterial records keyed by noteId."""

import json
import tempfile
from pathlib import Path
from typing import Any, Dict, Optional, Protocol

DEFAULT_CACHE_PATH = Path(tempfile.gettempdir()) / "studybuddy_study_materials.json"


class StudyMaterialStorage(Protocol):
    """Interface allowing Member 1 / app/ storage to plug into Member 2."""

    def get(self, note_id: str) -> Optional[Dict[str, Any]]:
        ...

    def save(self, note_id: str, record: Dict[str, Any]) -> None:
        ...


class FileStudyMaterialStorage:
    """Simple JSON-file cache stored outside git (temp dir) by default."""

    def __init__(self, cache_path: Optional[Path | str] = None) -> None:
        self.cache_path = Path(cache_path) if cache_path is not None else DEFAULT_CACHE_PATH

    def _read_all(self) -> Dict[str, Dict[str, Any]]:
        if not self.cache_path.is_file():
            return {}
        try:
            data = json.loads(self.cache_path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def _write_all(self, payload: Dict[str, Dict[str, Any]]) -> None:
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        self.cache_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def get(self, note_id: str) -> Optional[Dict[str, Any]]:
        return self._read_all().get(note_id)

    def save(self, note_id: str, record: Dict[str, Any]) -> None:
        data = self._read_all()
        data[note_id] = record
        self._write_all(data)


class InMemoryStudyMaterialStorage:
    """In-memory storage useful for unit tests or ephemeral sessions."""

    def __init__(self) -> None:
        self._store: Dict[str, Dict[str, Any]] = {}

    def get(self, note_id: str) -> Optional[Dict[str, Any]]:
        return self._store.get(note_id)

    def save(self, note_id: str, record: Dict[str, Any]) -> None:
        self._store[note_id] = record
