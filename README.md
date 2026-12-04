# StudyBuddy — AI Revision & Quiz Coach (Team 3)

**StudyBuddy** is a modular, full-stack AI study assistant where students organize study notes, generate AI summaries and flashcards, take timed note-grounded quizzes, review topic-level explanations, and track mastery over time.

Built by a 5-member team, each screen and service lives inside its own isolated `member-X-.../` folder and is connected cleanly through a unified FastAPI + Streamlit shell in [`app/`](./app/README.md).

---

## High-Level System Architecture

```mermaid
flowchart TB
    User["Student Browser<br/>http://localhost:8501"] --> UI["Unified Streamlit UI<br/>app/main.py (Port 8501)"]

    subgraph Frontend ["Frontend Layer (Streamlit)"]
        UI --> Sidebar["Global Sidebar<br/>• Student Profile & Target Notes<br/>• AI Provider / Model / Key Setup<br/>• Live /models Discovery"]
        UI --> S1["1. Notes Library<br/>member-1-notes-library/notes_library.py"]
        UI --> S2["2. Study View<br/>member-2-study-view/streamlit_app.py"]
        UI --> S3["3. Quiz Setup & Runner<br/>member-3-quiz-engine/quiz_ui.py"]
        UI --> S4["4. Results Review<br/>member-4-results/results_view.py"]
        UI --> S5["5. Progress Dashboard<br/>member-5-progress-dashboard/frontend/pages/5_progress_dashboard.py"]
    end

    UI --> Loader["Dynamic Module Loader<br/>app/module_loader.py<br/>(Package isolation + mtime hot-reload)"]
    UI -->|HTTP JSON| API["Unified FastAPI Backend<br/>app/backend.py (Port 8000)"]

    subgraph Backend ["API & Business Logic Layer (FastAPI)"]
        API --> R0["App Config Router<br/>/api/app/health, /llm-config, /models"]
        API --> R2["Member 2 Router<br/>/health, /notes/samples, /study/*"]
        API --> R3["Member 3 Router (/api/quiz)<br/>/generate, /grade, /attempts/{id}"]
        API --> R5["Member 5 Router (/api)<br/>/attempts, /progress, /progress/seed"]
    end

    R2 --> M2Adapter["Study View LLM Adapter<br/>member-2-study-view/llm_adapter.py"]
    R3 --> M3Engine["Quiz Pipeline & Strict Validator<br/>quiz_generator.py + quiz_validator.py + quiz_grader.py"]
    M3Engine --> M3Client["Multi-Provider LLM Client<br/>member-3-quiz-engine/llm_client.py"]
    M3Engine -.->|No API key fallback| Offline["Deterministic Offline Quiz<br/>offline_fallback.py"]

    M2Adapter -->|REST HTTPS| LLM["External AI Providers<br/>Groq · OpenAI · Google Gemini · Custom OpenAI-Compatible"]
    M3Client -->|REST HTTPS| LLM

    subgraph Storage ["Persistence Layer"]
        S1 --> SQLite[("SQLite DB<br/>member-1-notes-library/studybuddy.db<br/>(notes, profile, metadata,<br/>study_materials, quiz_attempts)")]
        R5 --> JSONStore[("JSON Attempt Log<br/>member-5-progress-dashboard/backend/attempts.json<br/>(chronological scores + topic breakdown)")]
        M3ServerMem[("In-Memory Quiz Store<br/>Private answer keys & refresh recovery")]
    end

    R3 --> M3ServerMem
    R3 -->|Persist completed attempt| R5
```

---

## Repository Structure

```text
Microland-StudyBuddy-Team3/
├── README.md                          # Complete architecture & setup guide
├── Dockerfile                         # Single-container build (FastAPI + Streamlit)
├── docker-compose.yml                 # One-command container orchestration
├── docker-entrypoint.sh               # Launches uvicorn (8000) + streamlit (8501)
├── shared/
│   └── CONTRACTS.md                   # Shared JSON contracts across all 5 modules
├── data/
│   └── P3_StudyBuddy_Data/            # 3 sample Markdown notes + sample_quiz_format.json
├── app/                               # Unified integration shell
│   ├── main.py                        # 5-screen Streamlit entrypoint + sidebar AI & profile config
│   ├── backend.py                     # Unified FastAPI server mounting Member 2, 3, and 5 APIs
│   ├── module_loader.py               # Hyphenated-folder loader with collision isolation & reload
│   ├── profile_helpers.py             # Student profile + target note count + batch note helpers
│   ├── requirements.txt               # Full application Python dependencies
│   └── tests/
│       └── test_app_integration.py    # End-to-end Member 1 -> 3 -> 4 -> 5 integration tests
├── member-1-notes-library/            # Screen 1: Notes CRUD, profile, SQLite storage
├── member-2-study-view/               # Screen 2: AI summary, key concepts, 8+ flashcards
├── member-3-quiz-engine/              # Screen 3: Prompt builder, LLM client, validator, timer, grader
├── member-4-results/                  # Screen 4: Score summary, topic scores, Explain My Mistake
└── member-5-progress-dashboard/       # Screen 5: Trend charts, weak topic analytics, history table
```

