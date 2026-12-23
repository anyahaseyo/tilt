"""The bot decision function (spec §7.3).

decide() sees only the bot's SeatView, like any human seat (CLAUDE.md rule 3), plus the
bot's own mood and calibration (app/bots/mood.py).
"""

import random

from app.engine.types import Action, ActionKind, SeatView

from .equity import DEFAULT_SIMS, estimate_equity
from .mood import Calibration, Mood
from .personality import Personality
from .omaha import plo_percentile
from .preflop import percentile

RAISES = (ActionKind.BET, ActionKind.RAISE, ActionKind.ALL_IN)
SHOVE_SHARE = 0.6  # a raise that commits this much of the stack goes all in


def decide(
    view: SeatView,
    personality: Personality,
    rng: random.Random,
    mood: Mood | None = None,
    sims: int = DEFAULT_SIMS,
    trace: dict | None = None,
) -> Action:
    """Pick an action. If `trace` is given, it is filled with the numbers behind the
    choice and a plain-English reason (for the after-the-hand insights panel), and a
    "strength" 0..1 that the think-time tell uses."""
    if not view.legal_actions:
        raise ValueError("decide() called when the bot has no action")
    t = trace if trace is not None else {}
    p = personality
    calibration = Calibration()
    if mood is not None:
        p = mood.apply(personality)  # step 6: mood modifies every stat first
        calibration = mood.calibration
        t["tilt"] = round(mood.tilt, 2)
        t["confidence"] = round(mood.confidence, 2)
    if view.street == "preflop":
        action = _preflop(view, p, rng, t, calibration)
    else:
        action = _postflop(view, p, rng, sims, t)
    final = legalize(view, action)
    if final != action:
        t["adjusted"] = f"wanted {action.kind.value}, legal move was {final.kind.value}"
    return final


# ---- preflop (step 1) ----


def _preflop(view: SeatView, p: Personality, rng: random.Random, t: dict, cal: Calibration) -> Action:
    bb = view.straddle or view.big_blind  # a straddle is the real big blind
    cards = view.my_hole_cards
    pct = plo_percentile(cards) if len(cards) >= 4 else percentile(cards)
    t["strength"] = round(1 - pct, 3)
    pos = _position_factor(view)
    # Thresholds as hand percentiles, shifted by the bot's calibration offsets.
    vpip = _clamp01(p.vpip * pos + cal.vpip_offset)
    pfr = min(vpip, _clamp01(p.pfr * pos + cal.pfr_offset))
    three = min(vpip, _clamp01(p.three_bet * pos + cal.pfr_offset))
    log = [a for a in view.action_log_this_hand if a.street == "preflop"]
    raises = [a for a in log if a.kind in RAISES]
    t.update(
        hand_top_pct=round(pct * 100, 1),
        position_factor=round(pos, 2),
        play_top_pct=round(vpip * 100, 1),
        raise_top_pct=round(pfr * 100, 1),
        three_bet_top_pct=round(three * 100, 1),
    )
    top = f"top {pct:.0%} hand"

    if not raises:
        t["spot"] = "unopened pot"
        if pct <= pfr:
            limpers = sum(1 for a in log if a.kind is ActionKind.CALL)
            t["reason"] = f"{top}, inside its {pfr:.0%} raising range: open-raise"
            size = rng.choice((2.5, 3.0))
            if pct <= 0.05 and _tell(p, "sizing", rng):  # a sizing tell: big hands, big opens
                size += 1.0
                t["tell"] = "opened bigger with a premium hand"
            return _raise(view, round(bb * (size + limpers)))
        if pct <= vpip:
            t["reason"] = f"{top}, inside its {vpip:.0%} playing range but not its raising range: limp"
            return Action.call() if view.to_call else Action.check()
        t["reason"] = f"{top}, outside its {vpip:.0%} playing range: give up"
        return _passive(view)

    last_to = max(a.amount for a in raises)
    if len(raises) == 1:  # facing an open
        t["spot"] = f"facing a raise to {last_to}"
        mult = 3.0 if _in_position(view) else 3.5
        if pct <= three:
            t["reason"] = f"{top}, inside its {three:.0%} 3-bet range: re-raise"
            return _raise(view, round(last_to * mult))
        if pct <= vpip and rng.random() < p.bluff_rate * 0.3:
            t["reason"] = f"{top}, playable, and its bluff roll hit: light 3-bet"
            return _raise(view, round(last_to * mult))
        if pct <= vpip:
            t["reason"] = f"{top}, inside its {vpip:.0%} playing range: call"
            return Action.call()
        t["reason"] = f"{top}, outside its {vpip:.0%} playing range: fold"
        return _passive(view)

    # facing a 3-bet or more
    t["spot"] = f"facing a re-raise to {last_to}"
    if pct <= three * 0.4:
        t["reason"] = f"{top}, inside its {three * 0.4:.0%} 4-bet range: re-raise"
        return _raise(view, round(last_to * 2.3))
    if pct <= three * 1.2:
        t["reason"] = f"{top}, strong enough to continue ({three * 1.2:.0%}): call"
        return Action.call()
    t["reason"] = f"{top}, not strong enough against a re-raise: fold"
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


