# Member 1: Notes Library + Storage

**Owner:** `[Add Member 1 Name]`  
**Screen:** Screen 1 — Notes Library  
**Shared Contract:** See [`../shared/CONTRACTS.md`](../shared/CONTRACTS.md) (`Note`, `Profile`, `StorageKeys`)

---

## What This Module Owns
1. **Student Profile:** Single-user profile name input/display (persisted).
2. **Add Notes:**
   - Upload a note file (`.md`, `.txt`)
   - Paste raw text directly with title and subject
   - Preload or easily import the 3 sample notes (`notes_computer_networks.md`, `notes_dbms.md`, `notes_operating_systems.md`) from `data/`
3. **List & Manage Notes:**
   - Display each note's **title**, **subject**, and **date**
   - Actions per note: **Study** (opens Member 2), **Take Quiz** (opens Member 3), **Delete**
4. **Persistence Layer:**
   - Save and load notes, profile, and attempts so everything persists across page refreshes.

## Done When
- All three sample notes appear in the list.
- Pasting text and uploading a file both create persisted notes.
- Deleting a note removes it from storage and UI.
- Refreshing the page preserves all notes and profile info.

---
*Keep all code for this module inside `member-1-notes-library/`.*
