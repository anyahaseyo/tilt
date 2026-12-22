"""The bot decision function (spec §7.3), without mood for now.

decide() sees only the bot's SeatView, like any human seat (CLAUDE.md rule 3).
"""

import random

from app.engine.types import Action, ActionKind, SeatView

from .equity import DEFAULT_SIMS, estimate_equity
from .personality import Personality
from .omaha import plo_percentile
from .preflop import percentile

RAISES = (ActionKind.BET, ActionKind.RAISE, ActionKind.ALL_IN)
SHOVE_SHARE = 0.6  # a raise that commits this much of the stack goes all in


def decide(
    view: SeatView,
    personality: Personality,
    rng: random.Random,
    mood: object | None = None,  # Phase 4: mood modifiers are applied here
    sims: int = DEFAULT_SIMS,
) -> Action:
    if not view.legal_actions:
        raise ValueError("decide() called when the bot has no action")
    if view.street == "preflop":
        action = _preflop(view, personality, rng)
    else:
        action = _postflop(view, personality, rng, sims)
    return legalize(view, action)


# ---- preflop (step 1) ----


def _preflop(view: SeatView, p: Personality, rng: random.Random) -> Action:
    bb = view.big_blind
    cards = view.my_hole_cards
    pct = plo_percentile(cards) if len(cards) == 4 else percentile(cards)
    pos = _position_factor(view)
    vpip = _clamp01(p.vpip * pos)
    pfr = min(vpip, _clamp01(p.pfr * pos))
    three = min(pfr, _clamp01(p.three_bet * pos))
    log = [a for a in view.action_log_this_hand if a.street == "preflop"]
    raises = [a for a in log if a.kind in RAISES]
    committed_share = view.to_call / max(1, view.my_stack)

    if not raises:
        if pct <= pfr:
            limpers = sum(1 for a in log if a.kind is ActionKind.CALL)
            return _raise(view, round(bb * (rng.choice((2.5, 3.0)) + limpers)))
        if pct <= vpip:
            return Action.call() if view.to_call else Action.check()
        return _passive(view)

    last_to = max(a.amount for a in raises)
    if len(raises) == 1:  # facing an open
        if pct <= three or (pct <= vpip and rng.random() < p.bluff_rate * 0.3):
            mult = 3.0 if _in_position(view) else 3.5
            return _raise(view, round(last_to * mult))
        call_cut = three * 1.5 if committed_share > 0.4 else vpip * 0.75
        if pct <= call_cut:
            return Action.call()
        return _passive(view)

    # facing a 3-bet or more
    if pct <= three * 0.4:
        return _raise(view, round(last_to * 2.3))
    if pct <= three * 1.2:
        return Action.call()
    return _passive(view)


def _position_factor(view: SeatView) -> float:
    """Looser on the button, tighter up front. Averages about 1 around a full ring."""
    order = _postflop_order(view)
    n, i = len(order), order.index(view.my_seat)
    if n == 2:
        return 1.3 if view.my_seat == view.button else 1.0
    if i == 0:  # small blind
        return 0.85
    if i == 1:  # big blind
        return 1.0
    frac = (i - 2) / (n - 3) if n > 3 else 1.0
    return 0.75 + 0.55 * frac


# ---- postflop (steps 2-4) ----


