"""Preflop hand strength as a percentile of all 1326 starting combos (0 = best)."""

from .preflop_chart import CHART

RANK_ORDER = "23456789TJQKA"


def _combos(cls: str) -> int:
    if len(cls) == 2:
        return 6
    return 4 if cls[2] == "s" else 12


def _percentiles() -> dict[str, float]:
    out, seen = {}, 0
    for cls in CHART:
        seen += _combos(cls)
        out[cls] = seen / 1326
    return out


PERCENTILE = _percentiles()


def hand_class(cards: tuple[str, ...] | list[str]) -> str:
    """('Kd', 'As') -> 'AKo'."""
    a, b = cards
    if RANK_ORDER.index(a[0]) < RANK_ORDER.index(b[0]):
        a, b = b, a
    if a[0] == b[0]:
        return a[0] + b[0]
    return a[0] + b[0] + ("s" if a[1] == b[1] else "o")


def percentile(cards: tuple[str, ...] | list[str]) -> float:
    """Share of combos at least as strong as this hand. AA is 6/1326, 32o is 1.0."""
    return PERCENTILE[hand_class(cards)]
