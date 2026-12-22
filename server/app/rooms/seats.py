"""The Seat protocol and the hand driver.

Humans and bots are interchangeable: each gets a SeatView and returns an Action.
"""

import asyncio
import random
from collections.abc import Callable, Mapping
from typing import Protocol

from app.bots.decide import decide
from app.bots.equity import DEFAULT_SIMS
from app.bots.mood import Mood
from app.bots.personality import Personality
from app.engine.cards import Deck
from app.engine.game import Game
from app.engine.types import Action, HandResult, SeatView


class Seat(Protocol):
    name: str

    async def act(self, view: SeatView) -> Action: ...


# Spec 7.3 step 5: base 1-4 s plus jitter, then scaled by the bot's time tell.
THINK_RANGE_S = (1.0, 4.0)
THINK_JITTER_S = 0.3
THINK_FLOOR_S = 0.5  # jitter never makes a bot act instantly


def think_time(rng: random.Random, think_range: tuple[float, float] = THINK_RANGE_S) -> float:
    lo, hi = think_range
    if hi <= 0:
        return 0.0
    return max(min(lo, THINK_FLOOR_S), rng.uniform(lo, hi) + rng.gauss(0, THINK_JITTER_S))


class BotSeat:
    def __init__(
        self,
        name: str,
        personality: Personality,
        rng: random.Random,
        sims: int = DEFAULT_SIMS,
        think_range: tuple[float, float] = (0.0, 0.0),
    ) -> None:
        self.name = name
        self.personality = personality
        self.rng = rng
        self.sims = sims
        self.think_range = think_range
        # A separate stream, so turning delays on or off doesn't change decisions.
        self._think_rng = random.Random(rng.random())
        self.last_trace: dict = {}  # why the last action was chosen (released after the hand)
        self.mood = Mood()

    async def act(self, view: SeatView) -> Action:
        self.last_trace = {}
        action = decide(view, self.personality, self.rng, mood=self.mood, sims=self.sims, trace=self.last_trace)
        delay = think_time(self._think_rng, self.think_range)
        delay *= time_tell(self.personality, self.last_trace.get("strength"), self.last_trace)
        if delay:
            await asyncio.sleep(delay)
        return action

    def observe(self, view: SeatView, result: HandResult) -> None:
        """The hand is over: update mood and calibration from this bot's own view."""
        self.mood.observe(view, result, self.personality)


def time_tell(p: Personality, strength: float | None, trace: dict) -> float:
    """Step 5's think-time tell: fast with monsters or air, slow with marginal hands."""
    tell = p.tells.get("time", 0.0)
    if not tell or strength is None:
        return 1.0
    if strength >= 0.85 or strength <= 0.2:
        trace["tell"] = trace.get("tell") or "acted fast (very strong or very weak)"
        return 1 - 0.6 * tell
    if 0.4 <= strength <= 0.65:
        trace["tell"] = trace.get("tell") or "took its time (a marginal hand)"
        return 1 + 0.8 * tell
    return 1.0


async def play_hand(
    game: Game,
    seats: Mapping[int, Seat],
    deck: Deck | None = None,
    on_action: Callable[[int, Action], None] | None = None,
) -> HandResult:
    """Play one hand to the end, asking whichever seat is to act."""
    game.start_hand(deck)
    while game.hand_in_progress:
        seat = game.to_act
        assert seat is not None
        action = await seats[seat].act(game.view_for_seat(seat))
        game.act(seat, action)
        if on_action:
            on_action(seat, action)
    result = game.last_result
    assert result is not None
    notify_hand_over(game, seats, result)
    return result


def notify_hand_over(game: Game, seats: Mapping[int, Seat], result: HandResult) -> None:
    """Let each bot dealt into the hand learn from it, through its own view only."""
    for seat, s in seats.items():
        if isinstance(s, BotSeat) and seat in result.net:
            s.observe(game.view_for_seat(seat), result)
