# Member 2: Study View (AI Summary & Flashcards)

**Owner:** `[Add Member 2 Name]`  
**Screen:** Screen 2 — Study View  
**Shared Contract:** See [`../shared/CONTRACTS.md`](../shared/CONTRACTS.md) (`Note`, `StudyMaterial`)

---

## What This Module Owns
1. **AI Summary:** Concise, clear summary generated strictly from the selected note's content.
2. **Key Concepts:** Structured list of core terms and short explanations extracted from the note.
3. **Flip-Style Flashcards:**
   - Interactive front/back flip cards (click or keyboard flip)
   - Navigation (Previous / Next / Shuffle / Card counter)
   - **At least 8 flashcards** drawn from the selected note
4. **Structured LLM Output + Validation:**
   - Request JSON matching `StudyMaterial`
   - Validate before rendering; handle malformed output with retry or a clear error message (never crash).

## Done When
- Selecting any note displays its AI summary, key concepts, and **at least 8 flip-style flashcards** generated from that note.
- Malformed AI output is caught gracefully.

---
*Keep all code for this module inside `member-2-study-view/`.*
