"""Monte Carlo equity against random opponent hands (spec §7.3 step 2)."""

import random

from treys import Card, Evaluator

from app.engine.cards import FULL_DECK

_EVALUATOR = Evaluator()
_INT = {c: Card.new(c) for c in FULL_DECK}

# About 8-25 µs per sim (more opponents cost more), so this stays under ~50 ms.
# A fixed count (not a wall-clock cap) keeps decisions reproducible from a seed.
DEFAULT_SIMS = 1500


def estimate_equity(
    hole: tuple[str, ...] | list[str],
    board: tuple[str, ...] | list[str],
    opponents: int,
    rng: random.Random,
    sims: int = DEFAULT_SIMS,
) -> float:
    """Share of the pot we expect to win at showdown against `opponents` random hands."""
    if opponents <= 0:
        return 1.0
    mine = [_INT[c] for c in hole]
    known = [_INT[c] for c in board]
    used = set(hole) | set(board)
    deck = [_INT[c] for c in FULL_DECK if c not in used]
    missing = 5 - len(known)
    need = 2 * opponents + missing
    evaluate = _EVALUATOR.evaluate
    score = 0.0
    for _ in range(sims):
        drawn = rng.sample(deck, need)
        full_board = known + drawn[:missing]
        me = evaluate(full_board, mine)
        best, ties = True, 1
        for k in range(opponents):
            j = missing + 2 * k
            them = evaluate(full_board, drawn[j : j + 2])
            if them < me:
                best = False
                break
            if them == me:
                ties += 1
        if best:
            score += 1.0 / ties
    return score / sims