---

## Core Architectural Components

### 1. Unified Integration Shell (`app/`)
Each member developed independently inside hyphenated directories (which Python cannot directly import as standard packages). Rather than moving or rewriting working team modules:
- **[`app/module_loader.py`](./app/module_loader.py)** maps hyphenated folders to isolated Python namespaces (for example `member3_quiz_engine` for Member 3, and explicit file-module names like `member2_api`, `member2_streamlit_app`, `member4_results_view`, `member5_progress_page`) and performs source `mtime` checks so edits hot-reload cleanly in Streamlit.
- **[`app/backend.py`](./app/backend.py)** mounts Member 2's FastAPI router, Member 3's `/api/quiz` `APIRouter`, and Member 5's `/api` router into one FastAPI process on port `8000`. It also exposes `/api/app/health`, `/api/app/llm-config`, `/api/app/gemini-key` (backwards-compatible), and `/api/app/models`.
- **[`app/main.py`](./app/main.py)** renders one cohesive 5-screen Streamlit app on port `8501`, shares selected notes and completed attempts across screens via session state, and falls back directly to local Python execution if the FastAPI backend is offline.
- **[`app/profile_helpers.py`](./app/profile_helpers.py)** extends Member 1's SQLite `metadata` table to persist `target_notes`, `profile_created`, and batch note creation (`add_multiple_notes`).

---

### 2. Multi-Provider AI Layer & Single Sidebar Configuration
Users enter their **AI Provider**, **Model Name**, and **API Key** once in the Streamlit sidebar:
- **Supported providers:** Auto-detect from key prefix (`gsk_` → Groq, `sk-` → OpenAI, `AIza` → Google Gemini), explicit provider selection, or **Custom (OpenAI-compatible)** (where **Custom API Base URL** is shown for OpenRouter, Together AI, Ollama, or proxy servers).
- **Live model discovery:** Clicking **Save AI Settings** calls `POST /api/app/models` → `list_available_models()`, querying the provider's `/models` endpoint so users can pick active chat models enabled for their key.
- **Automatic `404` fallback:** Both [`member-3-quiz-engine/llm_client.py`](./member-3-quiz-engine/llm_client.py) and [`member-2-study-view/llm_adapter.py`](./member-2-study-view/llm_adapter.py) detect `404` model errors, recover automatically using live `/models` when using a default model, or display available models when an explicit model name is invalid.
- **No-key fallback:** StudyBuddy supports deterministic **Offline Demo Mode** in Quiz Setup so quizzes work even without an external API key.

---

### 3. Screen-by-Screen Module Breakdown

| Screen | Owner Folder | Responsibilities & Key Files |
| :--- | :--- | :--- |
| **1. Notes Library** | `member-1-notes-library/` | Stores student profile, metadata, notes, study caches, and attempt snapshots in SQLite (`studybuddy.db`). Seeds 3 sample notes (`Computer Networks`, `DBMS`, `Operating Systems`) from `data/P3_StudyBuddy_Data/`. Key files: `database.py`, `notes_library.py`. |
| **2. Study View** | `member-2-study-view/` | Produces structured AI summary, key concepts, and 8+ interactive flip-style flashcards (`study_service.py`, `validator.py`, `flashcard_state.py`, `llm_adapter.py`, `api.py`, `streamlit_app.py`). |
| **3. Quiz Engine** | `member-3-quiz-engine/` | Handles setup (5–10 questions, Easy/Medium/Hard, MCQ or True/False, 10–120s timer), strict prompting (`prompt_builder.py`), 1-retry malformed JSON / grounding repair (`quiz_generator.py`), strict validation (`quiz_validator.py`), sanitization & timer locking (`quiz_runner.py`), grading (`quiz_grader.py`), and FastAPI routes (`quiz_api.py`). |
| **4. Results** | `member-4-results/` | Verifies topic totals equal total score, displays overall percentage, topic breakdown, per-question feedback, and **"Explain my mistake"** note-evidence excerpts (`results_view.py`). |
| **5. Progress Dashboard** | `member-5-progress-dashboard/` | Persists quiz attempts (`attempts.json`), calculates chronological score trends and topic accuracy (flagging `< 60%` as **Needs Work**), and renders interactive Altair charts + subject filters (`backend/progress_service.py`, `backend/schemas.py`, `frontend/pages/5_progress_dashboard.py`). |

