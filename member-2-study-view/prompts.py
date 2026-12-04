"""Prompt templates for grounded Study View generation and JSON repair."""


def build_summary_prompt(title: str, subject: str, content: str) -> str:
    """Build a strict JSON prompt for AI summary and key concept extraction."""
    return f"""You are a precise study assistant.
Read ONLY the study note below and generate:
1. A concise, clear summary preserving the important technical terms from the note.
2. A list of key concepts with short, accurate explanations.

STRICT RULES:
- Use ONLY facts explicitly present in the study note. Do NOT add outside information.
- Preserve technical terms accurately as written in the note.
- Return ONLY valid JSON (no markdown fences, no commentary) matching this exact schema:
{{
  "summary": "2-4 sentence concise summary grounded strictly in the note.",
  "keyConcepts": [
    {{
      "term": "Exact technical term or concept",
      "description": "Short 1-2 sentence explanation from the note."
    }}
  ]
}}

Note Title: {title}
Subject: {subject}

--- STUDY NOTE START ---
{content}
--- STUDY NOTE END ---
"""


def build_flashcards_prompt(
    title: str,
    subject: str,
    content: str,
    min_cards: int = 8,
) -> str:
    """Build a strict JSON prompt for generating at least `min_cards` flashcards."""
    return f"""You are a precise study assistant.
Read ONLY the study note below and create at least {min_cards} high-quality study flashcards.

STRICT RULES:
- Generate AT LEAST {min_cards} flashcards (8 to 12 cards).
- Every question ("front") and answer ("back") MUST be directly answerable from the study note.
- Do NOT invent facts outside the note.
- Each card must include a short "topic" tag based on the section/topic in the note.
- Return ONLY valid JSON (no markdown fences, no commentary) matching this exact schema:
{{
  "flashcards": [
    {{
      "id": "fc-1",
      "front": "Clear study question",
      "back": "Concise, accurate answer from the note",
      "topic": "Section or topic name"
    }}
  ]
}}

Note Title: {title}
Subject: {subject}

--- STUDY NOTE START ---
{content}
--- STUDY NOTE END ---
"""


def build_repair_prompt(original_prompt: str, bad_output: str, error_reason: str) -> str:
    """Build a corrective prompt when the first LLM response failed validation."""
    snippet = (bad_output or "")[:1500]
    return f"""Your previous response failed validation.
Validation error: {error_reason}

Fix your output and return ONLY valid JSON that satisfies the exact schema and rules below.
Do not include markdown fences or extra explanation.

Previous invalid output (truncated):
{snippet}

Original instructions:
{original_prompt}
"""
