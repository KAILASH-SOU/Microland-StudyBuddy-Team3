"""Streamlit UI for Member 3: Screen 3 — Quiz Setup & Per-Question Quiz Runner."""

from __future__ import annotations

from pathlib import Path
import sys
import tempfile
from typing import Any, Callable

import requests
import streamlit as st

if __package__ in (None, ""):
    _MODULE_DIR = Path(__file__).resolve().parent
    if str(_MODULE_DIR) not in sys.path:
        sys.path.insert(0, str(_MODULE_DIR))
    from llm_client import has_gemini_api_key
    from quiz_grader import build_quiz_attempt, save_attempt_local
    from quiz_runner import (
        DEFAULT_QUESTION_SECONDS,
        advance_question,
        complete_quiz_session,
        create_quiz_session,
        get_current_question,
        get_remaining_seconds,
        handle_question_timeout,
        select_answer,
    )
    from quiz_setup_client import request_quiz_generation, validate_quiz_setup
else:
    from .llm_client import has_gemini_api_key
    from .quiz_grader import build_quiz_attempt, save_attempt_local
    from .quiz_runner import (
        DEFAULT_QUESTION_SECONDS,
        advance_question,
        complete_quiz_session,
        create_quiz_session,
        get_current_question,
        get_remaining_seconds,
        handle_question_timeout,
        select_answer,
    )
    from .quiz_setup_client import request_quiz_generation, validate_quiz_setup


_STATE_PREFIX = "m3_quiz_"


def _init_quiz_state() -> None:
    defaults: dict[str, Any] = {
        f"{_STATE_PREFIX}stage": "setup",  # setup | active | completed
        f"{_STATE_PREFIX}note_id": None,
        f"{_STATE_PREFIX}config": None,
        f"{_STATE_PREFIX}session": None,
        f"{_STATE_PREFIX}private_quiz": None,
        f"{_STATE_PREFIX}attempt": None,
        f"{_STATE_PREFIX}is_loading": False,
        f"{_STATE_PREFIX}pending_request": None,
        f"{_STATE_PREFIX}error": None,
        f"{_STATE_PREFIX}warning": None,
    }
    for key, val in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = val


def _reset_quiz_state(note_id: str | None = None) -> None:
    st.session_state[f"{_STATE_PREFIX}stage"] = "setup"
    st.session_state[f"{_STATE_PREFIX}note_id"] = note_id
    st.session_state[f"{_STATE_PREFIX}config"] = None
    st.session_state[f"{_STATE_PREFIX}session"] = None
    st.session_state[f"{_STATE_PREFIX}private_quiz"] = None
    st.session_state[f"{_STATE_PREFIX}attempt"] = None
    st.session_state[f"{_STATE_PREFIX}is_loading"] = False
    st.session_state[f"{_STATE_PREFIX}pending_request"] = None
    st.session_state[f"{_STATE_PREFIX}error"] = None
    st.session_state[f"{_STATE_PREFIX}warning"] = None


def _format_mm_ss(seconds_left: int) -> str:
    clamped = max(0, int(seconds_left))
    minutes, seconds = divmod(clamped, 60)
    return f"{minutes:02d}:{seconds:02d}"


def _grade_answers(
    note: dict[str, Any],
    session: dict[str, Any],
    user_answers: dict[str, str],
    api_base_url: str | None,
) -> dict[str, Any]:
    """Grade the completed quiz via FastAPI (using private server store) or local fallback."""
    private_quiz = st.session_state.get(f"{_STATE_PREFIX}private_quiz")
    if api_base_url:
        endpoint = f"{api_base_url.rstrip('/')}/api/quiz/grade"
        try:
            resp = requests.post(
                endpoint,
                json={
                    "note": note,
                    "quiz_id": session["quiz_id"],
                    "quiz": private_quiz,
                    "userAnswers": user_answers,
                },
                timeout=15,
            )
            if resp.status_code == 200:
                return resp.json()
        except requests.RequestException:
            pass

    if private_quiz is None:
        raise RuntimeError("Grading data unavailable because the backend could not be reached.")

    return build_quiz_attempt(
        note=note,
        config=private_quiz["settings"],
        questions=private_quiz["questions"],
        user_answers=user_answers,
    )