---

## Quiz Integrity & Validation Pipeline

1. **Pre-generation check (`_validate_request_inputs`):** Rejects empty/tiny notes (`INSUFFICIENT_SOURCE`) and invalid counts/types before calling any LLM.
2. **Strict JSON validation (`quiz_validator.py`):**
   - Verifies exact question count, unique `question_id`s, non-duplicate question stems (<= 85% word overlap), valid options (`["True", "False"]` for True/False, 4 unique options for MCQ), `correct_answer in options`, non-empty `topic` and `explanation`, and verbatim `source_evidence` present in the note (including Markdown-stripped matching for `**bold**`/`__`/`code` quotes).
3. **Bounded single retry (`generate_quiz`):** If validation or JSON parsing fails, feeds exact validation errors into `build_repair_prompt()` once before surfacing a clear, crash-free error.
4. **Answer-key privacy (`sanitize_quiz_for_client`):** Correct answers, explanations, and evidence never leave the server during an active quiz; grading happens via `POST /api/quiz/grade` (or local `build_quiz_attempt`), and completed attempts remain recoverable across browser reloads via `?attempt_id=...`.

---

## Unified API Endpoints (`app/backend.py` — Port `8000`)

| Endpoint | Method | Module | Purpose |
| :--- | :--- | :--- | :--- |
| `/api/app/health` | `GET` | `app` | Health check + active provider/model status |
| `/api/app/llm-config` | `POST` | `app` | Update active provider, model, base URL, and API key |
| `/api/app/models` | `POST` | `app` | Discover chat models available for the provided API key |
| `/notes/samples`, `/study/cached`, `/study/summary`, `/study/flashcards` | `GET` / `POST` | Member 2 | Sample notes, cached material, AI summary, and flashcards |
| `/api/quiz/health`, `/api/quiz/generate`, `/api/quiz/grade`, `/api/quiz/attempts/{attempt_id}` | `GET` / `POST` | Member 3 | Generate validated quiz, grade answers, recover attempt |
| `/api/health`, `/api/attempts`, `/api/progress`, `/api/progress/seed` | `GET` / `POST` | Member 5 | Persist attempts, query progress analytics, seed demo data |

---

## Persistence & Runtime Data Locations

- **Student profile, target notes, study notes, and SQLite attempt backup:** `member-1-notes-library/studybuddy.db`
- **Attempt history & weak-topic analytics log:** `member-5-progress-dashboard/backend/attempts.json`
- Both files are created automatically at runtime and excluded from Git tracking via `.gitignore`.

---

## Quick Start

### Option 1: Docker (One Command)

```bash
docker compose up --build
```

Then open **http://localhost:8501** (Streamlit UI) and **http://localhost:8000/docs** (FastAPI interactive docs).
Inside the container, `docker-entrypoint.sh` starts Uvicorn on port `8000`, waits for `/api/app/health`, and launches Streamlit on port `8501`.

### Option 2: Run Locally (Python 3.12+)

1. **Install dependencies:**
   ```bash
   pip install -r app/requirements.txt
   ```
2. **Start the unified FastAPI backend (Terminal 1):**
   ```bash
   uvicorn app.backend:app --reload --port 8000
   ```
3. **Start the unified Streamlit app (Terminal 2):**
   ```bash
   streamlit run app/main.py
   ```
4. **Configure AI once in the sidebar:**
   Select your provider (or **Auto-detect from key**), paste your API key (Groq / OpenAI / Gemini / Custom), optionally enter or pick a live discovered model, and click **Save AI Settings**.

---

## Running Tests

Run the unified integration tests and Member 3 unit test suite:

```bash
python3 -m py_compile app/*.py member-2-study-view/*.py member-3-quiz-engine/*.py
python3 -m unittest discover -s app/tests -v
python3 -m unittest discover -s member-3-quiz-engine/tests -v
```
