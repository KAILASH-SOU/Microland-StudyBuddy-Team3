# StudyBuddy Unified App (`app/`)

This folder connects all 5 member modules into one working application without moving or duplicating module business logic:

1. **Screen 1** (`member-1-notes-library/`): Notes Library + SQLite persistence (`studybuddy.db`)
2. **Screen 2** (`member-2-study-view/`): AI Summary, Key Concepts & Flip-Style Flashcards
3. **Screen 3** (`member-3-quiz-engine/`): Quiz Setup, Strict Validation, 30s Timer & Grading
4. **Screen 4** (`member-4-results/`): Score Breakdown, Explanations & *"Explain my mistake"*
5. **Screen 5** (`member-5-progress-dashboard/`): Attempt History, Score Trend Chart & Weak Topics

## How to Run the Full App

### 1. Install dependencies
```bash
pip install -r app/requirements.txt
```

### 2. Start the unified FastAPI backend (port 8000)
```bash
uvicorn app.backend:app --reload --port 8000
```

### 3. Start the unified Streamlit web app
```bash
streamlit run app/main.py
```

## Run with Docker (One Command)

```bash
docker compose up --build
```
Then open: **http://localhost:8501**

*(Tip: Gemini API keys can be set in `.env` as `GEMINI_API_KEY=...` or typed directly into the sidebar/setup UI; Quiz Mode also works offline via Offline Demo Mode without a key.)*
