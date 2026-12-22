"""Name a player's best hand from the cards they can see ("Two Pair, Kings and Sevens").

Hold'em uses any five of hole + board; Omaha uses exactly two hole cards and three board
cards. Before the flop (fewer than five cards known) the name covers what is there.
"""

from collections import Counter
from dataclasses import dataclass
from itertools import combinations

from treys import Card, Evaluator

RANKS = "23456789TJQKA"
_VALUE = {r: i + 2 for i, r in enumerate(RANKS)}
_PLURAL = {
    "2": "Twos", "3": "Threes", "4": "Fours", "5": "Fives", "6": "Sixes", "7": "Sevens",
    "8": "Eights", "9": "Nines", "T": "Tens", "J": "Jacks", "Q": "Queens", "K": "Kings",
    "A": "Aces",
}
_SINGULAR = {
    "2": "Two", "3": "Three", "4": "Four", "5": "Five", "6": "Six", "7": "Seven",
    "8": "Eight", "9": "Nine", "T": "Ten", "J": "Jack", "Q": "Queen", "K": "King", "A": "Ace",
}
_EVALUATOR = Evaluator()


@dataclass(frozen=True)
class BestHand:
    name: str  # "Full House, Kings full of Sevens"
    category: str  # "full_house": a stable key clients can style by
    cards: tuple[str, ...]  # the cards that make it (up to five)

    def to_dict(self) -> dict:
        return {"name": self.name, "category": self.category, "cards": list(self.cards)}


def best_hand(hole: tuple[str, ...] | list[str], board: tuple[str, ...] | list[str]) -> BestHand | None:
    """The best hand `hole` makes with `board`, or None with no hole cards."""
    hole, board = list(hole), list(board)
    if not hole:
        return None
    omaha = len(hole) >= 4  # every PLO variant plays exactly two hole cards
    if len(board) < 3:
        # No five-card hand yet: describe the cards there are (Omaha plays two of its own).
        return _describe(_best_partial(hole, omaha))
    best = min(_fives(hole, board, omaha), key=_score)
    return _describe(best)


def hand_rank(hole: tuple[str, ...] | list[str], board: tuple[str, ...] | list[str]) -> int:
    """How strong `hole` is with a board of 3+ cards, for comparing hands. Lower is better."""
    hole, board = list(hole), list(board)
    return min(_score(five) for five in _fives(hole, board, len(hole) >= 4))


def _fives(hole: list[str], board: list[str], omaha: bool):
    if omaha:
        return (list(h) + list(b) for h in combinations(hole, 2) for b in combinations(board, 3))
    return (list(c) for c in combinations(hole + board, 5))


def _score(five: list[str]) -> int:
    return _EVALUATOR.evaluate([], [Card.new(c) for c in five])


def _best_partial(hole: list[str], omaha: bool) -> list[str]:
    if not omaha:
        return hole
    # Two of four: a pair beats the highest two cards.
    pairs = [list(p) for p in combinations(hole, 2) if p[0][0] == p[1][0]]
    if pairs:
        return max(pairs, key=lambda p: _VALUE[p[0][0]])
    return sorted(hole, key=lambda c: _VALUE[c[0]], reverse=True)[:2]


def _straight_high(values: list[int]) -> int | None:
    distinct = sorted(set(values))
    if len(distinct) != 5:
        return None
    if distinct[-1] - distinct[0] == 4:
        return distinct[-1]
    if distinct == [2, 3, 4, 5, 14]:
        return 5  # the wheel
    return None


def _describe(cards: list[str]) -> BestHand:
    by_rank = Counter(c[0] for c in cards)
    groups = sorted(by_rank.items(), key=lambda kv: (kv[1], _VALUE[kv[0]]), reverse=True)
    top, top_n = groups[0]
    values = [_VALUE[c[0]] for c in cards]
    five = len(cards) == 5
    flush = five and len({c[1] for c in cards}) == 1
    straight = _straight_high(values) if five else None
    high_name = lambda v: _SINGULAR[RANKS[v - 2]]  # noqa: E731

    # Order cards for display: the made part first, then kickers high to low.
    order = {rank: i for i, (rank, _) in enumerate(groups)}
    shown = tuple(sorted(cards, key=lambda c: (order[c[0]], -_VALUE[c[0]])))

    if straight and flush:
        if straight == 14:
            return BestHand("Royal Flush", "royal_flush", shown)
        return BestHand(f"Straight Flush, {high_name(straight)} high", "straight_flush", shown)
    if top_n == 4:
        return BestHand(f"Four of a Kind, {_PLURAL[top]}", "four_of_a_kind", shown)
    if top_n == 3 and len(groups) > 1 and groups[1][1] >= 2:
        return BestHand(f"Full House, {_PLURAL[top]} full of {_PLURAL[groups[1][0]]}", "full_house", shown)
    if flush:
        return BestHand(f"Flush, {high_name(max(values))} high", "flush", shown)
    if straight:
        return BestHand(f"Straight, {high_name(straight)} high", "straight", shown)
    if top_n == 3:
        return BestHand(f"Three of a Kind, {_PLURAL[top]}", "three_of_a_kind", shown)
    if top_n == 2 and len(groups) > 1 and groups[1][1] == 2:
        return BestHand(f"Two Pair, {_PLURAL[top]} and {_PLURAL[groups[1][0]]}", "two_pair", shown)
    if top_n == 2:
        return BestHand(f"Pair of {_PLURAL[top]}", "pair", shown)
    return BestHand(f"{_SINGULAR[top]} High", "high_card", shown)
