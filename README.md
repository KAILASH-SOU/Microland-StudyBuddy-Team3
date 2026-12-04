# StudyBuddy – AI Revision & Quiz Coach (Team 3)

A web app where a student adds notes and the app turns them into a summary, flashcards, and quizzes, then tracks scores over time and highlights weak topics.

---

## Folder Structure (Everyone Works in Their Own Folder)

To avoid merge conflicts during the hackathon, each team member owns one dedicated folder:

```text
Microland-StudyBuddy-Team3/
├── README.md                         # Project guide & team ownership table
├── .gitignore                        # Ignored files (env, dependencies, build output)
├── data/                             # Sample data pack (P3_StudyBuddy_Data.zip contents)
├── shared/                           # Shared JSON contracts & data schemas (agree before coding)
├── app/                              # Main app shell / router connecting all 5 screens
├── member-1-notes-library/           # Member 1: Screen 1 + persistence/storage
├── member-2-study-view/              # Member 2: Screen 2 (AI summary, key concepts, flashcards)
├── member-3-quiz-engine/             # Member 3: Screen 3 (Quiz setup, AI quiz gen + validation, timer)
├── member-4-results/                 # Member 4: Screen 4 (Score, explanations, topic breakdown)
└── member-5-progress-dashboard/      # Member 5: Screen 5 (Attempt history, trend chart, weak topics)
```

---

## Team Module Ownership (5 Members)

| Member | Name | Folder | Owns (Screen / Module) | "Done When" Criteria |
| :--- | :--- | :--- | :--- | :--- |
| **Member 1** | `[Add Name]` | [`member-1-notes-library/`](./member-1-notes-library/README.md) | **Notes Library + Storage** | All three sample notes appear in the list; upload/paste/delete persist on refresh. |
| **Member 2** | `[Add Name]` | [`member-2-study-view/`](./member-2-study-view/README.md) | **Study View** (AI summary & flashcards) | AI summary, key concepts, and at least 8 flip-style flashcards drawn from the note. |
| **Member 3** | `[Add Name]` | [`member-3-quiz-engine/`](./member-3-quiz-engine/README.md) | **Quiz Setup & Quiz** (AI generation + validation) | Choose 5–10 questions, difficulty, type (MCQ / True-False); timer; runs start to finish without errors. |
| **Member 4** | `[Add Name]` | [`member-4-results/`](./member-4-results/README.md) | **Results** | Shows total score, correct answer + explanation per question, and topic scores that add up to the total. |
| **Member 5** | `[Add Name]` | [`member-5-progress-dashboard/`](./member-5-progress-dashboard/README.md) | **Progress Dashboard** | After 2+ attempts, attempt history, score trend chart, and weak topics are accurate. |

---

## Hackathon Business Rules (Must Enforce)

1. **Grounded in Notes:** Every quiz question must be answerable from the selected notes.
2. **Structured & Validated AI Output:** LLM output comes back as structured data (JSON) and is validated in code before rendering.
3. **Graceful Error Handling:** Malformed LLM output is handled (retry or clear error message), never a crash.
4. **Topic Tagging:** Every question includes a `topic` tag so scores can be tracked by topic.
5. **Persistence:** Notes, quiz attempts, and scores persist across page refreshes.
6. **Stretch Goal:** An **"Explain my mistake"** button on wrong answers that points back to the relevant part of the notes.

---

## How to Collaborate Without Conflicts

1. **Check [`shared/CONTRACTS.md`](./shared/CONTRACTS.md) first** so everyone uses the same JSON shapes for `Note`, `StudyMaterial`, `QuizQuestion`, and `QuizAttempt`.
2. **Work only inside your own `member-X-.../` folder** for your screen/module code.
3. **Use feature branches:**
   ```bash
   git checkout -b member-1/notes-library
   ```
4. **Never commit `.env` or API keys** (already listed in `.gitignore`).
5. Once each module works with mock/shared data, connect all 5 screens inside [`app/`](./app/README.md).
