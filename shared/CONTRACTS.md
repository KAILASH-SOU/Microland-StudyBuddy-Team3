# Shared Data Contracts & Storage Interface

All 5 members should agree on these data structures so every screen integrates cleanly without breaking each other's code.

---

## 1. Student Profile (`Profile`)
A single student profile name is sufficient.

```json
{
  "name": "Alex"
}
```

---

## 2. Note (`Note`) — Owned by Member 1
Stored persistently (e.g., `localStorage` or backend DB) so notes survive page refresh.

```json
{
  "id": "note-1",
  "title": "Computer Networks - Transport & IP",
  "subject": "Computer Networks",
  "content": "# Transport Layer\n...",
  "sourceType": "file",
  "createdAt": "2026-12-04T10:00:00.000Z"
}
```

- `sourceType`: `"file"` | `"text"`

---

## 3. Study Material (`StudyMaterial`) — Owned by Member 2
Generated from a `Note` via LLM (structured JSON, validated before rendering).

```json
{
  "noteId": "note-1",
  "summary": "Concise summary of the note...",
  "keyConcepts": [
    {
      "term": "TCP Three-Way Handshake",
      "description": "SYN, SYN-ACK, ACK connection establishment."
    }
  ],
  "flashcards": [
    {
      "id": "fc-1",
      "front": "What does TCP stand for and what is its main guarantee?",
      "back": "Transmission Control Protocol; provides reliable, ordered delivery.",
      "topic": "Transport Layer"
    }
  ]
}
```

- Requirement: At least **8 flashcards** drawn from the selected note.

---

## 4. Quiz Setup & Question (`QuizConfig` & `QuizQuestion`) — Owned by Member 3

### Quiz Configuration
```json
{
  "noteId": "note-1",
  "questionCount": 5,
  "difficulty": "medium",
  "questionType": "mcq",
  "timeLimitSeconds": 300
}
```
- `questionCount`: `5` to `10`
- `difficulty`: `"easy"` | `"medium"` | `"hard"`
- `questionType`: `"mcq"` | `"true_false"` | `"mixed"`

### Validated Quiz Question (aligned with `sample_quiz_format.json`)
```json
{
  "id": "q-1",
  "type": "mcq",
  "question": "Which protocol is connectionless?",
  "options": ["TCP", "UDP", "HTTP", "FTP"],
  "answer": "UDP",
  "explanation": "UDP sends datagrams without establishing a connection.",
  "topic": "Transport Layer",
  "sourceExcerpt": "Optional quote/section from the notes for Stretch: Explain my mistake"
}
```

- Validation rules before showing the quiz:
  - Must be valid JSON matching the schema.
  - `question`, `options`, `answer`, `explanation`, and `topic` must be non-empty.
  - `answer` must exist in `options`.
  - For `true_false`, `options` should be `["True", "False"]`.
  - On malformed LLM output: retry or show a clear user-friendly error message (never crash).

---

## 5. Quiz Attempt & Results (`QuizAttempt`) — Produced by Member 3, Rendered by Member 4 & Member 5

```json
{
  "id": "attempt-1",
  "noteId": "note-1",
  "noteTitle": "Computer Networks - Transport & IP",
  "subject": "Computer Networks",
  "difficulty": "medium",
  "completedAt": "2026-12-04T10:15:00.000Z",
  "score": 4,
  "totalQuestions": 5,
  "percentage": 80,
  "topicBreakdown": {
    "Transport Layer": { "correct": 2, "total": 3 },
    "IP Basics": { "correct": 2, "total": 2 }
  },
  "answers": [
    {
      "questionId": "q-1",
      "question": "Which protocol is connectionless?",
      "topic": "Transport Layer",
      "selectedAnswer": "UDP",
      "correctAnswer": "UDP",
      "isCorrect": true,
      "explanation": "UDP sends datagrams without establishing a connection.",
      "sourceExcerpt": "UDP is connectionless..."
    }
  ]
}
```

- Invariant: Sum of `topicBreakdown[topic].correct` == `score`, and sum of `topicBreakdown[topic].total` == `totalQuestions`.

---

## 6. Persistent Storage Keys (Suggested)
If using browser `localStorage` (or a matching backend API):

- `studybuddy_profile` -> `Profile`
- `studybuddy_notes` -> `Note[]`
- `studybuddy_study_materials` -> `Record<noteId, StudyMaterial>`
- `studybuddy_attempts` -> `QuizAttempt[]`