def _postflop(view: SeatView, p: Personality, rng: random.Random, sims: int) -> Action:
    me = view.my_seat
    opponents = sum(1 for pl in view.players if pl.seat != me and pl.status in ("active", "all_in"))
    equity = estimate_equity(view.my_hole_cards, view.board, min(opponents, 5), rng, sims)
    strong_cut = max(0.45, 0.70 - 0.08 * (opponents - 1))
    fair_share = 1 / (opponents + 1)
    aggr = p.aggression / (1 + p.aggression)
    bluff = p.bluff_rate * (1.3 if _in_position(view) else 1.0) * (1.25 if _scary(view.board) else 1.0)

    street_log = [a for a in view.action_log_this_hand if a.street == view.street]
    bets = [a for a in street_log if a.kind in RAISES]
    aggressor = _preflop_aggressor(view)

    if not view.to_call:
        cbet_spot = view.street == "flop" and aggressor == me and not bets
        if equity >= strong_cut:
            go = rng.random() < aggr
        elif cbet_spot:
            go = rng.random() < p.cbet
        elif equity >= fair_share:
            go = rng.random() < aggr * 0.3
        else:
            go = rng.random() < bluff
        return _bet(view, p, rng) if go else Action.check()

    pot_odds = view.to_call / (view.pot + view.to_call)
    facing_cbet = (
        view.street == "flop" and len(bets) == 1 and bets[0].seat == aggressor and aggressor != me
    )
    if equity >= strong_cut:
        raise_p = aggr * (0.8 if equity >= 0.85 else 0.5)
        return _bet(view, p, rng) if rng.random() < raise_p else Action.call()
    if equity >= pot_odds:
        if facing_cbet and equity < 0.5 and rng.random() < p.fold_to_cbet:
            return Action.fold()
        return Action.call()
    if rng.random() < bluff * 0.4:
        return _bet(view, p, rng)
    stickiness = p.wtsd * 0.5 * (equity / pot_odds)
    return Action.call() if rng.random() < stickiness else Action.fold()


def _bet(view: SeatView, p: Personality, rng: random.Random) -> Action:
    """Bet or raise by a pot fraction sampled from the personality's sizing weights."""
    fractions = list(p.sizing)
    frac = rng.choices(fractions, weights=[p.sizing[f] for f in fractions])[0]
    current = max(pl.bet_this_street for pl in view.players)
    return _raise(view, round(current + frac * (view.pot + view.to_call)))


# ---- helpers ----


def _raise(view: SeatView, to: int) -> Action:
    kind = ActionKind.RAISE if ActionKind.RAISE in view.legal_actions else ActionKind.BET
    if view.max_raise is not None and to >= SHOVE_SHARE * view.max_raise:
        return Action.all_in()
    return Action(kind, to)


def _passive(view: SeatView) -> Action:
    return Action.check() if ActionKind.CHECK in view.legal_actions else Action.fold()


def _postflop_order(view: SeatView) -> list[int]:
    dealt = sorted(pl.seat for pl in view.players if pl.status != "out")
    button = -1 if view.button is None else view.button
    i = next((k for k, s in enumerate(dealt) if s > button), 0)
    return dealt[i:] + dealt[:i]


def _in_position(view: SeatView) -> bool:
    live = {pl.seat for pl in view.players if pl.status in ("active", "all_in")}
    order = [s for s in _postflop_order(view) if s in live]
    return order[-1] == view.my_seat


def _preflop_aggressor(view: SeatView) -> int | None:
    raises = [a for a in view.action_log_this_hand if a.street == "preflop" and a.kind in RAISES]
    return raises[-1].seat if raises else None


def _scary(board: tuple[str, ...]) -> bool:
    ranks = sorted("23456789TJQKA".index(c[0]) for c in board)
    suits = [c[1] for c in board]
    paired = len(set(ranks)) < len(ranks)
    flushy = max(suits.count(s) for s in set(suits)) >= 3
    straighty = any(ranks[i + 2] - ranks[i] <= 4 for i in range(len(ranks) - 2))
    return paired or flushy or straighty


def _clamp01(x: float) -> float:
    return min(1.0, max(0.0, x))


def legalize(view: SeatView, action: Action) -> Action:
    """Turn any intended action into the closest legal one (spec §7.3 step 6)."""
    legal = view.legal_actions
    kind = action.kind
    if kind in (ActionKind.BET, ActionKind.RAISE):
        if view.min_raise is None or view.max_raise is None:
            kind = ActionKind.CALL
        else:
            kind = ActionKind.RAISE if ActionKind.RAISE in legal else ActionKind.BET
            to = min(view.max_raise, max(view.min_raise, action.amount))
            return Action(kind, to)
    if kind is ActionKind.ALL_IN and kind not in legal:
        kind = ActionKind.CALL
    if kind is ActionKind.CALL and kind not in legal:
        kind = ActionKind.CHECK
    if kind is ActionKind.FOLD and ActionKind.CHECK in legal:
        kind = ActionKind.CHECK
    if kind is ActionKind.CHECK and kind not in legal:
        kind = ActionKind.FOLD
    return Action(kind)
