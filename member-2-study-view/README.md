# Member 2: Study View (AI Summary & Flashcards)

**Owner:** Member 2  
**Screen:** Screen 2 — Study View  
**Stack:** FastAPI + Streamlit  
**Shared Contract:** [`../shared/CONTRACTS.md`](../shared/CONTRACTS.md) (`Note`, `StudyMaterial`)

---

## Files in This Module

- `models.py` — `StudyMaterial`, `KeyConcept`, `Flashcard`, and error classes (`EmptyNoteError`, `NoteTooLongError`, `LLMServiceError`, `ValidationError`).
- `note_loader.py` — Loads the 3 sample Markdown notes (`data/` or `P3_StudyBuddy_Data.zip` fallback) and normalizes pasted notes.
- `prompts.py` — Grounded prompt templates for summary/concepts, `>= 8` flashcards, and JSON repair retries.
- `validator.py` — Input validation/truncation and strict LLM JSON output validation.
- `llm_adapter.py` — Reuses a shared LLM service (`shared.llm_service` / injected callable) when present, or calls Gemini REST API using `GEMINI_API_KEY` from `.env` / environment variables.
- `storage_adapter.py` — Caches `StudyMaterial` per `noteId` + `contentHash` (accepts Member 1 / `app/` storage callbacks or falls back to a local temp JSON file).
- `study_service.py` — Core functions `generate_summary_and_concepts`, `generate_flashcards`, and `get_cached_study_material`.
- `flashcard_state.py` — Single-card deck navigation state (`reveal`, `next_card`, `prev_card`, `shuffle`).
- `api.py` — FastAPI backend exposing `/health`, `/notes/samples`, `/study/cached`, `/study/summary`, and `/study/flashcards`.
- `streamlit_app.py` — Streamlit Study View UI (`render_study_view`) backed by the FastAPI service.
- `requirements.txt` — Module dependencies (`fastapi`, `uvicorn`, `streamlit`, `requests`).
- `tests/test_study_view.py` — Automated `unittest` suite (including FastAPI `TestClient` tests).

## How to Run

1. Install dependencies (if not already installed):
   ```bash
   pip install -r member-2-study-view/requirements.txt
   ```
2. Set `GEMINI_API_KEY` in your environment or a local `.env` file (never commit `.env`):
   ```powershell
   $env:GEMINI_API_KEY="your_key_here"
   ```
3. Start the FastAPI backend (Terminal 1):
   ```bash
   python member-2-study-view/api.py
   ```
4. Start the Streamlit UI (Terminal 2):
   ```bash
   streamlit run member-2-study-view/streamlit_app.py
   ```

## How to Run Tests

```bash
python -m unittest discover -s member-2-study-view/tests -v
```
