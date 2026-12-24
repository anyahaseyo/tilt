"""Monte Carlo equity against random opponent hands (spec §7.3 step 2)."""

import random

from treys import Card, Evaluator

from app.engine.cards import FULL_DECK

from .omaha import omaha_rank

_EVALUATOR = Evaluator()
_INT = {c: Card.new(c) for c in FULL_DECK}

# About 8-25 µs per sim (more opponents cost more), so this stays under ~50 ms.
# A fixed count (not a wall-clock cap) keeps decisions reproducible from a seed.
DEFAULT_SIMS = 1500


# An Omaha sim ranks every two-hole-card, three-board-card combination per player (60
# with four cards, 150 with six), so PLO runs fewer: a fifth as many with four cards.
PLO_SIM_DIVISOR = 5


def estimate_equity(
    hole: tuple[str, ...] | list[str],
    board: tuple[str, ...] | list[str],
    opponents: int,
    rng: random.Random,
    sims: int = DEFAULT_SIMS,
) -> float:
    """Share of the pot we expect to win at showdown against `opponents` random hands.

    Opponents get as many hole cards as we hold; with four, hands are ranked Omaha-style.
    """
    if opponents <= 0:
        return 1.0
    n = len(hole)
    omaha = n >= 4
    if omaha:
        pairs = n * (n - 1) // 2  # 6, 10 or 15
        sims = max(20, sims * 6 // (PLO_SIM_DIVISOR * pairs))
    mine = [_INT[c] for c in hole]
    known = [_INT[c] for c in board]
    used = set(hole) | set(board)
    deck = [_INT[c] for c in FULL_DECK if c not in used]
    missing = 5 - len(known)
    need = n * opponents + missing
    rank = omaha_rank if omaha else lambda h, b: _EVALUATOR.evaluate(b, h)
    score = 0.0
    for _ in range(sims):
        drawn = rng.sample(deck, need)
        full_board = known + drawn[:missing]
        me = rank(mine, full_board)
        best, ties = True, 1
        for k in range(opponents):
            j = missing + n * k
            them = rank(drawn[j : j + n], full_board)
            if them < me:
                best = False
                break
            if them == me:
                ties += 1
        if best:
            score += 1.0 / ties
    return score / sims


def equity_vs_hands(
    hole: tuple[str, ...] | list[str],
    board: tuple[str, ...] | list[str],
    others: list[tuple[str, ...]] | list[list[str]],
    rng: random.Random,
    sims: int = 300,
) -> float:
    """Share of the pot we win against these exact hands (e.g. ones shown at showdown),
    over runouts of the cards not yet on `board`. Exact when the board is complete."""
    if not others:
        return 1.0
    omaha = len(hole) >= 4
    rank = omaha_rank if omaha else lambda h, b: _EVALUATOR.evaluate(b, h)
    mine = [_INT[c] for c in hole]
    theirs = [[_INT[c] for c in o] for o in others]
    known = [_INT[c] for c in board]
    used = set(hole) | set(board) | {c for o in others for c in o}
    deck = [_INT[c] for c in FULL_DECK if c not in used]
    missing = 5 - len(known)
    if missing == 0:
        sims = 1
    elif omaha:
        sims = max(40, sims // PLO_SIM_DIVISOR)
    score = 0.0
    for _ in range(sims):
        full_board = known + rng.sample(deck, missing)
        me = rank(mine, full_board)
        ranks = [rank(t, full_board) for t in theirs]
        best = min(ranks)
        if me < best:
            score += 1.0
        elif me == best:
            score += 1.0 / (1 + ranks.count(best))
    return score / sims
