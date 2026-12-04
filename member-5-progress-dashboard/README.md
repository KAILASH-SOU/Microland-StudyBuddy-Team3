# Member 5: Progress Dashboard

**Owner:** `[Add Member 5 Name]`  
**Screen:** Screen 5 — Progress Dashboard  
**Shared Contract:** See [`../shared/CONTRACTS.md`](../shared/CONTRACTS.md) (`QuizAttempt`)

---

## What This Module Owns
1. **Attempt History:** Table/list of past quiz attempts (date, note title, subject, difficulty, score) persisted across refreshes.
2. **Score Trend Chart:** Visual chart showing score progression over time across attempts.
3. **Weak Topics Analysis:** Aggregates accuracy across all attempts by `topic` tag to highlight which topics need more work (e.g., lowest accuracy / below threshold), with quick actions to revisit notes or retake a quiz.

## Done When
- After 2+ completed quiz attempts, the attempt history, score trend chart, and weak topics list are all accurate.
- Data persists after a page refresh.

---
*Keep all code for this module inside `member-5-progress-dashboard/`.*
