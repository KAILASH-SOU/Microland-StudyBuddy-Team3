import streamlit as st

from results_view import render_results


# Sample QuizAttempt for local preview only (not loaded from backend storage).
SAMPLE_QUIZ_ATTEMPT = {
    "id": "attempt-preview-1",
    "noteId": "note-dbms-1",
    "noteTitle": "DBMS - Transactions & Normalization",
    "subject": "Database Management Systems",
    "difficulty": "medium",
    "completedAt": "2026-12-04T11:30:00.000Z",
    "score": 3,
    "totalQuestions": 5,
    "percentage": 60,
    "topicBreakdown": {
        "ACID": {"correct": 2, "total": 2},
        "Normal Forms": {"correct": 1, "total": 3},
    },
    "answers": [
        {
            "questionId": "q-1",
            "question": "Which ACID property ensures that a transaction is treated as an all-or-nothing unit?",
            "topic": "ACID",
            "selectedAnswer": "Atomicity",
            "correctAnswer": "Atomicity",
            "isCorrect": True,
            "explanation": "Atomicity guarantees that either all operations in a transaction succeed or none take effect.",
            "sourceExcerpt": "Atomicity: A transaction is indivisible; partial updates are rolled back on failure.",
        },
        {
            "questionId": "q-2",
            "question": "Which ACID property guarantees that committed changes survive a system crash?",
            "topic": "ACID",
            "selectedAnswer": "Durability",
            "correctAnswer": "Durability",
            "isCorrect": True,
            "explanation": "Durability ensures that once a transaction commits, its changes remain stored even after a crash.",
            "sourceExcerpt": "Durability: Committed data is persisted to non-volatile storage.",
        },
        {
            "questionId": "q-3",
            "question": "What does First Normal Form (1NF) require for each column value in a table?",
            "topic": "Normal Forms",
            "selectedAnswer": "Atomic values with no repeating groups",
            "correctAnswer": "Atomic values with no repeating groups",
            "isCorrect": True,
            "explanation": "1NF prohibits multi-valued attributes and repeating groups so each cell stores a single atomic value.",
            "sourceExcerpt": "1NF: Every attribute must hold only atomic (indivisible) values.",
        },
        {
            "questionId": "q-4",
            "question": "Which dependency is eliminated when moving from 1NF to Second Normal Form (2NF)?",
            "topic": "Normal Forms",
            "selectedAnswer": "Transitive dependency",
            "correctAnswer": "Partial dependency",
            "isCorrect": False,
            "explanation": "2NF removes partial dependencies where a non-key attribute depends on only part of a composite primary key.",
            "sourceExcerpt": "2NF: Must be in 1NF and have no partial dependencies on part of a composite key.",
        },
        {
            "questionId": "q-5",
            "question": "Which dependency is eliminated when moving from 2NF to Third Normal Form (3NF)?",
            "topic": "Normal Forms",
            "selectedAnswer": None,
            "correctAnswer": "Transitive dependency",
            "isCorrect": False,
            "explanation": "3NF removes transitive dependencies so non-key attributes depend only on the primary key.",
            "sourceExcerpt": "3NF: Must be in 2NF and have no transitive dependencies between non-key attributes.",
        },
    ],
}


st.set_page_config(page_title="Member 4 Results Preview", layout="centered")
st.info("Preview mode: displaying sample DBMS QuizAttempt data (loader and app routing pending).")
render_results(SAMPLE_QUIZ_ATTEMPT)
