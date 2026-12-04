# Member 3: Quiz Setup & Quiz (AI Generation + Validation)

**Owner:** `[Add Member 3 Name]`  
**Screen:** Screen 3 — Quiz Setup & Quiz  
**Shared Contract:** See [`../shared/CONTRACTS.md`](../shared/CONTRACTS.md) (`QuizConfig`, `QuizQuestion`, `QuizAttempt`)

---

## What This Module Owns
1. **Quiz Setup Screen:**
   - Choose number of questions: **5–10**
   - Choose difficulty: **Easy / Medium / Hard**
   - Choose question type: **MCQ / True-False** (or Mixed)
2. **AI Quiz Generation & Strict Validation:**
   - Generate questions strictly answerable from the selected note
   - Every question must include a `topic` tag, `options`, `answer`, and `explanation` (aligned with `sample_quiz_format.json`)
   - Validate the JSON schema before displaying the quiz (check non-empty fields, `answer` in `options`, exact count)
   - Handle malformed LLM output with automatic retry or a clear error message (never crash)
3. **Active Quiz Runner:**
   - Show **one question at a time**
   - Working **countdown timer**
   - Save completed `QuizAttempt` to persistent storage and pass it to Results (Member 4)

## Done When
- User can configure 5–10 questions, difficulty, and type (MCQ / True-False).
- Quiz runs from start to finish with a timer and zero errors.
- Malformed AI responses never crash the app.

---
*Keep all code for this module inside `member-3-quiz-engine/`.*
