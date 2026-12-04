"""Multi-page Streamlit shell for previewing StudyBuddy Module 5 (Progress Dashboard)."""

from __future__ import annotations

import streamlit as st

st.set_page_config(
    page_title="StudyBuddy — Team 3",
    page_icon="🎓",
    layout="wide",
)

st.title("🎓 StudyBuddy — AI Revision & Quiz Coach")
st.markdown(
    """
Welcome to the **Module 5 (Progress Dashboard)** workspace.

Use the sidebar navigation to open **5 progress dashboard**, or run the page directly:

```bash
streamlit run frontend/pages/5_progress_dashboard.py
```
"""
)
