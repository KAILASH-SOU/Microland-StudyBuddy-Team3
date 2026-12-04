"""Unified Streamlit entrypoint connecting all 5 StudyBuddy modules."""

from __future__ import annotations

import os
from pathlib import Path
import sys
from typing import Any

import pandas as pd
import requests
import streamlit as st

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from app.module_loader import (  # noqa: E402
    load_member1_db,
    load_member1_ui,
    load_member2_study_service,
    load_member2_ui,
    load_member3_ui,
    load_member4_ui,
    load_member5_service,
    load_member5_ui,
)
from app.profile_helpers import (  # noqa: E402
    add_multiple_notes,
    get_extended_profile,
    save_extended_profile,
)


PAGES = [
    "1. Notes Library",
    "2. Study View",
    "3. Quiz Setup & Quiz",
    "4. Results",
    "5. Progress Dashboard",
]

DEFAULT_BACKEND_URL = os.environ.get("STUDYBUDDY_BACKEND_URL", "http://127.0.0.1:8000").rstrip("/")


def _init_app_state() -> None:
    defaults: dict[str, Any] = {
        "sb_active_page": PAGES[0],
        "sb_nav_radio": PAGES[0],
        "sb_pending_page": None,
        "sb_pending_quiz_sync": None,
        "sb_selected_note": None,
        "sb_latest_attempt": None,
        "sb_backend_url": DEFAULT_BACKEND_URL,
        "sb_llm_provider": "auto",
        "sb_llm_model": "",
        "sb_llm_base_url": "",
        "sb_llm_api_key": "",
        "sb_discovered_models": [],
        "sb_backend_sync_warning": None,
        "sb_local_sv_material": None,
        "sb_local_sv_deck": None,
        "sb_local_sv_note_id": None,
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def _apply_pending_widget_updates() -> None:
    """Apply deferred widget state updates BEFORE any Streamlit widgets are instantiated."""
    pending_page = st.session_state.get("sb_pending_page")
    if pending_page in PAGES:
        st.session_state["sb_active_page"] = pending_page
        st.session_state["sb_nav_radio"] = pending_page
        st.session_state["sb_pending_page"] = None

    pending_quiz = st.session_state.get("sb_pending_quiz_sync")
    if isinstance(pending_quiz, dict):
        st.session_state["m3_quiz_provider_input"] = pending_quiz.get("provider", "auto")
        st.session_state["m3_quiz_model_input"] = pending_quiz.get("model", "")
        st.session_state["m3_quiz_api_key_input"] = pending_quiz.get("api_key", "")
        if pending_quiz.get("provider") == "custom":
            st.session_state["m3_quiz_base_url_input"] = pending_quiz.get("base_url", "")
        st.session_state["sb_pending_quiz_sync"] = None


def _any_llm_key_present() -> bool:
    for name in ("LLM_API_KEY", "GROQ_API_KEY", "OPENAI_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY"):
        if (os.getenv(name) or "").strip():
            return True
    return False


def _check_backend_status(backend_url: str) -> tuple[bool, bool]:
    """Return (backend_online, backend_llm_configured)."""
    try:
        resp = requests.get(f"{backend_url.rstrip('/')}/api/app/health", timeout=1.5)
        if resp.status_code != 200:
            return False, False
        data = resp.json()
        return True, bool(data.get("llmConfigured", False))
    except (requests.RequestException, ValueError):
        return False, False


def _sync_llm_settings(
    provider: str,
    api_key: str,
    model: str,
    base_url: str,
    backend_url: str,
    backend_online: bool,
    sync_quiz_widgets: bool = False,
) -> None:
    """Apply user-entered AI provider, model, base URL, and API key to Streamlit + FastAPI."""
    clean_provider = (provider or "auto").strip().lower()
    clean_key = (api_key or "").strip()
    clean_model = (model or "").strip()
    clean_base_url = (base_url or "").strip()

    st.session_state["sb_llm_provider"] = clean_provider
    st.session_state["sb_llm_api_key"] = clean_key
    st.session_state["sb_llm_model"] = clean_model
    st.session_state["sb_llm_base_url"] = clean_base_url

    os.environ["LLM_PROVIDER"] = "" if clean_provider == "auto" else clean_provider
    os.environ["LLM_MODEL"] = clean_model
    os.environ["LLM_BASE_URL"] = clean_base_url

    if clean_key:
        os.environ["LLM_API_KEY"] = clean_key
    else:
        os.environ.pop("LLM_API_KEY", None)

    if sync_quiz_widgets:
        st.session_state["sb_pending_quiz_sync"] = {
            "provider": clean_provider,
            "model": clean_model,
            "api_key": clean_key,
            "base_url": clean_base_url,
        }

    st.session_state["sb_backend_sync_warning"] = None
    if backend_online:
        try:
            resp = requests.post(
                f"{backend_url.rstrip('/')}/api/app/llm-config",
                json={
                    "provider": clean_provider,
                    "apiKey": clean_key,
                    "model": clean_model,
                    "baseUrl": clean_base_url,
                },
                timeout=3,
            )
            if resp.status_code == 404:
                st.session_state["sb_backend_sync_warning"] = (
                    "Your FastAPI server is running an older version without /api/app/llm-config. "
                    "Restart `uvicorn app.backend:app --reload --port 8000`."
                )
        except requests.RequestException:
            st.session_state["sb_backend_sync_warning"] = (
                "Could not sync AI settings to FastAPI backend. Check if uvicorn is running."
            )


def _fetch_live_models(
    provider: str,
    api_key: str,
    base_url: str,
    backend_url: str,
    backend_online: bool,
) -> list[str]:
    """Discover chat models available for the user's API key."""
    if backend_online:
        try:
            resp = requests.post(
                f"{backend_url.rstrip('/')}/api/app/models",
                json={
                    "provider": provider,
                    "apiKey": api_key,
                    "baseUrl": base_url,
                },
                timeout=10,
            )
            if resp.status_code == 200:
                return list(resp.json().get("models") or [])
        except requests.RequestException:
            pass

    from app.module_loader import _load_package  # noqa: E402
    import importlib

    _load_package("member3_quiz_engine", _REPO_ROOT / "member-3-quiz-engine")
    m3_llm = importlib.import_module("member3_quiz_engine.llm_client")
    return m3_llm.list_available_models(
        api_key=api_key.strip() or None,
        provider=None if provider == "auto" else provider,
        base_url=base_url.strip() or None,
    )


def _navigate_to(page_name: str) -> None:
    """Schedule navigation for the next rerun before widgets are created."""
    st.session_state["sb_active_page"] = page_name
    st.session_state["sb_pending_page"] = page_name


def _on_nav_change() -> None:
    st.session_state["sb_active_page"] = st.session_state["sb_nav_radio"]


def _go_to_study(note: dict[str, Any]) -> None:
    st.session_state["sb_selected_note"] = note
    _navigate_to(PAGES[1])
    st.rerun()


def _go_to_quiz(note: dict[str, Any]) -> None:
    st.session_state["sb_selected_note"] = note
    _navigate_to(PAGES[2])
    st.rerun()


def _go_to_results(attempt: dict[str, Any]) -> None:
    st.session_state["sb_latest_attempt"] = attempt
    _navigate_to(PAGES[3])
    st.rerun()


def _render_profile_onboarding_and_batch_notes(m1_db: Any, profile: dict[str, Any]) -> None:
    """Let students create/update their profile (with target no. of notes) and batch-add notes."""
    notes_count = len(m1_db.get_all_notes())
    target_notes = int(profile["target_notes"])

    if not profile["profile_created"]:
        with st.container(border=True):
            st.subheader("Create Your Student Profile")
            st.caption("Set your name and how many study notes you want to prepare.")
            with st.form("sb_onboarding_profile_form"):
                col_name, col_count = st.columns([2, 1])
                with col_name:
                    student_name = st.text_input(
                        "Student Name",
                        value=profile["name"],
                        placeholder="Enter your name",
                    )
                with col_count:
                    note_goal = st.number_input(
                        "No. of Notes (Study Target)",
                        min_value=1,
                        max_value=50,
                        value=target_notes,
                    )
                if st.form_submit_button("Create Profile", type="primary"):
                    try:
                        save_extended_profile(m1_db, student_name, int(note_goal))
                        st.success("Profile created!")
                        st.rerun()
                    except ValueError as exc:
                        st.error(str(exc))
    else:
        ratio = min(1.0, notes_count / max(1, target_notes))
        st.progress(ratio, text=f"Study Notes Progress: {notes_count} / {target_notes} notes")

    with st.expander("Add Multiple Notes at Once (by No. of Notes)", expanded=False):
        num_to_add = int(
            st.number_input(
                "How many notes do you want to add?",
                min_value=1,
                max_value=10,
                value=1,
                key="sb_batch_note_count",
            )
        )
        with st.form("sb_batch_notes_form", clear_on_submit=True):
            entries: list[dict[str, str]] = []
            for idx in range(num_to_add):
                st.markdown(f"**Note {idx + 1}**")
                c1, c2 = st.columns(2)
                with c1:
                    n_title = st.text_input(f"Title {idx + 1}", key=f"sb_batch_title_{idx}")
                with c2:
                    n_subject = st.text_input(f"Subject {idx + 1}", key=f"sb_batch_subj_{idx}")
                n_content = st.text_area(
                    f"Content {idx + 1}",
                    height=110,
                    key=f"sb_batch_content_{idx}",
                )
                entries.append(
                    {"title": n_title, "subject": n_subject, "content": n_content}
                )
            if st.form_submit_button("Save All Notes", type="primary"):
                try:
                    created = add_multiple_notes(m1_db, entries)
                    st.success(f"Added {len(created)} note(s) to your Notes Library!")
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))


