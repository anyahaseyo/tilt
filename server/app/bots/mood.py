"""A bot's dynamic state between hands (spec §7.2): mood, plus self-calibration.

Mood ("the emotion"):
- tilt 0..1 rises after a bad beat (losing with >= 70% equity once all the chips were
  in), losing a big pot (> 40 BB), or being bluffed off the best hand. It decays x0.9
  every hand.
- confidence -1..1 rises with recent wins and falls with losses.
- Tilt loosens play and makes it wilder (scaled by the personality's tilt_sensitivity);
  low confidence tightens it, high confidence loosens it a little.

Calibration: the decision rules only approximate a personality's VPIP/PFR, and how far
they miss depends on the table (how often a bot faces a raise, sits in the blind...).
So after every hand each bot nudges two threshold offsets by the gap between what it
meant to play (its mood-adjusted VPIP/PFR) and what it did. It is an integral
controller: over N hands the average gap can't exceed (offset range) / (STEP * N),
whatever the table does. Because the target moves with mood, tilt still shows.

Everything here learns only from what the bot itself saw: its own end-of-hand SeatView
(its own cards, the board, shown cards, the public log) and the public HandResult.
"""

import math
import random
from dataclasses import dataclass, field, replace

from treys import Card, Evaluator

from app.engine.cards import FULL_DECK
from app.engine.types import ActionKind, HandResult, SeatView

from .omaha import omaha_rank
from .personality import Personality

TILT_DECAY = 0.9
UNTILTED = 0.1  # below this tilt a bot counts as calm (and keeps calibrating)
BAD_BEAT_EQUITY = 0.70
BIG_POT_BB = 40
STEP = 0.02  # calibration step per hand
OFFSET_LIMIT = 0.6

_EVAL = Evaluator()
_VOLUNTARY = (ActionKind.CALL, ActionKind.BET, ActionKind.RAISE, ActionKind.ALL_IN)
_RAISES = (ActionKind.BET, ActionKind.RAISE, ActionKind.ALL_IN)


@dataclass
class Calibration:
    vpip_offset: float = 0.0  # added to the "play this hand" percentile threshold
    pfr_offset: float = 0.0  # added to the raise thresholds
    hands: int = 0

    def update(self, target: Personality, played: bool, raised: bool) -> None:
        p = target
        self.hands += 1
        self.vpip_offset = _clamp(self.vpip_offset + STEP * (p.vpip - played), -OFFSET_LIMIT, OFFSET_LIMIT)
        self.pfr_offset = _clamp(self.pfr_offset + STEP * (p.pfr - raised), -OFFSET_LIMIT, OFFSET_LIMIT)


@dataclass
class Mood:
    tilt: float = 0.0
    confidence: float = 0.0
    calibration: Calibration = field(default_factory=Calibration)
    last_events: list[str] = field(default_factory=list)  # why the mood moved last hand

    @property
    def calm(self) -> bool:
        return self.tilt < UNTILTED

    def apply(self, p: Personality) -> Personality:
        """The personality as this mood plays it."""
        s = self.tilt * p.tilt_sensitivity
        c = self.confidence
        loose = 1 + 0.2 * c  # low confidence: fewer hands; high: a few more
        return replace(
            p,
            vpip=_clamp(p.vpip * (1 + 0.8 * s) * loose, 0, 0.95),
            pfr=_clamp(p.pfr * (1 + 0.6 * s) * loose, 0, 0.95),
            three_bet=_clamp(p.three_bet * (1 + 0.6 * s), 0, 0.6),
            aggression=p.aggression * (1 + s) * (1 + 0.15 * max(0.0, c)),
            bluff_rate=_clamp(p.bluff_rate + 0.25 * s, 0, 0.9),
            fold_to_cbet=_clamp(p.fold_to_cbet * (1 - 0.5 * s), 0, 1),
        )

    def observe(self, view: SeatView, result: HandResult, p: Personality) -> None:
        """Update after a hand from the bot's own end-of-hand view and the result."""
        me = view.my_seat
        assert me is not None
        bb = max(1, view.big_blind)
        mine = [a for a in view.action_log_this_hand if a.seat == me]
        pre = [a for a in mine if a.street == "preflop"]
        played = any(a.kind in _VOLUNTARY for a in pre)
        raised = any(a.kind in _RAISES for a in pre)
        self.calibration.update(self.apply(p), played, raised)  # the mood it played this hand in

        net = result.net.get(me, 0)
        events = []
        tilt = self.tilt * TILT_DECAY
        if net <= -BIG_POT_BB * bb:
            tilt += 0.15 * min(2.0, -net / (BIG_POT_BB * bb))
            events.append(f"lost a big pot ({-net // bb} BB)")
        beat = _bad_beat_equity(view, result)
        if beat is not None:
            tilt += 0.35
            events.append(f"bad beat: lost with {beat:.0%} once all-in")
        if _bluffed_off(view, result):
            tilt += 0.2
            events.append("folded the best hand to a bluff")
        self.tilt = _clamp(tilt, 0, 1)
        self.confidence = _clamp(0.85 * self.confidence + 0.3 * math.tanh(net / (25 * bb)), -1, 1)
        self.last_events = events


