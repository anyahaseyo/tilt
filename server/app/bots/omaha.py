"""PLO helpers for bots: a preflop hand score, and Omaha hand evaluation with treys.

The 169-hand hold'em chart doesn't apply to Omaha hands (four, five or six cards), so
preflop strength is a simple points score (pairs, suitedness, connectedness, high
cards), turned into a percentile against a fixed, seeded sample of random hands of the
same size.
"""

import bisect
import random
from functools import cache
from itertools import combinations

from treys import Evaluator

from app.engine.cards import FULL_DECK

RANK_VALUE = {r: i + 2 for i, r in enumerate("23456789TJQKA")}
_SAMPLE_SIZE = 20_000


def plo_score(cards: tuple[str, ...] | list[str]) -> float:
    """Higher is better. Rewards pairs, two-card suits (aces most), and connected ranks."""
    ranks = sorted((RANK_VALUE[c[0]] for c in cards), reverse=True)
    score = sum(sorted(ranks, reverse=True)[:4]) / 4  # high cards (the best four)

    counts = {r: ranks.count(r) for r in set(ranks)}
    for rank, n in counts.items():
        if n == 2:
            score += rank * 1.5 + (8 if rank == 14 else 0)
        elif n >= 3:
            score -= 6  # trips in hand kill your own outs

    suits: dict[str, list[int]] = {}
    for c in cards:
        suits.setdefault(c[1], []).append(RANK_VALUE[c[0]])
    for suited in suits.values():
        if len(suited) == 2:
            score += 4 + max(suited) / 3 + (3 if 14 in suited else 0)
        elif len(suited) == 3:
            score += 2
        elif len(suited) >= 4:
            score -= 4

    distinct = sorted(set(ranks), reverse=True)
    for hi, lo in zip(distinct, distinct[1:]):
        gap = hi - lo
        if gap <= 3:
            score += (4 - gap) * 1.5
    return score


@cache
def _sample_scores(n: int) -> list[float]:
    rng = random.Random(4)  # fixed: the same distribution every run
    return sorted(plo_score(rng.sample(FULL_DECK, n)) for _ in range(_SAMPLE_SIZE))


def plo_percentile(cards: tuple[str, ...] | list[str]) -> float:
    """Share of random hands of the same size at least as strong. Like the hold'em chart:
    0 is best."""
    scores = _sample_scores(len(cards))
    better_or_equal = _SAMPLE_SIZE - bisect.bisect_left(scores, plo_score(cards))
    return max(1, better_or_equal) / _SAMPLE_SIZE


_EVALUATOR = Evaluator()
_HOLE_PAIRS = {n: list(combinations(range(n), 2)) for n in (4, 5, 6)}
_BOARD_TRIPLES = {n: list(combinations(range(n), 3)) for n in (3, 4, 5)}


def omaha_rank(hole: list[int], board: list[int]) -> int:
    """Best Omaha hand (exactly two hole cards and three board cards). Lower is better."""
    best = 10**9
    evaluate = _EVALUATOR.evaluate
    for a, b in _HOLE_PAIRS[len(hole)]:
        pair = [hole[a], hole[b]]
        for i, j, k in _BOARD_TRIPLES[len(board)]:
            rank = evaluate([board[i], board[j], board[k]], pair)
            if rank < best:
                best = rank
    return best
