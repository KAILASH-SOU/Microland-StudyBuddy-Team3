"""Streamlit Screen 5 — Progress Dashboard for StudyBuddy."""

from __future__ import annotations

import html
import sys
from pathlib import Path
from typing import Any, Dict, List

import pandas as pd
import streamlit as st

# Ensure `frontend/` is importable whether run via `streamlit run frontend/Home.py`
# or directly via `streamlit run frontend/pages/5_progress_dashboard.py`.
FRONTEND_DIR = Path(__file__).resolve().parents[1]
if str(FRONTEND_DIR) not in sys.path:
    sys.path.insert(0, str(FRONTEND_DIR))

from progress_api import (  # noqa: E402
    ProgressAPIError,
    build_history_rows,
    build_trend_rows,
    extract_subjects,
    fetch_progress,
    get_weakest_topic,
    seed_sample_attempts,
)


def render_score_trend_chart(attempts: List[Dict[str, Any]]) -> None:
    """Render chronological quiz percentage scores with clear axis labels."""
    trend_rows = build_trend_rows(attempts)
    if not trend_rows:
        st.info("No attempt data available to plot.")
        return

    trend_df = pd.DataFrame(trend_rows)

    try:
        import altair as alt

        line = (
            alt.Chart(trend_df)
            .mark_line(point=alt.OverlayMarkDef(size=80, filled=True), strokeWidth=3, color="#4F46E5")
            .encode(
                x=alt.X(
                    "Attempt:N",
                    sort=list(trend_df["Attempt"]),
                    title="Attempt (Chronological Order)",
                    axis=alt.Axis(labelAngle=0),
                ),
                y=alt.Y(
                    "Score (%):Q",
                    scale=alt.Scale(domain=[0, 100]),
                    title="Quiz Score (%)",
                ),
                tooltip=["Date", "Note Title", "Subject", "Score", "Score (%)"],
            )
            .properties(height=320)
        )

        threshold_rule = (
            alt.Chart(pd.DataFrame({"y": [60]}))
            .mark_rule(strokeDash=[6, 4], color="#DC2626")
            .encode(y="y:Q")
        )

        st.altair_chart(line + threshold_rule, use_container_width=True)
    except ImportError:
        chart_series = trend_df.set_index("Attempt")[["Score (%)"]]
        st.line_chart(chart_series, use_container_width=True)
        st.caption("X-axis: Chronological Attempts | Y-axis: Quiz Score (%)")


def render_topic_mastery(topic_stats: List[Dict[str, Any]]) -> None:
    """Render all topics sorted lowest-to-highest accuracy with weak badges and progress bars."""
    if not topic_stats:
        st.info("No topic breakdown tags recorded yet.")
        return

    sorted_topics = sorted(
        topic_stats,
        key=lambda item: (float(item.get("accuracy_pct", 0.0)), -int(item.get("total", 0))),
    )

    for stat in sorted_topics:
        topic_name = html.escape(str(stat.get("topic", "Unknown")))
        correct = int(stat.get("correct", 0))
        total = int(stat.get("total", 0))
        accuracy_pct = float(stat.get("accuracy_pct", 0.0))
        is_weak = bool(stat.get("is_weak", accuracy_pct < 60.0))

        badge_html = (
            '<span style="background:#FEE2E2;color:#B91C1C;border:1px solid #FECACA;'
            'padding:2px 8px;border-radius:999px;font-size:0.78rem;font-weight:600;'
            'margin-left:8px;">Needs Work</span>'
            if is_weak
            else '<span style="background:#DCFCE7;color:#15803D;border:1px solid #BBF7D0;'
            'padding:2px 8px;border-radius:999px;font-size:0.78rem;font-weight:600;'
            'margin-left:8px;">On Track</span>'
        )

        label_col, stat_col = st.columns([3, 1])
        with label_col:
            st.markdown(f"**{topic_name}** {badge_html}", unsafe_allow_html=True)
        with stat_col:
            st.markdown(
                f"<div style='text-align:right;font-weight:600;'>{correct}/{total} ({accuracy_pct:.1f}%)</div>",
                unsafe_allow_html=True,
            )

        st.progress(max(0.0, min(1.0, accuracy_pct / 100.0)))


def main() -> None:
    st.set_page_config(
        page_title="Progress Dashboard — StudyBuddy",
        page_icon="📈",
        layout="wide",
    )

    st.title("📈 Progress Dashboard")
    st.caption("Track quiz score trends across subjects and identify topics that need more practice.")

    # Fetch progress from FastAPI backend with graceful error handling
    try:
        progress_data = fetch_progress()
    except ProgressAPIError as exc:
        st.error(str(exc))
        st.stop()
        return

    attempts: List[Dict[str, Any]] = progress_data.get("attempts", [])
    total_attempts = int(progress_data.get("total_attempts", len(attempts)))
    overall_avg_pct = float(progress_data.get("overall_avg_pct", 0.0))
    topic_stats: List[Dict[str, Any]] = progress_data.get("topic_stats", [])

    # 1. Empty State & Seed Trigger
    if total_attempts == 0:
        st.info(
            "No quizzes have been taken yet. Complete a quiz in StudyBuddy or load sample "
            "attempts below to verify multi-attempt trends and weak topic insights."
        )
        if st.button("Load Sample Attempts", type="primary"):
            try:
                seed_sample_attempts()
            except ProgressAPIError as exc:
                st.error(str(exc))
                st.stop()
                return
            st.rerun()
        return

    # 2. Top KPI Row (3 columns)
    weakest_name, weakest_delta = get_weakest_topic(topic_stats)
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

    # 3. Score Trend Chart & 4. Weak Topics / Topic Mastery Breakdown
    chart_col, topics_col = st.columns([1.3, 1.0], gap="large")

    with chart_col:
        st.subheader("Score Trend Over Time")
        render_score_trend_chart(attempts)

    with topics_col:
        st.subheader("Weak Topics & Topic Mastery")
        st.caption("Sorted from lowest accuracy to highest. Topics below 60% are flagged as Needs Work.")
        render_topic_mastery(topic_stats)

    st.divider()

    # 5. Attempt History Table with Subject Filter
    st.subheader("Attempt History")
    subjects = extract_subjects(attempts)
    subject_filter = st.selectbox(
        "Filter by Subject",
        options=["All Subjects", *subjects],
        index=0,
    )

    history_rows = build_history_rows(attempts, subject_filter=subject_filter)
    if not history_rows:
        st.info(f"No quiz attempts found for subject: {subject_filter}.")
    else:
        history_df = pd.DataFrame(history_rows)
        st.dataframe(history_df, use_container_width=True, hide_index=True)


if __name__ == "__main__":
    main()