def _postflop(view: SeatView, p: Personality, rng: random.Random, sims: int, t: dict) -> Action:
    me = view.my_seat
    opponents = sum(1 for pl in view.players if pl.seat != me and pl.status in ("active", "all_in"))
    # With two boards each wins half the pot, so the equity that matters is the average.
    boards = view.boards or (view.board,)
    equity = sum(
        estimate_equity(view.my_hole_cards, b, min(opponents, 5), rng, max(1, sims // len(boards)))
        for b in boards
    ) / len(boards)
    t["strength"] = round(equity, 3)
    strong_cut = max(0.45, 0.70 - 0.08 * (opponents - 1))
    fair_share = 1 / (opponents + 1)
    aggr = p.aggression / (1 + p.aggression)
    bluff = p.bluff_rate * (1.3 if _in_position(view) else 1.0) * (1.25 if any(_scary(b) for b in boards) else 1.0)

    street_log = [a for a in view.action_log_this_hand if a.street == view.street]
    bets = [a for a in street_log if a.kind in RAISES]
    aggressor = _preflop_aggressor(view)
    t.update(
        equity_pct=round(equity * 100, 1),
        opponents=opponents,
        strong_pct=round(strong_cut * 100, 1),
        fair_share_pct=round(fair_share * 100, 1),
    )
    eq = f"{equity:.0%} to win vs {opponents} opponent{'s' if opponents != 1 else ''}"

    def roll(chance: float, what: str) -> bool:
        hit = rng.random() < chance
        t.setdefault("rolls", []).append(f"{what} {chance:.0%}: {'yes' if hit else 'no'}")
        return hit

    if not view.to_call:
        t["spot"] = "checked to"
        cbet_spot = view.street == "flop" and aggressor == me and not bets
        if equity >= strong_cut:
            go = roll(aggr, "value-bet chance")
            why = f"{eq}, a strong hand (needs {strong_cut:.0%})"
        elif cbet_spot:
            go = roll(p.cbet, "continuation-bet chance")
            why = f"{eq}, raised preflop so it may continuation-bet"
        elif equity >= fair_share:
            go = roll(aggr * 0.3, "thin-bet chance")
            why = f"{eq}, better than its fair share ({fair_share:.0%})"
        else:
            go = roll(bluff, "bluff chance")
            why = f"{eq}, weak"
        t["reason"] = f"{why}: {'bet' if go else 'check'}"
        return _bet(view, p, rng, equity, strong_cut, t) if go else Action.check()

    pot_odds = view.to_call / (view.pot + view.to_call)
    t["pot_odds_pct"] = round(pot_odds * 100, 1)
    t["spot"] = f"facing {view.to_call} into {view.pot}"
    facing_cbet = (
        view.street == "flop" and len(bets) == 1 and bets[0].seat == aggressor and aggressor != me
    )
    if equity >= strong_cut:
        if roll(aggr * (0.8 if equity >= 0.85 else 0.5), "raise chance"):
            t["reason"] = f"{eq}, strong (needs {strong_cut:.0%}): raise for value"
            return _bet(view, p, rng, equity, strong_cut, t)
        t["reason"] = f"{eq}, strong but chose to slow-play: call"
        return Action.call()
    if equity >= pot_odds:
        if facing_cbet and equity < 0.5 and roll(p.fold_to_cbet, "fold-to-c-bet chance"):
            t["reason"] = f"{eq}, enough for the price ({pot_odds:.0%}) but folds to c-bets: fold"
            return Action.fold()
        t["reason"] = f"{eq} beats the {pot_odds:.0%} pot odds: call"
        return Action.call()
    if roll(bluff * 0.4, "bluff-raise chance"):
        t["reason"] = f"{eq}, below the {pot_odds:.0%} pot odds, so bluff-raise"
        return _bet(view, p, rng, equity, strong_cut, t)
    stickiness = p.wtsd * 0.5 * (equity / pot_odds)
    if roll(stickiness, "stubborn-call chance"):
        t["reason"] = f"{eq}, below the {pot_odds:.0%} pot odds, but calls anyway"
        return Action.call()
    t["reason"] = f"{eq}, below the {pot_odds:.0%} pot odds: fold"
    return Action.fold()


def _bet(view: SeatView, p: Personality, rng: random.Random, equity: float, strong: float, t: dict) -> Action:
    """Bet or raise by a pot fraction sampled from the personality's sizing weights.

    With a sizing tell (step 4), strong hands sometimes take the biggest size and weak
    ones (bluffs) the smallest: a pattern an observant player can pick up."""
    fractions = sorted(p.sizing)
    frac = rng.choices(fractions, weights=[p.sizing[f] for f in fractions])[0]
    if len(fractions) > 1 and _tell(p, "sizing", rng):
        if equity >= strong:
            frac = fractions[-1]
            t["tell"] = "sized up with a strong hand"
        elif equity < 0.35:
            frac = fractions[0]
            t["tell"] = "sized down with a weak hand"
    current = max(pl.bet_this_street for pl in view.players)
    return _raise(view, round(current + frac * (view.pot + view.to_call)))


# ---- helpers ----


def _raise(view: SeatView, to: int) -> Action:
    kind = ActionKind.RAISE if ActionKind.RAISE in view.legal_actions else ActionKind.BET
    if view.max_raise is not None and to >= SHOVE_SHARE * view.max_raise:
        # The biggest raise allowed: all in, or the pot in pot limit.
        return Action.all_in() if ActionKind.ALL_IN in view.legal_actions else Action(kind, view.max_raise)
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


def _tell(p: Personality, kind: str, rng: random.Random) -> bool:
    """Whether a tell shows this time. Draws from rng only for bots that have the tell."""
    strength = p.tells.get(kind, 0.0)
    return strength > 0 and rng.random() < strength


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
