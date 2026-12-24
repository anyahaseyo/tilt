"""Coach mode: after a hand, what a solid player would have done at each of my decisions.

The coach is the TAG archetype, calm, deciding from exactly the SeatView the player had
(CLAUDE.md rule 3: nothing hidden). Bots mix their actions with dice rolls, so the coach
decides several times and reports how often it picks each move. A player's move counts as
"agrees" when the coach picks the same kind of move at least a quarter of the time.
"""

import random
from collections import Counter
from typing import Any

from app.engine.types import Action, ActionKind, SeatView

from .decide import decide
from .equity import equity_vs_hands
from .personality import ARCHETYPES

COACH = ARCHETYPES["tag"]
TRIES = 12
AGREE_SHARE = 0.25
_GROUP = {
    ActionKind.FOLD: "fold",
    ActionKind.CHECK: "check",
    ActionKind.CALL: "call",
    ActionKind.BET: "bet/raise",
    ActionKind.RAISE: "bet/raise",
    ActionKind.ALL_IN: "bet/raise",
}
_FACTS = ("spot", "hand_top_pct", "equity_pct", "pot_odds_pct")


def coach_decision(view: SeatView, taken: Action, rng: random.Random, sims: int) -> dict[str, Any]:
    """The coach's read of one decision: its move mix, its reasoning, and a verdict."""
    advice, picks = _advise(view, rng, sims)
    mine = _GROUP[taken.kind]
    return {
        "street": view.street,
        "board": list(view.board),
        "pot": view.pot,
        "to_call": view.to_call,
        "you": {"kind": taken.kind.value, "amount": taken.amount},
        "coach": advice,
        "agrees": picks[mine] / TRIES >= AGREE_SHARE,
    }


def coach_advice(view: SeatView, rng: random.Random, sims: int) -> dict[str, Any]:
    """What the coach would do now (a live hint), from the player's own view."""
    return _advise(view, rng, sims)[0]


def _advise(view: SeatView, rng: random.Random, sims: int) -> tuple[dict[str, Any], Counter[str]]:
    picks: Counter[str] = Counter()
    sizes: dict[str, list[int]] = {}
    reasons: dict[str, dict] = {}
    for _ in range(TRIES):
        trace: dict = {}
        action = decide(view, COACH, rng, sims=sims, trace=trace)
        group = _GROUP[action.kind]
        picks[group] += 1
        if group == "bet/raise":
            # An all-in carries no amount: it is the biggest raise allowed.
            size = view.max_raise if action.kind is ActionKind.ALL_IN and view.max_raise else action.amount
            sizes.setdefault(group, []).append(size)
        reasons.setdefault(group, trace)
    top = picks.most_common(1)[0][0]
    trace = reasons[top]
    advice = {
        "top": top,
        "mix": {g: round(n / TRIES, 2) for g, n in picks.most_common()},
        "size": round(sum(sizes[top]) / len(sizes[top])) if top in sizes else None,
        "reason": trace.get("reason"),
        **{k: trace[k] for k in _FACTS if k in trace},
    }
    return advice, picks


def coach_hand(
    decisions: list[tuple[SeatView, Action]],
    rng: random.Random,
    sims: int,
    shown: list[tuple[str, ...]] | None = None,
) -> list[dict[str, Any]]:
    """Notes on every decision. With `shown` (the hands opponents showed down, which the
    whole table saw), each note also gets hindsight: how my hand did against those cards."""
    notes = [coach_decision(view, action, rng, sims) for view, action in decisions]
    if shown:
        for note, (view, _) in zip(notes, decisions):
            note["hindsight_pct"] = round(100 * equity_vs_hands(view.my_hole_cards, view.board, shown, rng))
    return notes
