"""Safe dynamic loader for all 5 hyphenated member folders without module-name collisions."""

from __future__ import annotations

import importlib
import importlib.util
from pathlib import Path
import sys
from types import ModuleType
from typing import Any


REPO_ROOT = Path(__file__).resolve().parent.parent
_LOADED_MTIMES: dict[str, float] = {}


def _reload_if_changed(module_name: str, file_path: Path) -> None:
    """Reload an already-imported module when its source file changed on disk."""
    mod = sys.modules.get(module_name)
    if mod is None or not file_path.exists():
        return
    mtime = file_path.stat().st_mtime
    if _LOADED_MTIMES.get(module_name) == mtime:
        return
    importlib.reload(mod)
    _LOADED_MTIMES[module_name] = mtime


def _refresh_member3_submodules(m3_dir: Path) -> None:
    """Reload any modified Member 3 modules in dependency order during hot-reload."""
    ordered_files = [
        ("member3_quiz_engine.models", m3_dir / "models.py"),
        ("member3_quiz_engine.llm_client", m3_dir / "llm_client.py"),
        ("member3_quiz_engine.prompt_builder", m3_dir / "prompt_builder.py"),
        ("member3_quiz_engine.quiz_validator", m3_dir / "quiz_validator.py"),
        ("member3_quiz_engine.offline_fallback", m3_dir / "offline_fallback.py"),
        ("member3_quiz_engine.quiz_grader", m3_dir / "quiz_grader.py"),
        ("member3_quiz_engine.quiz_generator", m3_dir / "quiz_generator.py"),
        ("member3_quiz_engine.quiz_runner", m3_dir / "quiz_runner.py"),
        ("member3_quiz_engine.quiz_setup_client", m3_dir / "quiz_setup_client.py"),
        ("member3_quiz_engine.quiz_api", m3_dir / "quiz_api.py"),
        ("member3_quiz_engine.quiz_ui", m3_dir / "quiz_ui.py"),
    ]
    for mod_name, file_path in ordered_files:
        _reload_if_changed(mod_name, file_path)


def _load_package(package_name: str, folder_path: Path) -> ModuleType:
    """Register a hyphenated folder as an importable Python package."""
    if package_name in sys.modules:
        return sys.modules[package_name]

    init_file = folder_path / "__init__.py"
    spec = importlib.util.spec_from_file_location(
        package_name,
        init_file,
        submodule_search_locations=[str(folder_path)],
    )
    if spec is None or spec.loader is None:
        raise ImportError(f"Could not create package spec for {folder_path}")

    module = importlib.util.module_from_spec(spec)
    sys.modules[package_name] = module
    spec.loader.exec_module(module)
    return module


def _load_file_module(module_name: str, file_path: Path) -> ModuleType:
    """Load a standalone Python file under a unique module name (reloading if edited)."""
    mtime = file_path.stat().st_mtime if file_path.exists() else 0.0
    if module_name in sys.modules and _LOADED_MTIMES.get(module_name) == mtime:
        return sys.modules[module_name]

    spec = importlib.util.spec_from_file_location(module_name, file_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Could not load module from {file_path}")

    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    _LOADED_MTIMES[module_name] = mtime
    return module


def load_member1_db() -> ModuleType:
    """Load Member 1's SQLite database module."""
    m1_dir = REPO_ROOT / "member-1-notes-library"
    if str(m1_dir) not in sys.path:
        sys.path.insert(0, str(m1_dir))
    return importlib.import_module("database")


def load_member1_ui() -> ModuleType:
    """Load Member 1's Notes Library Streamlit module."""
    m1_dir = REPO_ROOT / "member-1-notes-library"
    if str(m1_dir) not in sys.path:
        sys.path.insert(0, str(m1_dir))
    return importlib.import_module("notes_library")


def load_member2_api() -> ModuleType:
    """Load Member 2's Study View FastAPI module."""
    m2_dir = REPO_ROOT / "member-2-study-view"
    if str(m2_dir) not in sys.path:
        sys.path.insert(0, str(m2_dir))
    return _load_file_module("member2_api", m2_dir / "api.py")


def load_member2_ui() -> ModuleType:
    """Load Member 2's Study View Streamlit module."""
    m2_dir = REPO_ROOT / "member-2-study-view"
    if str(m2_dir) not in sys.path:
        sys.path.insert(0, str(m2_dir))
    return _load_file_module("member2_streamlit_app", m2_dir / "streamlit_app.py")


def load_member2_study_service() -> tuple[ModuleType, ModuleType]:
    """Load Member 2's study_service and flashcard_state for direct Python execution."""
    m2_dir = REPO_ROOT / "member-2-study-view"
    if str(m2_dir) not in sys.path:
        sys.path.insert(0, str(m2_dir))
    service_mod = _load_file_module("member2_study_service", m2_dir / "study_service.py")
    deck_mod = _load_file_module("member2_flashcard_state", m2_dir / "flashcard_state.py")
    return service_mod, deck_mod


def load_member3_api() -> ModuleType:
    """Load Member 3's Quiz FastAPI module inside its isolated package."""
    m3_dir = REPO_ROOT / "member-3-quiz-engine"
    _load_package("member3_quiz_engine", m3_dir)
    _refresh_member3_submodules(m3_dir)
    mod = importlib.import_module("member3_quiz_engine.quiz_api")
    _LOADED_MTIMES.setdefault("member3_quiz_engine.quiz_api", (m3_dir / "quiz_api.py").stat().st_mtime)
    return mod


def load_member3_ui() -> ModuleType:
    """Load Member 3's Quiz Streamlit module inside its isolated package."""
    m3_dir = REPO_ROOT / "member-3-quiz-engine"
    _load_package("member3_quiz_engine", m3_dir)
    _refresh_member3_submodules(m3_dir)
    mod = importlib.import_module("member3_quiz_engine.quiz_ui")
    _LOADED_MTIMES.setdefault("member3_quiz_engine.quiz_ui", (m3_dir / "quiz_ui.py").stat().st_mtime)
    return mod


def load_member4_ui() -> ModuleType:
    """Load Member 4's Results Streamlit module."""
    m4_dir = REPO_ROOT / "member-4-results"
    return _load_file_module("member4_results_view", m4_dir / "results_view.py")


def load_member5_service() -> tuple[ModuleType, ModuleType]:
    """Load Member 5's storage/analytics service and schemas (no FastAPI required)."""
    m5_dir = REPO_ROOT / "member-5-progress-dashboard"
    if str(m5_dir) not in sys.path:
        sys.path.insert(0, str(m5_dir))
    service_mod = importlib.import_module("backend.progress_service")
    schemas_mod = importlib.import_module("backend.schemas")
    return service_mod, schemas_mod


def load_member5_api() -> ModuleType:
    """Load Member 5's FastAPI main module."""
    m5_dir = REPO_ROOT / "member-5-progress-dashboard"
    if str(m5_dir) not in sys.path:
        sys.path.insert(0, str(m5_dir))
    return importlib.import_module("backend.main")


def load_member5_ui() -> tuple[ModuleType, ModuleType]:
    """Load Member 5's Streamlit dashboard helpers and page components."""
    m5_frontend_dir = REPO_ROOT / "member-5-progress-dashboard" / "frontend"
    if str(m5_frontend_dir) not in sys.path:
        sys.path.insert(0, str(m5_frontend_dir))
    progress_api_mod = importlib.import_module("progress_api")
    page_mod = _load_file_module(
        "member5_progress_page",
        m5_frontend_dir / "pages" / "5_progress_dashboard.py",
    )
    return progress_api_mod, page_mod
