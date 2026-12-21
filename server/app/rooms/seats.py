"""The Seat protocol and the hand driver.

Humans and bots are interchangeable: each gets a SeatView and returns an Action.
"""

import random
from collections.abc import Callable, Mapping
from typing import Protocol

from app.bots.decide import decide
from app.bots.equity import DEFAULT_SIMS
from app.bots.personality import Personality
from app.engine.cards import Deck
from app.engine.game import Game
from app.engine.types import Action, HandResult, SeatView


class Seat(Protocol):
    name: str

    async def act(self, view: SeatView) -> Action: ...


class BotSeat:
    def __init__(
        self, name: str, personality: Personality, rng: random.Random, sims: int = DEFAULT_SIMS
    ) -> None:
        self.name = name
        self.personality = personality
        self.rng = rng
        self.sims = sims

    async def act(self, view: SeatView) -> Action:
        return decide(view, self.personality, self.rng, sims=self.sims)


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
    assert game.last_result is not None
    return game.last_result
