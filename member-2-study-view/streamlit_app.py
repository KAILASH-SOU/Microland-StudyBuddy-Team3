"""Streamlit UI for Member 2 – Study View (backed by FastAPI).

Run FastAPI first:
    python member-2-study-view/api.py
Then run Streamlit:
    streamlit run member-2-study-view/streamlit_app.py
"""

import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

import requests
import streamlit as st

MODULE_DIR = Path(__file__).resolve().parent
if str(MODULE_DIR) not in sys.path:
    sys.path.insert(0, str(MODULE_DIR))

from flashcard_state import FlashcardDeckState
from note_loader import create_pasted_note, load_sample_notes

DEFAULT_API_URL = os.environ.get("STUDY_VIEW_API_URL", "http://127.0.0.1:8002").rstrip("/")


def _api_get(api_url: str, path: str) -> Dict[str, Any]:
    try:
        resp = requests.get(f"{api_url}{path}", timeout=10)
    except requests.RequestException as exc:
        raise RuntimeError(
            f"Cannot reach Study View FastAPI server at {api_url}. Start it with `python member-2-study-view/api.py`. ({exc})"
        ) from exc
    if not resp.ok:
        detail = _extract_error(resp)
        raise RuntimeError(detail)
    return resp.json()


def _api_post(api_url: str, path: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    try:
        resp = requests.post(f"{api_url}{path}", json=payload, timeout=45)
    except requests.RequestException as exc:
        raise RuntimeError(
            f"Cannot reach Study View FastAPI server at {api_url}. Start it with `python member-2-study-view/api.py`. ({exc})"
        ) from exc
    if not resp.ok:
        detail = _extract_error(resp)
        raise RuntimeError(detail)
    return resp.json()


def _extract_error(resp: requests.Response) -> str:
    try:
        data = resp.json()
        return str(data.get("detail") or data.get("error") or f"HTTP {resp.status_code}")
    except ValueError:
        return f"HTTP {resp.status_code}: {resp.text[:200]}"


def _init_session_state() -> None:
    defaults = {
        "sv_note_id": None,
        "sv_material": None,
        "sv_deck": None,
        "sv_status_msg": None,
        "sv_error_msg": None,
    }
    for key, val in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = val


def _sync_deck_from_material(material: Optional[Dict[str, Any]]) -> None:
    cards = (material or {}).get("flashcards") or []
    if not cards:
        st.session_state["sv_deck"] = None
        return
    st.session_state["sv_deck"] = FlashcardDeckState(cards)


def _select_note_for_study(note: Dict[str, Any], api_url: str) -> None:
    note_key = note.get("id") or f"{note.get('title')}:{len(note.get('content', ''))}"
    if st.session_state["sv_note_id"] == note_key:
        return
    st.session_state["sv_note_id"] = note_key
    st.session_state["sv_material"] = None
    st.session_state["sv_deck"] = None
    st.session_state["sv_status_msg"] = None
    st.session_state["sv_error_msg"] = None

    try:
        data = _api_post(api_url, "/study/cached", {"note": note})
        cached = data.get("material")
        if cached:
            st.session_state["sv_material"] = cached
            _sync_deck_from_material(cached)
            st.session_state["sv_status_msg"] = "Loaded saved study material from cache (no API call needed)."
    except RuntimeError:
        # Non-fatal if FastAPI isn't reachable yet; shown when user triggers generation.
        pass


def render_study_view(
    selected_note: Optional[Dict[str, Any]] = None,
    api_url: str = DEFAULT_API_URL,
) -> None:
    """Render Screen 2 (Study View). Can be called standalone or from `app/`."""
    _init_session_state()

    st.title("StudyBuddy – Study View")
    st.caption("AI Summary, Key Concepts & Interactive Flashcards")

    active_note = selected_note

    # Standalone note selector when `app/` hasn't passed a note from Member 1.
    if active_note is None:
        source_mode = st.radio(
            "Choose note source:",
            options=["Sample Markdown Notes", "Paste Study Notes"],
            horizontal=True,
        )

        if source_mode == "Sample Markdown Notes":
            sample_notes: List[Dict[str, Any]] = []
            try:
                sample_notes = _api_get(api_url, "/notes/samples").get("notes", [])
            except RuntimeError:
                sample_notes = load_sample_notes()

            if not sample_notes:
                st.error("No sample Markdown notes found in data/. Switch to 'Paste Study Notes' to continue.")
                return

            labels = {f"{n['subject']}: {n['title']}": n for n in sample_notes}
            chosen_label = st.selectbox("Select a note to study:", list(labels.keys()))
            active_note = labels[chosen_label]
        else:
            col1, col2 = st.columns(2)
            with col1:
                pasted_title = st.text_input("Note Title", placeholder="e.g., Binary Trees & Traversals")
            with col2:
                pasted_subject = st.text_input("Subject", placeholder="e.g., Data Structures")
            pasted_content = st.text_area(
                "Paste Study Notes",
                height=180,
                placeholder="Paste your Markdown or plain text study notes here...",
            )
            if not pasted_content.strip():
                st.info("Paste your study notes above to begin.")
                return
            active_note = create_pasted_note(pasted_title, pasted_subject, pasted_content)

    _select_note_for_study(active_note, api_url)

    # Note header & preview
    st.subheader(active_note.get("title") or "Untitled Study Note")
    st.markdown(f"**Subject:** `{active_note.get('subject') or 'General'}`")
    with st.expander("View Source Note Content", expanded=False):
        st.markdown(active_note.get("content", ""))

    # Action controls
    ctrl_col1, ctrl_col2, ctrl_col3 = st.columns([1.2, 1.2, 1])
    with ctrl_col3:
        force_refresh = st.checkbox("Regenerate (bypass cache)", value=False)
    with ctrl_col1:
        gen_summary_clicked = st.button("Generate Summary", type="primary", use_container_width=True)
    with ctrl_col2:
        gen_cards_clicked = st.button("Generate Flashcards", type="primary", use_container_width=True)

    if gen_summary_clicked:
        st.session_state["sv_error_msg"] = None
        with st.spinner("Generating AI summary and key concepts..."):
            try:
                res = _api_post(
                    api_url,
                    "/study/summary",
                    {"note": active_note, "forceRefresh": force_refresh},
                )
                mat = res.get("material", {})
                st.session_state["sv_material"] = mat
                tag = "loaded from cache" if mat.get("fromCache") else "generated via AI"
                msg = f"Summary & key concepts ready ({tag})."
                if mat.get("wasTruncated"):
                    msg += " Note: very long input was trimmed to fit limits."
                st.session_state["sv_status_msg"] = msg
            except RuntimeError as exc:
                st.session_state["sv_status_msg"] = None
                st.session_state["sv_error_msg"] = str(exc)

    if gen_cards_clicked:
        st.session_state["sv_error_msg"] = None
        with st.spinner("Generating at least 8 flashcards..."):
            try:
                res = _api_post(
                    api_url,
                    "/study/flashcards",
                    {"note": active_note, "forceRefresh": force_refresh},
                )
                mat = res.get("material", {})
                st.session_state["sv_material"] = mat
                _sync_deck_from_material(mat)
                tag = "loaded from cache" if mat.get("fromCache") else "generated via AI"
                msg = f"Flashcards ready ({tag})."
                if mat.get("wasTruncated"):
                    msg += " Note: very long input was trimmed to fit limits."
                st.session_state["sv_status_msg"] = msg
            except RuntimeError as exc:
                st.session_state["sv_status_msg"] = None
                st.session_state["sv_error_msg"] = str(exc)

    if st.session_state["sv_status_msg"]:
        st.success(st.session_state["sv_status_msg"])
    if st.session_state["sv_error_msg"]:
        st.error(st.session_state["sv_error_msg"])

    material = st.session_state.get("sv_material") or {}

    left_col, right_col = st.columns(2)

    # Summary & Key Concepts section
    with left_col:
        st.markdown("### AI Summary & Key Concepts")
        summary = material.get("summary") or ""
        concepts = material.get("keyConcepts") or []
        if summary and concepts:
            st.info(summary)
            for concept in concepts:
                st.markdown(f"**{concept['term']}** — {concept['description']}")
        else:
            st.caption("Click **Generate Summary** to create a grounded summary and extract key concepts.")

    # Interactive Flashcard section
    with right_col:
        st.markdown("### Interactive Flashcards")
        deck: Optional[FlashcardDeckState] = st.session_state.get("sv_deck")
        if deck is None or deck.total == 0:
            st.caption("Click **Generate Flashcards** to create at least 8 interactive flashcards.")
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

            nav1, nav2, nav3, nav4 = st.columns(4)
            with nav1:
                if st.button("Previous", disabled=deck.index == 0, use_container_width=True):
                    deck.prev_card()
                    st.rerun()
            with nav2:
                btn_label = "Hide Answer" if deck.revealed else "Reveal Answer"
                if st.button(btn_label, type="secondary", use_container_width=True):
                    deck.toggle_reveal()
                    st.rerun()
            with nav3:
                if st.button("Next", disabled=deck.index >= deck.total - 1, use_container_width=True):
                    deck.next_card()
                    st.rerun()
            with nav4:
                if st.button("Shuffle", use_container_width=True):
                    deck.shuffle()
                    st.rerun()


if __name__ == "__main__":
    st.set_page_config(page_title="StudyBuddy – Study View", layout="wide")
    render_study_view()
