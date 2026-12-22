"""Phase 1 acceptance: 1,000 bot-only hands, no exceptions, chips conserved every hand."""

import asyncio
import random

import pytest

from app.bots.personality import random_personality
from app.engine.game import Game
from app.engine.settings import RoomSettings
from app.rooms.seats import BotSeat, play_hand


async def soak(players: int, hands: int, seed: int, **settings) -> None:
    rng = random.Random(seed)
    room = RoomSettings(**settings)
    game = Game(room, random.Random(rng.random()))
    seats = {}
    for seat in range(players):
        seats[seat] = BotSeat(f"Bot{seat}", random_personality(rng), random.Random(rng.random()), sims=60)
        game.sit(seat, f"Bot{seat}", is_bot=True)

    for _ in range(hands):
        for seat, ts in game.seats.items():
            if ts.stack == 0:
                game.rebuy(seat, room.starting_stack)
        before = game.total_chips()
        result = await play_hand(game, seats)
        assert game.total_chips() == before, f"hand {result.hand_id} leaked chips"
        assert sum(result.net.values()) == 0
        assert all(ts.stack >= 0 for ts in game.seats.values())


def test_thousand_bot_hands_six_handed():
    asyncio.run(soak(players=6, hands=1000, seed=1))


@pytest.mark.parametrize(
    "players, settings",
    [
        (2, {}),
        (3, {"ante": 5}),
        (6, {"straddle": True, "ante": 5}),
        (6, {"run_it_twice": True, "bomb_pot_every_n": 3, "bomb_pot_double_board": True, "bomb_pot_variant": "PLO"}),
        (9, {"starting_stack": 400}),  # short stacks force many all-ins
        (6, {"variant": "PLO"}),
        (4, {"variant": "PLO", "starting_stack": 300, "rabbit_hunting": True}),
        (8, {"variant": "PLO5", "max_seats": 8}),
        (7, {"variant": "PLO6", "max_seats": 7, "rabbit_hunting": True}),
    ],
)
def test_bot_hands_other_table_sizes(players, settings):
    asyncio.run(soak(players=players, hands=300, seed=players, **settings))
