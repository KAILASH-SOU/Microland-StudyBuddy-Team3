import streamlit as st


def render_results(attempt):
    """Display the summary, topic breakdown, and question review for a QuizAttempt."""
    if not attempt or not isinstance(attempt, dict):
        st.info("No quiz attempt found. Complete a quiz to see your results.")
        return

    note_title = attempt.get("noteTitle", "Untitled Note")
    subject = attempt.get("subject", "")
    difficulty = attempt.get("difficulty", "")
    score = attempt.get("score", 0)
    total_questions = attempt.get("totalQuestions", 0)
    percentage = attempt.get("percentage", 0)
    topic_breakdown = attempt.get("topicBreakdown")
    answers = attempt.get("answers", [])

    if not isinstance(topic_breakdown, dict):
        st.error("Quiz attempt is missing a valid topic breakdown.")
        return

    topic_correct_sum = 0
    topic_total_sum = 0
    for counts in topic_breakdown.values():
        topic_correct_sum += counts.get("correct", 0)
        topic_total_sum += counts.get("total", 0)

    if topic_correct_sum != score or topic_total_sum != total_questions:
        st.error(
            f"Score mismatch: topic totals ({topic_correct_sum} / {topic_total_sum}) "
            f"do not match overall score ({score} / {total_questions})."
        )
        return

    st.header("Quiz Results")
    st.subheader(note_title)

    meta_parts = []
    if subject:
        meta_parts.append(subject)
    if difficulty:
        meta_parts.append(difficulty.capitalize())
    if meta_parts:
        st.caption(" | ".join(meta_parts))

    score_col, percent_col = st.columns(2)
    score_col.metric("Score", f"{score} / {total_questions}")
    percent_col.metric("Percentage", f"{percentage}%")

    st.subheader("Score by Topic")
    for topic_name, counts in topic_breakdown.items():
        topic_correct = counts.get("correct", 0)
        topic_total = counts.get("total", 0)
        topic_percent = round((topic_correct / topic_total) * 100) if topic_total > 0 else 0
        st.write(f"**{topic_name}:** {topic_correct} / {topic_total} ({topic_percent}%)")
        if topic_total > 0:
            ratio = min(max(topic_correct / topic_total, 0.0), 1.0)
            st.progress(ratio)

    st.subheader("Question-by-Question Review")
    if not answers:
        st.info("No question answers were recorded for this attempt.")
        return

    for index, answer in enumerate(answers, start=1):
        question_text = answer.get("question", "")
        topic = answer.get("topic", "General")
        selected_answer = answer.get("selectedAnswer")
        correct_answer = answer.get("correctAnswer", "")
        explanation = answer.get("explanation", "")
        source_excerpt = answer.get("sourceExcerpt", "")

        is_unanswered = selected_answer is None or str(selected_answer).strip() == ""
        if is_unanswered:
            status = "Unanswered"
            student_answer_display = "No answer selected"
        elif answer.get("isCorrect"):
            status = "Correct"
            student_answer_display = str(selected_answer)
        else:
            status = "Incorrect"
            student_answer_display = str(selected_answer)

        st.divider()
        st.markdown(f"**Q{index}. {question_text}**")
        st.caption(f"Topic: {topic} | Status: {status}")

        if status == "Correct":
            st.success(f"Your answer: {student_answer_display}")
        elif status == "Incorrect":
            st.error(f"Your answer: {student_answer_display}")
        else:
            st.warning(f"Your answer: {student_answer_display}")

        st.write(f"**Correct answer:** {correct_answer}")
        st.write(f"**Explanation:** {explanation}")

        if status != "Correct" and source_excerpt:
            with st.expander("Explain my mistake (from notes)"):
                st.info(source_excerpt)
