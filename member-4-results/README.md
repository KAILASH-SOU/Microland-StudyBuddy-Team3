# Member 4: Results

**Owner:** `[Add Member 4 Name]`  
**Screen:** Screen 4 — Results  
**Shared Contract:** See [`../shared/CONTRACTS.md`](../shared/CONTRACTS.md) (`QuizAttempt`)

---

## What This Module Owns
1. **Overall Score Summary:** Total correct / total questions and percentage score for the finished attempt.
2. **Score by Topic:** Breakdown of score per `topic` tag (ensuring topic scores add up to the total score).
3. **Question-by-Question Review:**
   - User's selected answer vs. the correct answer
   - Clear explanation for every question
4. **Stretch Feature — "Explain my mistake":**
   - Button on incorrect answers that highlights or points to the relevant part (`sourceExcerpt` / section) of the original notes.

## Done When
- Displays total score, per-question correct answer and explanation, and score by topic.
- Sum of topic scores equals the total score.
- Persisted attempt remains viewable after refresh.

---
*Keep all code for this module inside `member-4-results/`.*