def _render_local_study_view(selected_note: dict[str, Any] | None, m1_db: Any) -> None:
    """Fallback Study View runner when FastAPI backend is not running."""
    service_mod, deck_mod = load_member2_study_service()

    st.title("StudyBuddy – Study View")
    st.caption("AI Summary, Key Concepts & Interactive Flashcards (Local Mode)")

    active_note = selected_note
    if active_note is None:
        notes = m1_db.get_all_notes()
        if not notes:
            st.info("Add a note in **Notes Library** first.")
            return
        labels = {f"{n['subject']}: {n['title']}": n for n in notes}
        chosen = st.selectbox("Select a note to study:", list(labels.keys()))
        active_note = labels[chosen]

    note_id = active_note.get("id")
    if st.session_state["sb_local_sv_note_id"] != note_id:
        st.session_state["sb_local_sv_note_id"] = note_id
        cached = service_mod.get_cached_study_material(active_note)
        st.session_state["sb_local_sv_material"] = cached
        cards = (cached or {}).get("flashcards") or []
        st.session_state["sb_local_sv_deck"] = deck_mod.FlashcardDeckState(cards) if cards else None

    st.subheader(active_note.get("title") or "Untitled Note")
    st.markdown(f"**Subject:** `{active_note.get('subject') or 'General'}`")

    if not _any_llm_key_present():
        st.warning(
            "Enter your **AI API Key & Model** (Groq, OpenAI, Gemini, etc.) in the left sidebar "
            "and click **Save AI Settings** to generate AI summaries and flashcards."
        )

    c1, c2, c3 = st.columns([1.2, 1.2, 1])
    with c3:
        force_refresh = st.checkbox("Regenerate", value=False, key="sb_local_sv_refresh")
    with c1:
        gen_sum = st.button("Generate Summary", type="primary", use_container_width=True)
    with c2:
        gen_cards = st.button("Generate Flashcards", type="primary", use_container_width=True)

    if gen_sum:
        with st.spinner("Generating AI summary and key concepts..."):
            try:
                mat = service_mod.generate_summary_and_concepts(active_note, force_refresh=force_refresh)
                st.session_state["sb_local_sv_material"] = mat
                st.success("Summary & key concepts ready.")
            except Exception as exc:
                st.error(str(exc))

    if gen_cards:
        with st.spinner("Generating at least 8 flashcards..."):
            try:
                mat = service_mod.generate_flashcards(active_note, force_refresh=force_refresh)
                st.session_state["sb_local_sv_material"] = mat
                cards = mat.get("flashcards") or []
                st.session_state["sb_local_sv_deck"] = deck_mod.FlashcardDeckState(cards) if cards else None
                st.success("Flashcards ready.")
            except Exception as exc:
                st.error(str(exc))

    mat = st.session_state.get("sb_local_sv_material") or {}
    left_col, right_col = st.columns(2)
    with left_col:
        st.markdown("### AI Summary & Key Concepts")
        if mat.get("summary") and mat.get("keyConcepts"):
            st.info(mat["summary"])
            for concept in mat["keyConcepts"]:
                st.markdown(f"**{concept['term']}** — {concept['description']}")
        else:
            st.caption("Click **Generate Summary** to generate summary and key concepts.")

    with right_col:
        st.markdown("### Interactive Flashcards")
        deck = st.session_state.get("sb_local_sv_deck")
        if deck is None or deck.total == 0:
            st.caption("Click **Generate Flashcards** to generate interactive flashcards.")
        else:
            card = deck.current_card()
            st.markdown(f"**{deck.progress_label()}** · Topic: `{card['topic']}`")
            with st.container(border=True):
                st.markdown("**Question**")
                st.write(card["front"])
                if deck.revealed:
                    st.divider()
                    st.markdown("**Answer**")
                    st.success(card["back"])
            n1, n2, n3, n4 = st.columns(4)
            with n1:
                if st.button("Previous", disabled=deck.index == 0, use_container_width=True):
                    deck.prev_card()
                    st.rerun()
            with n2:
                if st.button("Hide Answer" if deck.revealed else "Reveal Answer", use_container_width=True):
                    deck.toggle_reveal()
                    st.rerun()
            with n3:
                if st.button("Next", disabled=deck.index >= deck.total - 1, use_container_width=True):
                    deck.next_card()
                    st.rerun()
            with n4:
                if st.button("Shuffle", use_container_width=True):
                    deck.shuffle()
                    st.rerun()