# ---- reading the hand that just ended ----


def _rank(hole: tuple[str, ...], board: tuple[str, ...]) -> int:
    h = [Card.new(c) for c in hole]
    b = [Card.new(c) for c in board]
    return omaha_rank(h, b) if len(hole) >= 4 else _EVAL.evaluate(b, h)


def _board_at(street: str, board: tuple[str, ...]) -> tuple[str, ...]:
    return board[: {"preflop": 0, "flop": 3, "turn": 4, "river": 5}.get(street, 5)]


def _bad_beat_equity(view: SeatView, result: HandResult) -> float | None:
    """If we lost a showdown after the money went in ahead, our equity at that point."""
    me = view.my_seat
    if me not in result.shown_cards or result.won.get(me, 0) > 0 or len(view.board) < 5:
        return None
    if len(result.boards) > 1:  # two boards or runouts: no single board to judge by
        return None
    log = view.action_log_this_hand
    if not log:
        return None
    known = _board_at(log[-1].street, view.board)  # betting ended here; the rest ran out
    if len(known) >= 5:
        return None
    others = [cards for seat, cards in result.shown_cards.items() if seat != me]
    if not others:
        return None
    mine = view.my_hole_cards
    deck = [c for c in FULL_DECK if c not in set(mine) | set(view.board) | {c for o in others for c in o}]
    # The runouts from where the money went in: all of them for one card to come,
    # otherwise a fixed-seed sample (enumerating is too slow, Omaha above all).
    missing = 5 - len(known)
    unseen = list(view.board[len(known):]) + deck  # every card we couldn't see then
    if missing <= 1:
        runs = _combos(unseen, missing)
    else:
        sampler = random.Random(0)
        n = 60 if len(mine) >= 4 else 200
        runs = (tuple(sampler.sample(unseen, missing)) for _ in range(n))
    wins = total = 0.0
    for run in runs:
        board = known + run
        me_rank = _rank(mine, board)
        best = min(_rank(o, board) for o in others)
        total += 1
        wins += 1.0 if me_rank < best else 0.5 if me_rank == best else 0.0
    equity = wins / total if total else 0.0
    return equity if equity >= BAD_BEAT_EQUITY else None


def _bluffed_off(view: SeatView, result: HandResult) -> bool:
    """We folded to a bet, and the bettor later showed a worse hand than ours."""
    me = view.my_seat
    log = view.action_log_this_hand
    folds = [i for i, a in enumerate(log) if a.seat == me and a.kind is ActionKind.FOLD]
    if not folds or len(view.board) < 5 or len(result.boards) > 1:
        return False
    i = folds[0]
    bettor = next((a.seat for a in reversed(log[:i]) if a.kind in _RAISES), None)
    if bettor is None or bettor not in result.shown_cards:
        return False
    return _rank(view.my_hole_cards, view.board) < _rank(result.shown_cards[bettor], view.board)


def _combos(cards: list[str], k: int):
    if k == 0:
        yield ()
        return
    for i, c in enumerate(cards):
        for rest in _combos(cards[i + 1 :], k - 1):
            yield (c, *rest)


def _clamp(x: float, lo: float, hi: float) -> float:
    return min(hi, max(lo, x))

