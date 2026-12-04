"""Standalone Streamlit entry point to preview Member 1's Notes Library independently.

Run with:
    streamlit run member-1-notes-library/app_standalone.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

_MODULE_DIR = Path(__file__).resolve().parent
if str(_MODULE_DIR) not in sys.path:
    sys.path.insert(0, str(_MODULE_DIR))

from notes_library import render_notes_library  # noqa: E402


def main() -> None:
    st.set_page_config(
        page_title="StudyBuddy - Notes Library",
        page_icon="📚",
        layout="wide",
    )
    render_notes_library()


if __name__ == "__main__":
    main()