def _finish_quiz(
    note: dict[str, Any],
    on_complete: Callable[[dict[str, Any]], None] | None,
    api_base_url: str | None,
) -> None:
    session = st.session_state[f"{_STATE_PREFIX}session"]
    if session is None:
        return

    attempt = complete_quiz_session(
        session,
        lambda answers: _grade_answers(note, session, answers, api_base_url),
    )
    st.session_state[f"{_STATE_PREFIX}attempt"] = attempt
    st.session_state[f"{_STATE_PREFIX}stage"] = "completed"

    if on_complete is not None:
        on_complete(attempt)
    else:
        demo_store = Path(tempfile.gettempdir()) / "studybuddy_demo_attempts.json"
        save_attempt_local(attempt, demo_store)


def render_quiz_screen(
    selected_note: dict[str, Any] | None = None,
    on_complete: Callable[[dict[str, Any]], None] | None = None,
    api_base_url: str | None = None,
) -> dict[str, Any] | None:
    """Render Screen 3 (Quiz Setup + Active Quiz Execution) for the selected Note."""
    _init_quiz_state()

    note_id = str(selected_note.get("id", "")) if isinstance(selected_note, dict) else None
    if st.session_state[f"{_STATE_PREFIX}note_id"] != note_id:
        _reset_quiz_state(note_id)

    st.header("Quiz Setup & Quiz")

    stage = st.session_state[f"{_STATE_PREFIX}stage"]

    if stage == "setup":
        _render_setup_view(selected_note, api_base_url)
        return None

    if stage == "active" and selected_note is not None:
        _render_active_quiz_view(selected_note, on_complete, api_base_url)
        return None

    # Handoff confirmation when running standalone without Member 4's Results screen wired.
    attempt = st.session_state[f"{_STATE_PREFIX}attempt"]
    if attempt:
        st.success(
            "Quiz submitted! Attempt saved and ready for Member 4's Results screen."
        )
        st.info(
            f"Completed {attempt['totalQuestions']} questions for **{attempt['noteTitle']}**."
        )
        if st.button("Back to Quiz Setup", type="primary"):
            _reset_quiz_state(note_id)
            st.rerun()
    return attempt


def _render_selected_note_card(note: dict[str, Any] | None) -> None:
    if not isinstance(note, dict) or not str(note.get("id") or "").strip():
        st.warning(
            "No study note is selected. Return to **Notes Library** and click **Take Quiz** on a note."
        )
        return

    title = str(note.get("title") or "Untitled Note")
    subject = str(note.get("subject") or "General")
    with st.container(border=True):
        st.markdown(f"**Selected Study Note:** {title}")
        st.caption(f"Subject: `{subject}`")


