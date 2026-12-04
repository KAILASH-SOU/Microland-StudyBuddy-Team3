"""Core Study View orchestration: caching, LLM calls, retry, validation."""

from typing import Any, Callable, Dict, Optional

try:
    from .llm_adapter import generate_raw_response
    from .models import MIN_FLASHCARDS, ValidationError
    from .prompts import (
        build_flashcards_prompt,
        build_repair_prompt,
        build_summary_prompt,
    )
    from .storage_adapter import FileStudyMaterialStorage, StudyMaterialStorage
    from .validator import (
        parse_json_response,
        prepare_note_input,
        validate_flashcards_payload,
        validate_summary_payload,
    )
except ImportError:
    from llm_adapter import generate_raw_response
    from models import MIN_FLASHCARDS, ValidationError
    from prompts import (
        build_flashcards_prompt,
        build_repair_prompt,
        build_summary_prompt,
    )
    from storage_adapter import FileStudyMaterialStorage, StudyMaterialStorage
    from validator import (
        parse_json_response,
        prepare_note_input,
        validate_flashcards_payload,
        validate_summary_payload,
    )


def _get_storage(storage: Optional[StudyMaterialStorage]) -> StudyMaterialStorage:
    return storage if storage is not None else FileStudyMaterialStorage()


def _load_matching_record(
    store: StudyMaterialStorage,
    note_id: str,
    content_hash: str,
) -> Dict[str, Any]:
    """Return existing cached record only if its note content hash matches."""
    existing = store.get(note_id)
    if not isinstance(existing, dict):
        return {"noteId": note_id, "contentHash": content_hash, "summary": "", "keyConcepts": [], "flashcards": []}
    if existing.get("contentHash") != content_hash:
        return {"noteId": note_id, "contentHash": content_hash, "summary": "", "keyConcepts": [], "flashcards": []}
    return {
        "noteId": note_id,
        "contentHash": content_hash,
        "summary": existing.get("summary", ""),
        "keyConcepts": existing.get("keyConcepts", []),
        "flashcards": existing.get("flashcards", []),
    }


def _to_public_contract(record: Dict[str, Any], from_cache: bool, was_truncated: bool) -> Dict[str, Any]:
    """Format output strictly per shared/CONTRACTS.md plus lightweight UI flags."""
    return {
        "noteId": record["noteId"],
        "summary": record.get("summary", ""),
        "keyConcepts": record.get("keyConcepts", []),
        "flashcards": record.get("flashcards", []),
        "fromCache": from_cache,
        "wasTruncated": was_truncated,
    }


def _call_and_validate_with_retry(
    prompt: str,
    validator_fn: Callable[[Dict[str, Any]], Any],
    llm_client: Optional[Callable[[str], Any]] = None,
    max_retries: int = 1,
) -> Any:
    """Call the LLM, validate JSON output, and perform a repair retry on failure."""
    current_prompt = prompt
    last_error: Optional[Exception] = None

    for attempt in range(max_retries + 1):
        raw_text = generate_raw_response(current_prompt, llm_client=llm_client)
        try:
            parsed = parse_json_response(raw_text)
            return validator_fn(parsed)
        except ValidationError as exc:
            last_error = exc
            if attempt >= max_retries:
                break
            current_prompt = build_repair_prompt(prompt, raw_text, str(exc))

    raise ValidationError(
        f"AI returned invalid output after {max_retries + 1} attempts: {last_error}"
    )


def get_cached_study_material(
    note: Dict[str, Any],
    storage: Optional[StudyMaterialStorage] = None,
) -> Optional[Dict[str, Any]]:
    """Return cached StudyMaterial for `note` if present and matching content."""
    prepared = prepare_note_input(note)
    store = _get_storage(storage)
    existing = store.get(prepared["id"])
    if not isinstance(existing, dict):
        return None
    if existing.get("contentHash") != prepared["contentHash"]:
        return None
    return _to_public_contract(existing, from_cache=True, was_truncated=prepared["wasTruncated"])


def generate_summary_and_concepts(
    note: Dict[str, Any],
    force_refresh: bool = False,
    llm_client: Optional[Callable[[str], Any]] = None,
    storage: Optional[StudyMaterialStorage] = None,
) -> Dict[str, Any]:
    """Generate (or return cached) AI summary and key concepts for `note`."""
    prepared = prepare_note_input(note)
    store = _get_storage(storage)
    record = _load_matching_record(store, prepared["id"], prepared["contentHash"])

    if not force_refresh and record["summary"] and record["keyConcepts"]:
        return _to_public_contract(record, from_cache=True, was_truncated=prepared["wasTruncated"])

    prompt = build_summary_prompt(prepared["title"], prepared["subject"], prepared["content"])
    validated = _call_and_validate_with_retry(
        prompt,
        validate_summary_payload,
        llm_client=llm_client,
        max_retries=1,
    )

    record["summary"] = validated["summary"]
    record["keyConcepts"] = validated["keyConcepts"]
    store.save(prepared["id"], record)

    return _to_public_contract(record, from_cache=False, was_truncated=prepared["wasTruncated"])


def generate_flashcards(
    note: Dict[str, Any],
    min_cards: int = MIN_FLASHCARDS,
    force_refresh: bool = False,
    llm_client: Optional[Callable[[str], Any]] = None,
    storage: Optional[StudyMaterialStorage] = None,
) -> Dict[str, Any]:
    """Generate (or return cached) >= 8 validated flashcards for `note`."""
    prepared = prepare_note_input(note)
    store = _get_storage(storage)
    record = _load_matching_record(store, prepared["id"], prepared["contentHash"])

    if not force_refresh and len(record["flashcards"]) >= min_cards:
        return _to_public_contract(record, from_cache=True, was_truncated=prepared["wasTruncated"])

    prompt = build_flashcards_prompt(
        prepared["title"],
        prepared["subject"],
        prepared["content"],
        min_cards=min_cards,
    )
    cards = _call_and_validate_with_retry(
        prompt,
        lambda data: validate_flashcards_payload(data, min_cards=min_cards),
        llm_client=llm_client,
        max_retries=1,
    )

    record["flashcards"] = cards
    store.save(prepared["id"], record)

    return _to_public_contract(record, from_cache=False, was_truncated=prepared["wasTruncated"])