def _render_progress_screen(backend_url: str, backend_online: bool) -> None:
    """Render Member 5's Progress Dashboard components inside the unified app."""
    progress_api_mod, page_mod = load_member5_ui()
    service_mod, _ = load_member5_service()

    st.title("Progress Dashboard")
    st.caption(
        "Track quiz score trends across subjects and identify topics that need more practice."
    )

    if backend_online:
        try:
            progress_data = progress_api_mod.fetch_progress(api_base_url=backend_url)
        except progress_api_mod.ProgressAPIError as exc:
            st.error(str(exc))
            return
    else:
        attempts_list = service_mod.read_attempts_from_disk()
        progress_data = service_mod.build_progress_summary(attempts_list).model_dump()

    attempts = progress_data.get("attempts", [])
    total_attempts = int(progress_data.get("total_attempts", len(attempts)))
    overall_avg_pct = float(progress_data.get("overall_avg_pct", 0.0))
    topic_stats = progress_data.get("topic_stats", [])

    if total_attempts == 0:
        st.info(
            "No quizzes have been taken yet. Take a quiz from **Notes Library**, "
            "or load sample attempts below to preview trends and weak topics."
        )
        if st.button("Load Sample Attempts", type="primary"):
            if backend_online:
                progress_api_mod.seed_sample_attempts(api_base_url=backend_url)
            else:
                service_mod.seed_demo_attempts()
            st.rerun()
        return

    weakest_name, weakest_delta = progress_api_mod.get_weakest_topic(topic_stats)
    weakest_is_weak = bool(weakest_delta and "Needs Work" in weakest_delta)

    kpi_col1, kpi_col2, kpi_col3 = st.columns(3)
    with kpi_col1:
        st.metric("Total Attempts", total_attempts)
    with kpi_col2:
        st.metric("Average Score (%)", f"{overall_avg_pct:.1f}%")
    with kpi_col3:
        st.metric(
            "Weakest Topic",
            weakest_name,
            delta=weakest_delta,
            delta_color="inverse" if weakest_is_weak else "normal",
        )

    st.divider()
    chart_col, topics_col = st.columns([1.3, 1.0], gap="large")
    with chart_col:
        st.subheader("Score Trend Over Time")
        page_mod.render_score_trend_chart(attempts)
    with topics_col:
        st.subheader("Weak Topics & Topic Mastery")
        st.caption("Sorted lowest-to-highest accuracy. Topics below 60% are flagged as Needs Work.")
        page_mod.render_topic_mastery(topic_stats)

    st.divider()
    st.subheader("Attempt History")
    subjects = progress_api_mod.extract_subjects(attempts)
    subject_filter = st.selectbox(
        "Filter by Subject",
        options=["All Subjects", *subjects],
        index=0,
    )
    history_rows = progress_api_mod.build_history_rows(attempts, subject_filter=subject_filter)
    if not history_rows:
        st.info(f"No quiz attempts found for subject: {subject_filter}.")
    else:
        st.dataframe(pd.DataFrame(history_rows), use_container_width=True, hide_index=True)