def _render_setup_view(note: dict[str, Any] | None, api_base_url: str | None) -> None:
    _render_selected_note_card(note)

    if st.session_state[f"{_STATE_PREFIX}error"]:
        st.error(st.session_state[f"{_STATE_PREFIX}error"])

    is_loading = bool(st.session_state[f"{_STATE_PREFIX}is_loading"])

    with st.expander("AI Settings (Gemini API Key — Optional)", expanded=not has_gemini_api_key()):
        if has_gemini_api_key():
            st.info(
                "A Gemini API key is configured in the environment. "
                "Leave blank to use it, or enter your own key below."
            )
        else:
            st.info(
                "No Gemini API key found in environment. Paste your Gemini API key below, "
                "or enable Offline Demo Mode."
            )

        api_key_input = st.text_input(
            "Gemini API Key (optional)",
            type="password",
            placeholder="AIza...",
            disabled=is_loading,
            key=f"{_STATE_PREFIX}api_key_input",
        )
        allow_offline = st.checkbox(
            "Use Offline Demo Mode if no Gemini API key is provided",
            value=not has_gemini_api_key(api_key_input),
            disabled=is_loading,
            key=f"{_STATE_PREFIX}offline_toggle",
        )

    col1, col2 = st.columns(2)
    with col1:
        question_count = st.slider(
            "Number of Questions",
            min_value=5,
            max_value=10,
            value=5,
            disabled=is_loading,
        )
        difficulty_label = st.selectbox(
            "Difficulty",
            options=["Easy", "Medium", "Hard"],
            index=1,
            disabled=is_loading,
        )
    with col2:
        type_label = st.selectbox(
            "Question Type",
            options=["MCQ", "True/False"],
            index=0,
            disabled=is_loading,
        )
        seconds_per_question = st.number_input(
            "Seconds per Question",
            min_value=10,
            max_value=120,
            value=DEFAULT_QUESTION_SECONDS,
            disabled=is_loading,
        )

    difficulty_value = difficulty_label.lower()
    question_type_value = "mcq" if type_label == "MCQ" else "true_false"

    start_clicked = st.button(
        "Generating Quiz..." if is_loading else "Start Quiz",
        type="primary",
        use_container_width=True,
        disabled=is_loading,
    )

    if start_clicked and not is_loading:
        config, setup_error = validate_quiz_setup(
            selected_note=note,
            number_of_questions=int(question_count),
            difficulty=difficulty_value,
            question_type=question_type_value,
            seconds_per_question=int(seconds_per_question),
        )
        if setup_error or config is None:
            st.session_state[f"{_STATE_PREFIX}error"] = setup_error
            st.rerun()
            return

        st.session_state[f"{_STATE_PREFIX}error"] = None
        st.session_state[f"{_STATE_PREFIX}pending_request"] = {
            "config": config,
            "api_key": api_key_input,
            "allow_offline": allow_offline,
        }
        st.session_state[f"{_STATE_PREFIX}is_loading"] = True
        st.rerun()
        return

    if is_loading and note is not None:
        pending = st.session_state[f"{_STATE_PREFIX}pending_request"] or {}
        config = pending["config"]
        with st.spinner("Generating and validating quiz questions..."):
            result = request_quiz_generation(
                selected_note=note,
                config=config,
                api_key=pending.get("api_key", ""),
                allow_offline_fallback=bool(pending.get("allow_offline", False)),
                api_base_url=api_base_url,
            )

        st.session_state[f"{_STATE_PREFIX}is_loading"] = False
        st.session_state[f"{_STATE_PREFIX}pending_request"] = None

        if not result.get("ok"):
            st.session_state[f"{_STATE_PREFIX}error"] = result.get(
                "error", "Quiz generation failed. Please try again."
            )
            st.rerun()
            return

        try:
            session = create_quiz_session(
                result["quiz"],
                seconds_per_question=int(config["secondsPerQuestion"]),
            )
        except ValueError as exc:
            st.session_state[f"{_STATE_PREFIX}error"] = str(exc)
            st.rerun()
            return

        st.session_state[f"{_STATE_PREFIX}error"] = None
        st.session_state[f"{_STATE_PREFIX}warning"] = result.get("warning")
        st.session_state[f"{_STATE_PREFIX}config"] = config
        st.session_state[f"{_STATE_PREFIX}private_quiz"] = result.get("private_quiz")
        st.session_state[f"{_STATE_PREFIX}session"] = session
        st.session_state[f"{_STATE_PREFIX}stage"] = "active"
        st.rerun()


def _render_question_timer(
    note: dict[str, Any],
    session: dict[str, Any],
    on_complete: Callable[[dict[str, Any]], None] | None,
    api_base_url: str | None,
) -> int:
    remaining = get_remaining_seconds(session)
    if remaining <= 0:
        outcome = handle_question_timeout(session)
        if outcome["action"] == "finish":
            _finish_quiz(note, on_complete, api_base_url)
        try:
            st.rerun(scope="app")
        except TypeError:
            st.rerun()
        return 0

    st.metric(
        label="Question Timer",
        value=_format_mm_ss(remaining),
        delta="Hurry!" if remaining <= 10 else None,
        delta_color="inverse" if remaining <= 10 else "off",
    )
    return remaining


