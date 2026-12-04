# App Shell (`app/`)

This folder is the thin integration layer that connects the 5 member modules into one unified web application:

1. **Navigation / Header**: Shows the student's profile name and links to the main views (`Notes Library`, `Progress Dashboard`).
2. **Routing / Screen Switching**:
   - **Screen 1** (`member-1-notes-library/`): Notes Library -> select a note to **Study** or **Take Quiz**
   - **Screen 2** (`member-2-study-view/`): Study View for the selected note
   - **Screen 3** (`member-3-quiz-engine/`): Quiz Setup & Active Quiz for the selected note
   - **Screen 4** (`member-4-results/`): Results immediately after finishing a quiz
   - **Screen 5** (`member-5-progress-dashboard/`): Progress Dashboard across all saved attempts

> **Rule:** Keep business logic inside each `member-X-.../` folder. `app/` should only wire routes, shared state/storage, and layout together.
