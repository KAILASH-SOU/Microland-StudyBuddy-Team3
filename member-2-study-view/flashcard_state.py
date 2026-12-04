"""Interactive flashcard deck state helper (1 card at a time)."""

import random
from typing import Any, Dict, List, Optional


class FlashcardDeckState:
    """Manages card index, answer reveal state, navigation, and shuffle."""

    def __init__(self, cards: Optional[List[Dict[str, str]]] = None) -> None:
        self.cards: List[Dict[str, str]] = list(cards or [])
        self.index: int = 0
        self.revealed: bool = False

    @property
    def total(self) -> int:
        return len(self.cards)

    def current_card(self) -> Optional[Dict[str, str]]:
        if not self.cards:
            return None
        return self.cards[self.index]

    def reveal(self) -> None:
        if self.cards:
            self.revealed = True

    def toggle_reveal(self) -> bool:
        if not self.cards:
            return False
        self.revealed = not self.revealed
        return self.revealed

    def next_card(self) -> Optional[Dict[str, str]]:
        if not self.cards:
            return None
        if self.index < len(self.cards) - 1:
            self.index += 1
            self.revealed = False
        return self.current_card()

    def prev_card(self) -> Optional[Dict[str, str]]:
        if not self.cards:
            return None
        if self.index > 0:
            self.index -= 1
            self.revealed = False
        return self.current_card()

    def shuffle(self, seed: Optional[int] = None) -> None:
        if len(self.cards) <= 1:
            return
        rng = random.Random(seed)
        rng.shuffle(self.cards)
        self.index = 0
        self.revealed = False

    def progress_label(self) -> str:
        if not self.cards:
            return "Card 0 of 0"
        return f"Card {self.index + 1} of {len(self.cards)}"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "total": self.total,
            "index": self.index,
            "revealed": self.revealed,
            "progressLabel": self.progress_label(),
            "currentCard": self.current_card(),
        }
