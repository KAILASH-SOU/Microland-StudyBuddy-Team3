"""HTTP client and pure data-formatting helpers for the Progress Dashboard Streamlit page."""

from __future__ import annotations

import os
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

import requests

DEFAULT_API_BASE_URL = "http://localhost:8000"
DEFAULT_TIMEOUT_SECONDS = 5.0


class ProgressAPIError(RuntimeError):
    """Raised when the FastAPI backend is unreachable or returns an invalid response."""


def get_api_base_url() -> str:
    """Resolve the StudyBuddy FastAPI base URL from environment or default localhost."""
    return os.getenv("STUDYBUDDY_API_URL", DEFAULT_API_BASE_URL).rstrip("/")


def fetch_progress(
    api_base_url: Optional[str] = None,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
) -> Dict[str, Any]:
    """Fetch aggregated progress data from GET /api/progress."""
    base_url = (api_base_url or get_api_base_url()).rstrip("/")
    url = f"{base_url}/api/progress"

    try:
        response = requests.get(url, timeout=timeout)
        response.raise_for_status()
        payload = response.json()
    except requests.exceptions.ConnectionError as exc:
        raise ProgressAPIError(
            f"Could not connect to the StudyBuddy backend at {base_url}. "
            "Ensure FastAPI is running (`uvicorn backend.main:app --reload`)."
        ) from exc
    except requests.exceptions.Timeout as exc:
        raise ProgressAPIError(
            f"Timed out waiting for the StudyBuddy backend at {url}."
        ) from exc
    except requests.exceptions.HTTPError as exc:
        status_code = exc.response.status_code if exc.response is not None else "unknown"
        raise ProgressAPIError(
            f"Backend returned HTTP {status_code} for GET /api/progress."
        ) from exc
    except (requests.exceptions.RequestException, ValueError) as exc:
        raise ProgressAPIError(
            f"Failed to read valid progress data from {url}: {exc}"
        ) from exc

    if not isinstance(payload, dict):
        raise ProgressAPIError("Unexpected response format from GET /api/progress.")
    return payload


def seed_sample_attempts(
    api_base_url: Optional[str] = None,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
) -> Dict[str, Any]:
    """Trigger POST /api/progress/seed to populate 3 sample quiz attempts."""
    base_url = (api_base_url or get_api_base_url()).rstrip("/")
    url = f"{base_url}/api/progress/seed"

    try:
        response = requests.post(url, timeout=timeout)
        response.raise_for_status()
        payload = response.json()
    except requests.exceptions.ConnectionError as exc:
        raise ProgressAPIError(
            f"Could not connect to the StudyBuddy backend at {base_url} to seed sample attempts."
        ) from exc
    except requests.exceptions.Timeout as exc:
        raise ProgressAPIError(
            f"Timed out waiting for POST /api/progress/seed at {url}."
        ) from exc
    except requests.exceptions.HTTPError as exc:
        status_code = exc.response.status_code if exc.response is not None else "unknown"
        raise ProgressAPIError(
            f"Backend returned HTTP {status_code} for POST /api/progress/seed."
        ) from exc
    except (requests.exceptions.RequestException, ValueError) as exc:
        raise ProgressAPIError(
            f"Failed to seed sample attempts from {url}: {exc}"
        ) from exc

    if not isinstance(payload, dict):
        raise ProgressAPIError("Unexpected response format from POST /api/progress/seed.")
    return payload


def format_timestamp(iso_ts: str) -> str:
    """Format an ISO 8601 timestamp into a readable local-style date/time string."""
    cleaned = (iso_ts or "").strip()
    if not cleaned:
        return "Unknown"
    normalized = cleaned[:-1] + "+00:00" if cleaned.endswith("Z") else cleaned
    try:
        dt = datetime.fromisoformat(normalized)
        return dt.strftime("%Y-%m-%d %H:%M")
    except ValueError:
        return cleaned


def get_weakest_topic(topic_stats: List[Dict[str, Any]]) -> Tuple[str, Optional[str]]:
    """Return (display_label, delta_text) for the lowest-accuracy topic."""
    if not topic_stats:
        return "No topics yet", None

    sorted_topics = sorted(
        topic_stats,
        key=lambda item: (float(item.get("accuracy_pct", 0.0)), item.get("topic", "")),
    )
    weakest = sorted_topics[0]
    topic_name = str(weakest.get("topic", "Unknown"))
    accuracy = float(weakest.get("accuracy_pct", 0.0))
    is_weak = bool(weakest.get("is_weak", accuracy < 60.0))
    status_label = "Needs Work" if is_weak else "Lowest"
    return topic_name, f"{accuracy:.1f}% ({status_label})"


def build_trend_rows(attempts: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Prepare chronological rows for the Score Trend Chart."""
    rows: List[Dict[str, Any]] = []
    for idx, attempt in enumerate(attempts, start=1):
        score = int(attempt.get("score", 0))
        total = int(attempt.get("total_questions", 0))
        pct = float(
            attempt.get("percentage")
            if attempt.get("percentage") is not None
            else (round((score / total) * 100.0, 1) if total > 0 else 0.0)
        )
        formatted_date = format_timestamp(str(attempt.get("timestamp", "")))
        rows.append(
            {
                "AttemptOrder": idx,
                "Attempt": f"#{idx} ({formatted_date[:10]})",
                "Date": formatted_date,
                "Note Title": str(attempt.get("note_title", "Untitled")),
                "Subject": str(attempt.get("subject", "General")),
                "Score": f"{score}/{total}",
                "Score (%)": pct,
            }
        )
    return rows


def extract_subjects(attempts: List[Dict[str, Any]]) -> List[str]:
    """Return sorted unique subjects from attempts."""
    subjects = {
        str(attempt.get("subject", "")).strip()
        for attempt in attempts
        if str(attempt.get("subject", "")).strip()
    }
    return sorted(subjects)


def build_history_rows(
    attempts: List[Dict[str, Any]],
    subject_filter: str = "All Subjects",
) -> List[Dict[str, Any]]:
    """Format attempt history rows (newest first), optionally filtered by subject."""
    filtered = attempts
    if subject_filter and subject_filter != "All Subjects":
        filtered = [
            item
            for item in attempts
            if str(item.get("subject", "")).strip() == subject_filter
        ]

    # Show newest attempts at the top of the history table.
    rows: List[Dict[str, Any]] = []
    for attempt in reversed(filtered):
        score = int(attempt.get("score", 0))
        total = int(attempt.get("total_questions", 0))
        pct = float(
            attempt.get("percentage")
            if attempt.get("percentage") is not None
            else (round((score / total) * 100.0, 1) if total > 0 else 0.0)
        )
        rows.append(
            {
                "Date": format_timestamp(str(attempt.get("timestamp", ""))),
                "Note Title": str(attempt.get("note_title", "Untitled")),
                "Subject": str(attempt.get("subject", "General")),
                "Score": f"{score}/{total}",
                "Percentage": f"{pct:.1f}%",
            }
        )
    return rows
