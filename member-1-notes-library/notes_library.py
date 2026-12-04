"""Streamlit frontend for Screen 1: StudyBuddy Notes Library (Member 1)."""

from __future__ import annotations

import html
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

import streamlit as st

_MODULE_DIR = Path(__file__).resolve().parent
if str(_MODULE_DIR) not in sys.path:
    sys.path.insert(0, str(_MODULE_DIR))

import database as db  # noqa: E402


def _format_created_at(iso_timestamp: str) -> str:
    """Format an ISO-8601 UTC timestamp into a clean human-readable date string."""
    if not iso_timestamp:
        return "Unknown date"
    try:
        normalized = iso_timestamp.replace("Z", "+00:00")
        dt = datetime.fromisoformat(normalized)
        return dt.strftime("%b %d, %Y · %H:%M UTC")
    except ValueError:
        return iso_timestamp


def _derive_title_from_filename(filename: str) -> str:
    """Turn a filename like ``notes_computer_networks.md`` into a readable title."""
    stem = Path(filename).stem
    return stem.replace("_", " ").replace("-", " ").strip().title()


def _inject_styles() -> None:
    """Apply clean, modern educational dashboard styling."""
    st.markdown(
        """
        <style>
        .sb-hero {
            background: linear-gradient(135deg, #1e3a8a 0%, #2563eb 55%, #0ea5e9 100%);
            padding: 1.5rem 1.75rem;
            border-radius: 14px;
            color: #ffffff;
            margin-bottom: 1.25rem;
            box-shadow: 0 8px 24px rgba(37, 99, 235, 0.16);
        }
        .sb-hero-title {
            font-size: 2rem;
            font-weight: 800;
            letter-spacing: -0.02em;
            margin: 0;
            line-height: 1.15;
        }
        .sb-hero-subtitle {
            font-size: 0.98rem;
            opacity: 0.92;
            margin-top: 0.35rem;
            margin-bottom: 0;
        }
        .sb-metric-card {
            background: #f8fafc;
            border: 1px solid #e2e8f0;
            border-radius: 12px;
            padding: 1rem 1.25rem;
            margin-bottom: 0.5rem;
        }
        .sb-metric-label {
            font-size: 0.8rem;
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 0.05em;
            color: #64748b;
            margin-bottom: 0.25rem;
        }
        .sb-metric-value {
            font-size: 1.75rem;
            font-weight: 700;
            color: #0f172a;
            line-height: 1.1;
        }
        .sb-note-header {
            display: flex;
            flex-wrap: wrap;
            align-items: center;
            justify-content: space-between;
            gap: 0.5rem;
            margin-bottom: 0.35rem;
        }
        .sb-note-title {
            font-size: 1.12rem;
            font-weight: 700;
            color: #0f172a;
            margin: 0;
        }
        .sb-badge {
            display: inline-block;
            padding: 0.2rem 0.65rem;
            border-radius: 999px;
            font-size: 0.78rem;
            font-weight: 600;
            background: #dbeafe;
            color: #1d4ed8;
            margin-right: 0.4rem;
        }
        .sb-badge-source {
            background: #f1f5f9;
            color: #475569;
        }
        .sb-note-meta {
            font-size: 0.85rem;
            color: #64748b;
            margin-bottom: 0.5rem;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def _render_profile_bar(db_path: str | Path | None) -> None:
    """Render student profile greeting and inline name update control."""
    profile = db.get_profile(db_path=db_path)
    with st.expander(f"Student Profile: {profile['name']}", expanded=False):
        with st.form("sb_profile_form", clear_on_submit=False):
            col_input, col_btn = st.columns([3, 1])
            with col_input:
                new_name = st.text_input(
                    "Student Name",
                    value=profile["name"],
                    placeholder="Enter your name",
                    label_visibility="collapsed",
                )
            with col_btn:
                submitted = st.form_submit_button("Save Name", use_container_width=True)
            if submitted:
                try:
                    db.save_profile(new_name, db_path=db_path)
                    st.success(f"Profile updated to {new_name.strip()}.")
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))


def _render_add_notes_section(db_path: str | Path | None) -> None:
    """Render the Upload File and Paste Text tabs for adding persisted notes."""
    upload_tab, paste_tab = st.tabs(["Upload File", "Paste Text"])

    with upload_tab:
        uploaded_file = st.file_uploader(
            "Upload a study note (.md or .txt)",
            type=["md", "txt"],
            key="sb_note_file_uploader",
        )
        default_title = (
            _derive_title_from_filename(uploaded_file.name) if uploaded_file else ""
        )
        with st.form("sb_upload_note_form", clear_on_submit=True):
            col_title, col_subject = st.columns(2)
            with col_title:
                file_title = st.text_input(
                    "Note Title",
                    value=default_title,
                    placeholder="e.g., Computer Networks - Transport & IP",
                )
            with col_subject:
                file_subject = st.text_input(
                    "Subject",
                    placeholder="e.g., Computer Networks",
                )
            save_file_clicked = st.form_submit_button(
                "Save Uploaded Note", type="primary"
            )

            if save_file_clicked:
                if uploaded_file is None:
                    st.error("Please select a .md or .txt file to upload.")
                else:
                    try:
                        raw_bytes = uploaded_file.getvalue()
                        content = raw_bytes.decode("utf-8")
                    except UnicodeDecodeError:
                        content = raw_bytes.decode("latin-1")

                    resolved_title = file_title.strip() or _derive_title_from_filename(
                        uploaded_file.name
                    )
                    try:
                        created = db.add_note(
                            title=resolved_title,
                            subject=file_subject,
                            content=content,
                            source_type="file",
                            db_path=db_path,
                        )
                        st.success(f"Saved '{created['title']}' to your Notes Library.")
                        st.rerun()
                    except ValueError as exc:
                        st.error(str(exc))

    with paste_tab:
        with st.form("sb_paste_note_form", clear_on_submit=True):
            col_title, col_subject = st.columns(2)
            with col_title:
                text_title = st.text_input(
                    "Note Title",
                    placeholder="e.g., Operating Systems - Deadlocks",
                    key="sb_paste_title",
                )
            with col_subject:
                text_subject = st.text_input(
                    "Subject",
                    placeholder="e.g., Operating Systems",
                    key="sb_paste_subject",
                )
            text_content = st.text_area(
                "Note Content",
                height=180,
                placeholder="Paste your lecture notes or markdown summary here...",
                key="sb_paste_content",
            )
            save_text_clicked = st.form_submit_button(
                "Save Pasted Note", type="primary"
            )

            if save_text_clicked:
                try:
                    created = db.add_note(
                        title=text_title,
                        subject=text_subject,
                        content=text_content,
                        source_type="text",
                        db_path=db_path,
                    )
                    st.success(f"Saved '{created['title']}' to your Notes Library.")
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))


def _handle_study_action(
    note: dict[str, Any], on_study: Callable[[dict[str, Any]], None] | None
) -> None:
    """Trigger navigation or callback for studying a selected note."""
    st.session_state["selected_note_id"] = note["id"]
    st.session_state["selected_note"] = note
    st.session_state["active_screen"] = "study"
    if on_study is not None:
        on_study(note)
    else:
        st.session_state["sb_navigation_notice"] = (
            f"Selected '{note['title']}' for Study View (Member 2 screen)."
        )
        st.rerun()


def _handle_quiz_action(
    note: dict[str, Any], on_take_quiz: Callable[[dict[str, Any]], None] | None
) -> None:
    """Trigger navigation or callback for taking a quiz on a selected note."""
    st.session_state["selected_note_id"] = note["id"]
    st.session_state["selected_note"] = note
    st.session_state["active_screen"] = "quiz"
    if on_take_quiz is not None:
        on_take_quiz(note)
    else:
        st.session_state["sb_navigation_notice"] = (
            f"Selected '{note['title']}' for Quiz Setup (Member 3 screen)."
        )
        st.rerun()


def _render_saved_notes(
    notes: list[dict[str, Any]],
    subjects: list[str],
    db_path: str | Path | None,
    on_study: Callable[[dict[str, Any]], None] | None,
    on_take_quiz: Callable[[dict[str, Any]], None] | None,
) -> None:
    """Render the Saved Notes section with filtering, metadata, and per-note actions."""
    header_col, restore_col = st.columns([4, 1])
    with header_col:
        st.subheader("Saved Notes")
    with restore_col:
        existing_ids = {note["id"] for note in notes}
        missing_samples = any(
            spec["id"] not in existing_ids for spec in db.SAMPLE_NOTES_SPEC
        )
        if missing_samples and st.button(
            "Restore Samples",
            key="sb_restore_samples_btn",
            use_container_width=True,
        ):
            restored_count = db.restore_sample_notes(db_path=db_path)
            st.success(f"Restored {restored_count} sample note(s).")
            st.rerun()

    if not notes:
        st.info(
            "No notes saved yet. Upload a `.md`/`.txt` file, paste text above, "
            "or restore the sample notes."
        )
        return

    filter_col, search_col = st.columns([1, 2])
    with filter_col:
        selected_subject = st.selectbox(
            "Filter by Subject",
            options=["All Subjects", *subjects],
            key="sb_subject_filter",
        )
    with search_col:
        search_query = st.text_input(
            "Search notes",
            placeholder="Search by title, subject, or content...",
            key="sb_search_query",
        ).strip().lower()

    filtered_notes = [
        note
        for note in notes
        if (selected_subject == "All Subjects" or note["subject"] == selected_subject)
        and (
            not search_query
            or search_query in note["title"].lower()
            or search_query in note["subject"].lower()
            or search_query in note["content"].lower()
        )
    ]

    if not filtered_notes:
        st.warning("No saved notes match your current filter.")
        return

    for note in filtered_notes:
        safe_title = html.escape(note["title"])
        safe_subject = html.escape(note["subject"])
        source_label = "File" if note["sourceType"] == "file" else "Pasted Text"
        formatted_date = _format_created_at(note["createdAt"])

        with st.container(border=True):
            st.markdown(
                f"""
                <div class="sb-note-header">
                    <p class="sb-note-title">{safe_title}</p>
                    <div>
                        <span class="sb-badge">{safe_subject}</span>
                        <span class="sb-badge sb-badge-source">{source_label}</span>
                    </div>
                </div>
                <div class="sb-note-meta">Created: {html.escape(formatted_date)}</div>
                """,
                unsafe_allow_html=True,
            )

            with st.expander("Preview Note Content", expanded=False):
                st.markdown(note["content"])

            btn_study, btn_quiz, btn_delete = st.columns(3)
            with btn_study:
                if st.button(
                    "Study",
                    key=f"sb_study_{note['id']}",
                    use_container_width=True,
                    type="primary",
                ):
                    _handle_study_action(note, on_study)
            with btn_quiz:
                if st.button(
                    "Take Quiz",
                    key=f"sb_quiz_{note['id']}",
                    use_container_width=True,
                ):
                    _handle_quiz_action(note, on_take_quiz)
            with btn_delete:
                if st.button(
                    "Delete",
                    key=f"sb_delete_{note['id']}",
                    use_container_width=True,
                ):
                    db.delete_note(note["id"], db_path=db_path)
                    st.rerun()


def render_notes_library(
    db_path: str | Path | None = None,
    on_study: Callable[[dict[str, Any]], None] | None = None,
    on_take_quiz: Callable[[dict[str, Any]], None] | None = None,
) -> None:
    """Render Screen 1 (Notes Library) inside the current Streamlit app.

    Parameters
    ----------
    db_path:
        Optional path to the SQLite database file. Defaults to
        ``member-1-notes-library/studybuddy.db``.
    on_study:
        Optional callback invoked with the selected ``Note`` dict when the user
        clicks **Study**.
    on_take_quiz:
        Optional callback invoked with the selected ``Note`` dict when the user
        clicks **Take Quiz**.
    """
    db.init_db(db_path=db_path)
    _inject_styles()

    profile = db.get_profile(db_path=db_path)
    st.markdown(
        f"""
        <div class="sb-hero">
            <h1 class="sb-hero-title">StudyBuddy</h1>
            <p class="sb-hero-subtitle">
                AI Revision &amp; Quiz Coach &middot; Welcome back, {html.escape(profile['name'])}
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.header("Notes Library")
    _render_profile_bar(db_path=db_path)

    notice = st.session_state.pop("sb_navigation_notice", None)
    if notice:
        st.info(notice)

    notes = db.get_all_notes(db_path=db_path)
    summary = db.get_notes_summary(db_path=db_path)

    col_notes, col_subjects = st.columns(2)
    with col_notes:
        st.markdown(
            f"""
            <div class="sb-metric-card">
                <div class="sb-metric-label">Total Notes</div>
                <div class="sb-metric-value">{summary['total_notes']}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with col_subjects:
        st.markdown(
            f"""
            <div class="sb-metric-card">
                <div class="sb-metric-label">Total Subjects</div>
                <div class="sb-metric-value">{summary['total_subjects']}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    _render_add_notes_section(db_path=db_path)
    st.divider()
    _render_saved_notes(
        notes=notes,
        subjects=summary["subjects"],
        db_path=db_path,
        on_study=on_study,
        on_take_quiz=on_take_quiz,
    )
