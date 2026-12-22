"""Decks. All shuffling goes through an injected RNG so hands are reproducible."""

import random
from collections.abc import Iterable, Mapping

RANKS = "23456789TJQKA"
SUITS = "cdhs"
FULL_DECK: tuple[str, ...] = tuple(r + s for r in RANKS for s in SUITS)


def split_cards(cards: str) -> list[str]:
    """'AsKd' -> ['As', 'Kd']."""
    if len(cards) % 2:
        raise ValueError(f"bad card string {cards!r}")
    return [cards[i : i + 2] for i in range(0, len(cards), 2)]


class Deck:
    """A shuffled 52-card deck that the game draws hole cards, burns and boards from."""

    def __init__(self, rng: random.Random, cards: Iterable[str] = FULL_DECK) -> None:
        self._cards = list(cards)
        rng.shuffle(self._cards)

    def _draw(self, n: int) -> list[str]:
        if n > len(self._cards):
            raise RuntimeError("deck is empty")
        drawn, self._cards = self._cards[:n], self._cards[n:]
        return drawn

    def hole_cards(self, seat: int, n: int = 2) -> list[str]:
        return self._draw(n)

    def remaining(self) -> int:
        return len(self._cards)

    def burn(self) -> str:
        return self._draw(1)[0]

    def board(self, n: int) -> list[str]:
        return self._draw(n)


class RiggedDeck(Deck):
    """A deck with chosen hole cards and board, for tests.

    Seats and board cards not given are dealt from the remaining cards in a fixed order.
    """

    def __init__(self, holes: Mapping[int, str], board: str = "") -> None:
        self._holes = {seat: split_cards(cards) for seat, cards in holes.items()}
        self._board = split_cards(board)
        used = [c for cards in self._holes.values() for c in cards] + self._board
        if len(set(used)) != len(used) or not set(used) <= set(FULL_DECK):
            raise ValueError("rigged cards must be distinct, valid cards")
        self._cards = [c for c in FULL_DECK if c not in used]

    def hole_cards(self, seat: int, n: int = 2) -> list[str]:
        cards = self._holes.pop(seat, None) or self._draw(n)
        if len(cards) != n:
            raise ValueError(f"seat {seat} was rigged {len(cards)} cards, the game deals {n}")
        return cards

    def remaining(self) -> int:
        return len(self._cards) + len(self._board)

    def board(self, n: int) -> list[str]:
        take, self._board = self._board[:n], self._board[n:]
        return take + self._draw(n - len(take))