def _render_active_quiz_view(
    note: dict[str, Any],
    on_complete: Callable[[dict[str, Any]], None] | None,
    api_base_url: str | None,
) -> None:
    """Display one question at a time with a 30s per-question timer and no answer leakage."""
    session = st.session_state.get(f"{_STATE_PREFIX}session")
    if not session or not session.get("questions"):
        st.error("Quiz contains no questions. Returning to Quiz Setup.")
        _reset_quiz_state(str(note.get("id", "")))
        return

    if session.get("is_finished"):
        _finish_quiz(note, on_complete, api_base_url)
        st.rerun()
        return

    if st.session_state[f"{_STATE_PREFIX}warning"]:
        st.warning(st.session_state[f"{_STATE_PREFIX}warning"])

    if st.session_state[f"{_STATE_PREFIX}error"]:
        st.error(st.session_state[f"{_STATE_PREFIX}error"])

    total = len(session["questions"])
    idx = session["current_index"]
    question = get_current_question(session)
    q_id = question["question_id"]

    if hasattr(st, "fragment"):
        @st.fragment(run_every=1)
        def _live_timer() -> None:
            _render_question_timer(note, session, on_complete, api_base_url)

        _live_timer()
    else:
        _render_question_timer(note, session, on_complete, api_base_url)

    st.progress((idx + 1) / total, text=f"Question {idx + 1} of {total}")
    st.markdown(f"**Topic:** `{question['topic']}` · **Type:** `{question['question_type']}`")
    st.subheader(question["question"])

    options = question["options"]
    saved_choice = session["answers"].get(q_id) or ""
    default_index = options.index(saved_choice) if saved_choice in options else None

    selected = st.radio(
        "Select your answer:",
        options=options,
        index=default_index,
        key=f"{_STATE_PREFIX}radio_{session['quiz_id']}_{idx}_{q_id}",
    )
    if selected is not None:
        select_answer(session, q_id, selected)

    is_final = idx >= total - 1
    button_label = "Submit Quiz" if is_final else "Next Question"

    if st.button(
        button_label,
        type="primary",
        use_container_width=True,
        disabled=bool(session.get("is_finished") or session.get("is_submitting")),
        key=f"{_STATE_PREFIX}nav_{session['quiz_id']}_{idx}",
    ):
        outcome = advance_question(session, expected_index=idx)
        if outcome["action"] == "finish":
            try:
                _finish_quiz(note, on_complete, api_base_url)
            except RuntimeError as exc:
                st.session_state[f"{_STATE_PREFIX}error"] = str(exc)
        st.rerun()


def _load_sample_notes_for_standalone() -> list[dict[str, Any]]:
    data_dir = Path(__file__).resolve().parent.parent / "data" / "P3_StudyBuddy_Data"
    files = [
        ("note-1", "Computer Networks - Transport & IP", "Computer Networks", "notes_computer_networks.md"),
        ("note-2", "DBMS - Normalization & Transactions", "DBMS", "notes_dbms.md"),
        ("note-3", "Operating Systems - Scheduling & Deadlocks", "Operating Systems", "notes_operating_systems.md"),
    ]
    notes: list[dict[str, Any]] = []
    for note_id, title, subject, filename in files:
        file_path = data_dir / filename
        if file_path.exists():
            notes.append(
                {
                    "id": note_id,
                    "title": title,
                    "subject": subject,
                    "content": file_path.read_text(encoding="utf-8"),
                    "sourceType": "file",
                    "createdAt": "2026-12-04T10:00:00.000Z",
                }
            )
    return notes


def main() -> None:
    """Standalone entrypoint for previewing Screen 3 before Member 1 & app/ wiring."""
    st.set_page_config(page_title="StudyBuddy — Quiz Setup & Quiz", layout="centered")
    with st.sidebar:
        st.subheader("Standalone Preview")
        notes = _load_sample_notes_for_standalone()
        choices = ["-- No note selected --"] + [n["title"] for n in notes]
        selected_title = st.selectbox(
            "Active Note (from Notes Library)",
            choices,
            index=1 if notes else 0,
        )
        selected_note = next((n for n in notes if n["title"] == selected_title), None)

        use_api = st.checkbox("Use FastAPI Backend", value=True)
        api_url = (
            st.text_input("FastAPI URL", value="http://127.0.0.1:8000")
            if use_api
            else None
        )

    render_quiz_screen(selected_note=selected_note, api_base_url=api_url)


if __name__ == "__main__":
    main()