def main() -> None:
    st.set_page_config(
        page_title="StudyBuddy — AI Revision & Quiz Coach",
        page_icon="📚",
        layout="wide",
    )
    _init_app_state()
    _apply_pending_widget_updates()

    m1_db = load_member1_db()
    profile = get_extended_profile(m1_db)

    backend_url = st.session_state["sb_backend_url"]
    backend_online, backend_has_key = _check_backend_status(backend_url)

    # Sync backend AI config only when needed (e.g. if backend restarted).
    if st.session_state["sb_llm_api_key"] and backend_online and not backend_has_key:
        _sync_llm_settings(
            st.session_state["sb_llm_provider"],
            st.session_state["sb_llm_api_key"],
            st.session_state["sb_llm_model"],
            st.session_state["sb_llm_base_url"],
            backend_url,
            backend_online,
        )

    with st.sidebar:
        st.title("📚 StudyBuddy")
        st.caption(
            f"Student: **{profile['name']}** · Target: **{profile['target_notes']} notes**"
        )

        st.radio(
            "Navigate",
            options=PAGES,
            key="sb_nav_radio",
            on_change=_on_nav_change,
        )

        active_note = st.session_state.get("sb_selected_note")
        if active_note:
            st.info(f"Active Note:\n**{active_note['title']}** ({active_note['subject']})")
        else:
            st.caption("Select a note in **Notes Library** to Study or Take Quiz.")

        with st.expander("Student Profile Settings", expanded=not profile["profile_created"]):
            with st.form("sb_sidebar_profile_form"):
                edit_name = st.text_input("Student Name", value=profile["name"])
                edit_target = st.number_input(
                    "Target No. of Notes",
                    min_value=1,
                    max_value=50,
                    value=int(profile["target_notes"]),
                )
                if st.form_submit_button("Save Profile", use_container_width=True):
                    try:
                        save_extended_profile(m1_db, edit_name, int(edit_target))
                        st.success("Profile saved!")
                        st.rerun()
                    except ValueError as exc:
                        st.error(str(exc))

        with st.expander("AI Provider, Model & API Key", expanded=not _any_llm_key_present()):
            if _any_llm_key_present():
                active_model_label = st.session_state["sb_llm_model"] or os.getenv("LLM_MODEL") or "provider default"
                st.success(f"AI Key Active · Model: `{active_model_label}`")
            else:
                st.info("Paste any API key (Groq, OpenAI, Gemini, Custom) and model name below.")

            provider_options = ["auto", "groq", "openai", "gemini", "custom"]
            provider_labels = {
                "auto": "Auto-detect from key",
                "groq": "Groq",
                "openai": "OpenAI",
                "gemini": "Google Gemini",
                "custom": "Custom (OpenAI-compatible)",
            }
            current_prov = st.session_state["sb_llm_provider"]
            prov_idx = provider_options.index(current_prov) if current_prov in provider_options else 0

            chosen_provider = st.selectbox(
                "AI Provider",
                options=provider_options,
                index=prov_idx,
                format_func=lambda p: provider_labels[p],
                key="sb_provider_select",
            )
            st.session_state["sb_llm_provider"] = chosen_provider

            with st.form("sb_llm_settings_form"):
                entered_model = st.text_input(
                    "Model Name",
                    value=st.session_state["sb_llm_model"],
                    placeholder="e.g. llama-3.3-70b-versatile, gpt-4o-mini, gemini-3.5-flash-lite",
                )
                entered_base_url = st.session_state["sb_llm_base_url"]
                if chosen_provider == "custom":
                    entered_base_url = st.text_input(
                        "Custom API Base URL",
                        value=st.session_state["sb_llm_base_url"],
                        placeholder="https://openrouter.ai/api/v1/chat/completions",
                        help="Only needed for Custom OpenAI-compatible servers (OpenRouter, Together, Ollama).",
                    )
                else:
                    entered_base_url = ""
                entered_key = st.text_input(
                    "API Key",
                    type="password",
                    value=st.session_state["sb_llm_api_key"],
                    placeholder="gsk_... / sk-... / AIza...",
                )
                if st.form_submit_button("Save AI Settings", use_container_width=True):
                    live_models: list[str] = []
                    if entered_key.strip():
                        live_models = _fetch_live_models(
                            chosen_provider,
                            entered_key,
                            entered_base_url,
                            backend_url,
                            backend_online,
                        )
                        st.session_state["sb_discovered_models"] = live_models

                    chosen_model = entered_model.strip()
                    if not chosen_model and live_models:
                        chosen_model = live_models[0]

                    _sync_llm_settings(
                        chosen_provider,
                        entered_key,
                        chosen_model,
                        entered_base_url,
                        backend_url,
                        backend_online,
                        sync_quiz_widgets=True,
                    )
                    st.success(
                        f"AI settings saved! Active model: {chosen_model or 'auto'}"
                        if entered_key.strip()
                        else "AI key cleared."
                    )
                    st.rerun()

            discovered = st.session_state.get("sb_discovered_models") or []
            if discovered:
                picked = st.selectbox(
                    "Models found on your API key",
                    options=discovered,
                    index=discovered.index(st.session_state["sb_llm_model"])
                    if st.session_state["sb_llm_model"] in discovered
                    else 0,
                    key="sb_live_model_picker",
                )
                if picked != st.session_state["sb_llm_model"] and st.button(
                    f"Use `{picked}`", use_container_width=True
                ):
                    _sync_llm_settings(
                        st.session_state["sb_llm_provider"],
                        st.session_state["sb_llm_api_key"],
                        picked,
                        st.session_state["sb_llm_base_url"],
                        backend_url,
                        backend_online,
                        sync_quiz_widgets=True,
                    )
                    st.rerun()

            if st.session_state.get("sb_backend_sync_warning"):
                st.warning(st.session_state["sb_backend_sync_warning"])

            new_url = st.text_input("FastAPI Backend URL", value=backend_url)
            if new_url.strip() != backend_url:
                st.session_state["sb_backend_url"] = new_url.strip()
                st.rerun()

            if backend_online:
                st.caption("FastAPI Backend: Connected")
            else:
                st.caption("FastAPI Backend: Offline (running directly in Python)")

    active_page = st.session_state["sb_active_page"]
    selected_note = st.session_state.get("sb_selected_note")

    if active_page == PAGES[0]:
        _render_profile_onboarding_and_batch_notes(m1_db, profile)
        m1_ui = load_member1_ui()
        m1_ui.render_notes_library(on_study=_go_to_study, on_take_quiz=_go_to_quiz)

    elif active_page == PAGES[1]:
        if backend_online:
            m2_ui = load_member2_ui()
            m2_ui.render_study_view(selected_note=selected_note, api_url=backend_url)
        else:
            _render_local_study_view(selected_note=selected_note, m1_db=m1_db)

        if selected_note:
            st.divider()
            if st.button("Take Quiz on This Note", type="primary"):
                _go_to_quiz(selected_note)

    elif active_page == PAGES[2]:
        import importlib
        import inspect

        m3_ui = load_member3_ui()
        if "show_ai_settings" not in inspect.signature(m3_ui.render_quiz_screen).parameters:
            m3_ui = importlib.reload(m3_ui)
        api_arg = backend_url if backend_online else None
        prov_val = st.session_state.get("sb_llm_provider", "auto")
        quiz_kwargs: dict[str, Any] = {
            "selected_note": selected_note,
            "on_complete": _go_to_results,
            "api_base_url": api_arg,
            "progress_api_url": api_arg,
            "default_api_key": st.session_state.get("sb_llm_api_key", ""),
            "default_provider": None if prov_val == "auto" else prov_val,
            "default_model": st.session_state.get("sb_llm_model", ""),
            "default_base_url": st.session_state.get("sb_llm_base_url", ""),
            "show_ai_settings": False,
        }
        sig_params = inspect.signature(m3_ui.render_quiz_screen).parameters
        filtered_kwargs = {k: v for k, v in quiz_kwargs.items() if k in sig_params}
        m3_ui.render_quiz_screen(**filtered_kwargs)

    elif active_page == PAGES[3]:
        m4_ui = load_member4_ui()
        m4_ui.render_results(st.session_state.get("sb_latest_attempt"))
        st.divider()
        nav1, nav2, nav3 = st.columns(3)
        with nav1:
            if st.button("Back to Notes Library", use_container_width=True):
                _navigate_to(PAGES[0])
                st.rerun()
        with nav2:
            if selected_note and st.button("Take Another Quiz", use_container_width=True):
                _navigate_to(PAGES[2])
                st.rerun()
        with nav3:
            if st.button("View Progress Dashboard", type="primary", use_container_width=True):
                _navigate_to(PAGES[4])
                st.rerun()

    elif active_page == PAGES[4]:
        _render_progress_screen(backend_url, backend_online)


if __name__ == "__main__":
    main()
