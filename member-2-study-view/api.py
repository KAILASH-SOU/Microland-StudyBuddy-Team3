"""FastAPI backend for Member 2 – Study View.

Run with:
    python member-2-study-view/api.py
or:
    uvicorn api:app --app-dir member-2-study-view --port 8002 --reload
"""

import os
import sys
from pathlib import Path
from typing import Any, Dict, Optional

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

MODULE_DIR = Path(__file__).resolve().parent
if str(MODULE_DIR) not in sys.path:
    sys.path.insert(0, str(MODULE_DIR))

from models import EmptyNoteError, LLMServiceError, NoteTooLongError, ValidationError
from note_loader import create_pasted_note, load_sample_notes
from study_service import (
    generate_flashcards,
    generate_summary_and_concepts,
    get_cached_study_material,
)

app = FastAPI(
    title="StudyBuddy – Member 2 Study View API",
    version="1.0.0",
)


class NotePayload(BaseModel):
    id: str = ""
    title: str = ""
    subject: str = ""
    content: str = ""
    sourceType: str = "text"
    createdAt: str = ""


class StudyRequest(BaseModel):
    note: Optional[NotePayload] = None
    title: str = ""
    subject: str = ""
    content: str = ""
    forceRefresh: bool = Field(default=False)


def _resolve_note(req: StudyRequest) -> Dict[str, Any]:
    if req.note is not None:
        return req.note.model_dump()
    return create_pasted_note(title=req.title, subject=req.subject, content=req.content)


def _raise_http_error(exc: Exception) -> None:
    if isinstance(exc, (EmptyNoteError, NoteTooLongError, ValueError)):
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if isinstance(exc, ValidationError):
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if isinstance(exc, LLMServiceError):
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    raise HTTPException(status_code=500, detail=f"Unexpected error: {exc}") from exc


@app.get("/health")
def health() -> Dict[str, str]:
    return {"status": "ok", "module": "member-2-study-view"}


@app.get("/notes/samples")
def get_sample_notes() -> Dict[str, Any]:
    return {"notes": load_sample_notes()}


@app.post("/study/cached")
def get_cached(req: StudyRequest) -> Dict[str, Any]:
    try:
        note = _resolve_note(req)
        material = get_cached_study_material(note)
        return {"material": material}
    except Exception as exc:
        _raise_http_error(exc)


@app.post("/study/summary")
def create_summary(req: StudyRequest) -> Dict[str, Any]:
    try:
        note = _resolve_note(req)
        material = generate_summary_and_concepts(note, force_refresh=req.forceRefresh)
        return {"material": material}
    except Exception as exc:
        _raise_http_error(exc)


@app.post("/study/flashcards")
def create_flashcards(req: StudyRequest) -> Dict[str, Any]:
    try:
        note = _resolve_note(req)
        material = generate_flashcards(note, force_refresh=req.forceRefresh)
        return {"material": material}
    except Exception as exc:
        _raise_http_error(exc)


if __name__ == "__main__":
    import uvicorn

    port = int(os.environ.get("STUDY_VIEW_PORT", "8002"))
    uvicorn.run(app, host="127.0.0.1", port=port)
